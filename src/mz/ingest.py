import csv
import json
import logging
import sqlite3
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from urllib.parse import urlparse
from uuid import uuid4

from .cards import BLOCK_CARDS, CARD_REGISTRY, load_skill_digests, neighbor_units, unit_blocks, validate_deep_report
from .config import IMAGE_EXTENSIONS, MEDIA_EXTENSIONS, Settings
from .db import Database, encode, unpack, update
from .evolution import index_unit_terms, refresh_patterns, sync_term_statistics
from .llm_router import (
    BLOCK_GUIDE, FOUR_LENS_SCHEMA_GUIDE, MagpieRouter, RouterError, _stamp_provenance, _utc_now,
    build_four_lens_context, merge_work_blueprint, unit_digest, validate_four_lens_result,
    validate_lego_blocks, validate_work_blueprint,
)
from .ontology_seed import CARD_BLOCKS, normalize_term, seed_ontology
from .physics import analyze_media

log = logging.getLogger(__name__)


class BusyWork(RuntimeError):
    pass


def discover_media(path: Path, *, recursive=True):
    path = Path(path).expanduser().resolve(strict=True)
    if path.is_file():
        if path.suffix.lower() not in MEDIA_EXTENSIONS:
            raise ValueError(f"不支持的媒体文件：{path.name}")
        return [path]
    if not path.is_dir():
        raise ValueError("来源须为文件或目录")
    iterator = path.rglob("*") if recursive else path.iterdir()
    paths = sorted({file.resolve() for file in iterator if file.is_file()
                    and file.suffix.lower() in MEDIA_EXTENSIONS}, key=lambda file: str(file).casefold())
    if not paths:
        raise ValueError(f"目录内没有可导入的媒体：{path.name}")
    return paths


def read_metadata(path: Path):
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))
        result = {}
        for row in rows:
            key = row.pop("path", None) or row.pop("file", None) or row.pop("filename", None)
            if not key or None in row:
                raise ValueError("CSV 需包含 path、file 或 filename 列")
            result[key] = row
        return result
    if path.suffix.lower() != ".json":
        raise ValueError("业务元数据支持 JSON 或 CSV")
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict) or any(not isinstance(row, dict) for row in value.values()):
        raise ValueError("JSON 元数据按文件名或路径索引，每项为一个对象")
    return value


def _source_metadata(path, metadata, original):
    if not metadata:
        return {}
    by_path = {key.replace("\\", "/").casefold(): value for key, value in metadata.items()}
    absolute = path.as_posix().casefold()
    if absolute in by_path:
        return by_path[absolute]
    matches = [(len(key), value) for key, value in by_path.items()
               if key == original.casefold() or absolute.endswith("/" + key)]
    return max(matches, key=lambda entry: entry[0])[1] if matches else {}


def download_media(url: str, settings: Settings):
    from yt_dlp import YoutubeDL

    if urlparse(url).scheme not in {"http", "https"} or not urlparse(url).hostname:
        raise ValueError("下载地址须为有效 HTTP 或 HTTPS URL")
    with TemporaryDirectory(dir=settings.data_dir / "tmp") as dir_name:
        folder = Path(dir_name)
        options = {
            "outtmpl": str(folder / "%(title).120B-%(id)s.%(ext)s"), "paths": {"home": dir_name, "temp": dir_name},
            "noplaylist": True, "cachedir": False, "quiet": True, "no_warnings": True,
            "windowsfilenames": True, "format": "bv*+ba/b", "merge_output_format": "mp4",
        }
        with YoutubeDL(options) as downloader:
            downloader.extract_info(url, download=True)
        files = discover_media(folder)
        if len(files) != 1:
            raise ValueError("下载任务应得到一个可分析的媒体文件")
        original = files[0].name
        managed = settings.data_dir / "media" / (uuid4().hex + files[0].suffix.lower())
        files[0].replace(managed)
        return managed, original


def _affected(conn, work_id, source_id=None):
    clause = "u.work_id=?" if source_id is None else "u.source_id=? AND u.ordinal<0"
    target = work_id if source_id is None else source_id
    return tuple([
        row[0] for row in conn.execute(
            f"SELECT DISTINCT m.{column} FROM {table} m JOIN visual_units u ON u.id=m.unit_id WHERE {clause}",
            (target,),
        )
    ] for table, column in (("term_evidence", "term_id"), ("pattern_units", "pattern_id")))



def _record_models(bucket: list[str] | None, payload: dict | None) -> None:
    if bucket is None or not isinstance(payload, dict):
        return
    for key in ("model_used", "repaired_by"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip() and value not in bucket:
            bucket.append(value)


def index_analysis_terms(conn, unit_id, blocks, report, *, deferred_term_ids=None):
    block_by_term = {term: code for code, (_, block) in unit_blocks({"lego_blocks_json": blocks}).items()
                     if code in BLOCK_CARDS
                     for term in block.get("terms", [])}
    card_by_term = {}
    for card in report.get("cards", []):
        code = card["type_id"]
        for term in card.get("terms", []):
            block_by_term.setdefault(term, CARD_BLOCKS.get(code, code))
            card_by_term.setdefault(normalize_term(term), (card["perspective"], code))
    names = index_unit_terms(
        conn, unit_id, block_by_term, block_by_term=block_by_term, deferred_term_ids=deferred_term_ids,
    )
    if card_by_term:
        for row in conn.execute(
            """SELECT t.* FROM ontology_terms t JOIN term_evidence e ON e.term_id=t.id
               WHERE e.unit_id=? AND t.status='candidate'""", (unit_id,),
        ):
            term = unpack(row)
            labels = next((card_by_term[key] for name in (term["canonical"], *term["aliases_json"])
                           if (key := normalize_term(name)) in card_by_term), None)
            if labels and (not term["card_code"] or (term["perspective"] == "aigc" and labels[0] != "aigc")):
                update(conn, "ontology_terms", term["id"], {"perspective": labels[0], "card_code": labels[1]})
    return names


def _work_kind(units):
    kinds = {unit["unit_type"] for unit in units}
    return ("mixed" if len(kinds) > 1 else "video" if "shot" in kinds
            else "gallery" if len(units) > 1 else "image")


def _write_lego(conn, unit, blocks, model_used, term_ids, pattern_ids):
    unit_id = unit["id"]
    changes = {"lego_blocks_json": blocks, "lego_model_used": model_used}
    if unit["lego_blocks_json"] != blocks:
        changes["compiled_prompts_json"] = {}
        pattern_ids.update(row[0] for row in conn.execute(
            "SELECT pattern_id FROM pattern_units WHERE unit_id=?", (unit_id,),
        ))
        conn.execute("DELETE FROM pattern_units WHERE unit_id=?", (unit_id,))
    update(conn, "visual_units", unit_id, changes)
    index_analysis_terms(conn, unit_id, blocks, unit["analysis_cards_json"], deferred_term_ids=term_ids)


def _write_lenses(conn, unit, report, term_ids=None):
    update(conn, "visual_units", unit["id"], {"analysis_cards_json": report})
    index_analysis_terms(conn, unit["id"], unit["lego_blocks_json"], report, deferred_term_ids=term_ids)


def _work_snapshot(conn, work_id):
    work = unpack(conn.execute("SELECT * FROM works WHERE id=?", (work_id,)).fetchone())
    if work is None:
        raise KeyError(work_id)
    sources = [unpack(row) for row in conn.execute("SELECT * FROM work_sources WHERE work_id=? ORDER BY id", (work_id,))]
    units = [unpack(row) for row in conn.execute(
        "SELECT * FROM visual_units WHERE work_id=? ORDER BY source_id,ordinal", (work_id,),
    )]
    return work, sources, units


def _batch_validate(label, items, units, validate):
    if not isinstance(items, dict):
        raise ValueError(f"{label}批次须为以单元 ID 为键的对象")
    cleaned, errors = {}, []
    for unit_id, data in items.items():
        try:
            if type(unit_id) is not int or unit_id not in units:
                raise ValueError("单元不属于该作品")
            cleaned[unit_id] = validate(data, units[unit_id])
        except ValueError as exc:
            errors.append(f"{label}单元 {unit_id}：{exc}")
    if errors:
        raise ValueError("\n".join(errors))
    return cleaned


def _ordered_neighbors(units):
    digests = [None, *(unit_digest(unit) for unit in units), None]
    return {unit["id"]: (digests[i], digests[i + 2]) for i, unit in enumerate(units)}


class IngestService:
    def __init__(self, settings=None, router=None):
        self.settings = settings or Settings()
        self.db = Database(self.settings.db_path)
        self.router = router if router is not None else MagpieRouter(
            self.settings.magpie_base_url, api_key=self.settings.llm_api_key,
        )

    def initialize(self):
        self.settings.prepare()
        self.db.initialize()
        seed_ontology(self.db)

    def _create_work(self, conn, title, track, metadata):
        return conn.execute(
            "INSERT INTO works(title,track,metadata_json) VALUES (?,?,?)",
            (title, track, encode(metadata or {})),
        ).lastrowid

    def create_work(self, title, track=1, metadata=None):
        with self.db.connect(write=True) as conn:
            work_id = self._create_work(conn, title, track, metadata)
        return self.db.get("works", work_id)

    def _enqueue(self, conn, work_id, kind):
        try:
            return conn.execute("INSERT INTO jobs(work_id,kind) VALUES (?,?)", (work_id, kind)).lastrowid
        except sqlite3.IntegrityError as exc:
            if "jobs.work_id" in str(exc):
                raise BusyWork("当前作品已有导入或重新分析任务") from exc
            raise

    def queue_paths(self, paths: Sequence[Path], *, title=None, track=1, metadata=None, source_metadata=None,
                    work_id=None, original_names=None):
        paths = list(dict.fromkeys(Path(path).resolve() for path in paths))
        if not paths:
            raise ValueError("至少导入一份素材")
        for path in paths:
            if not path.is_file() or path.suffix.lower() not in MEDIA_EXTENSIONS:
                raise ValueError(f"无法导入素材：{path.name}")
        with self.db.connect(write=True) as conn:
            if work_id is None:
                work_id = self._create_work(conn, title or paths[0].stem, track, metadata)
            elif conn.execute("SELECT 1 FROM works WHERE id=?", (work_id,)).fetchone() is None:
                raise KeyError(work_id)
            job_id = self._enqueue(conn, work_id, "ingest")
            source_ids = []
            for path in paths:
                original = (original_names or {}).get(path, path.name)
                source_ids.append(conn.execute(
                    """INSERT INTO work_sources(work_id,path,original_name,metadata_json) VALUES (?,?,?,?)
                       ON CONFLICT(work_id,path) DO UPDATE SET metadata_json=CASE
                           WHEN excluded.metadata_json='{}' THEN work_sources.metadata_json ELSE excluded.metadata_json END
                       RETURNING id""",
                    (work_id, str(path), original, encode(_source_metadata(path, source_metadata, original))),
                ).fetchone()[0])
        return work_id, job_id, source_ids

    def queue_reanalysis(self, work_id):
        with self.db.connect(write=True) as conn:
            if conn.execute("SELECT 1 FROM works WHERE id=?", (work_id,)).fetchone() is None:
                raise KeyError(work_id)
            sources = [row[0] for row in conn.execute("SELECT id FROM work_sources WHERE work_id=? ORDER BY id", (work_id,))]
            if not sources:
                raise ValueError("作品尚无可分析素材")
            return self._enqueue(conn, work_id, "reanalyze"), sources

    def queue_download(self, url, *, title=None, track=1, metadata=None, work_id=None):
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("下载地址须为有效 HTTP 或 HTTPS URL")
        with self.db.connect(write=True) as conn:
            if work_id is None:
                work_id = self._create_work(conn, title or parsed.hostname, track, metadata)
            elif conn.execute("SELECT 1 FROM works WHERE id=?", (work_id,)).fetchone() is None:
                raise KeyError(work_id)
            job_id = self._enqueue(conn, work_id, "download")
        return work_id, job_id

    def run_download(self, work_id, job_id, url, *, asr_engine="whisper", tier=None, analyze=True,
                     source_metadata=None):
        if not self._start_job(job_id, "下载素材"):
            return
        try:
            path, original = download_media(url, self.settings)
            with self.db.connect(write=True) as conn:
                source_id = conn.execute(
                    "INSERT INTO work_sources(work_id,path,original_name,metadata_json) VALUES (?,?,?,?)",
                    (work_id, str(path), original,
                     encode({**_source_metadata(path, source_metadata, original), "source_url": url})),
                ).lastrowid
        except KeyboardInterrupt:
            self._complete_job(job_id, [], error="下载已中断")
            raise
        except Exception as exc:
            self._complete_job(job_id, [], error=str(exc))
            return
        self._run_analysis(work_id, job_id, [source_id], asr_engine, tier, analyze)

    def _start_job(self, job_id, stage):
        with self.db.connect(write=True) as conn:
            return conn.execute(
                """UPDATE jobs SET status='running',stage=?,updated_at=CURRENT_TIMESTAMP
                   WHERE id=? AND status='queued'""", (stage, job_id),
            ).rowcount == 1

    def _progress(self, job_id, stage, progress):
        with self.db.connect(write=True) as conn:
            conn.execute("UPDATE jobs SET stage=?,progress=max(progress,?),updated_at=CURRENT_TIMESTAMP WHERE id=?",
                         (stage, progress, job_id))

    def _complete_job(self, job_id, warnings, *, error=None, models_used=()):
        models = list(dict.fromkeys(
            model.strip() for model in models_used if isinstance(model, str) and model.strip()
        ))
        with self.db.connect(write=True) as conn:
            conn.execute(
                """UPDATE jobs SET status=?,stage=?,progress=1,error=?,warnings_json=?,
                   models_used_json=?,updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                ("failed" if error else "completed", "处理失败" if error else "完成",
                 error, encode(list(dict.fromkeys(warnings))), encode(models), job_id),
            )

    def run_job(self, work_id, job_id, source_ids, *, asr_engine="whisper", tier=None, analyze=True):
        if self._start_job(job_id, "读取素材"):
            self._run_analysis(work_id, job_id, source_ids, asr_engine, tier, analyze)

    def _run_analysis(self, work_id, job_id, source_ids, asr_engine, tier, analyze):
        warnings, models_used = [], []
        term_ids, pattern_ids = set(), set()
        try:
            try:
                analyzed_sources = self._analyze_sources(
                    work_id, job_id, source_ids, asr_engine, tier, analyze, warnings, models_used,
                    term_ids, pattern_ids,
                )
            finally:
                with self.db.connect(write=True) as conn:
                    sync_term_statistics(conn, term_ids)
                    refresh_patterns(conn, pattern_ids)
            if analyzed_sources:
                self._progress(job_id, "整理作品", .75)
                self._summarize(work_id, warnings, analyze, tier=tier, source_ids=source_ids,
                                models_used=models_used, job_id=job_id, progress_base=.75)
            self._complete_job(job_id, warnings, error=None if analyzed_sources else "没有成功分析的媒体",
                               models_used=models_used)
        except KeyboardInterrupt:
            self._complete_job(job_id, warnings, error="分析已中断", models_used=models_used)
            raise
        except Exception as exc:
            log.exception("导入任务失败")
            self._complete_job(job_id, warnings, error=str(exc), models_used=models_used)

    def _analyze_sources(self, work_id, job_id, source_ids, asr_engine, tier, analyze, warnings, models_used,
                         term_ids, pattern_ids):
        analyzed_sources = {}
        selected = []
        for index, source_id in enumerate(source_ids):
            source = self.db.get("work_sources", source_id)
            path = Path(source["path"])
            original = source["original_name"]
            artifact_dir = self.settings.data_dir / "frames" / str(work_id) / str(source_id) / str(job_id)
            self._progress(job_id, f"物理分析 · {original}", .25 * index / len(source_ids))
            try:
                units = analyze_media(path, artifact_dir, self.settings, asr_engine)
            except Exception as exc:
                log.exception("物理分析失败")
                warnings.append(f"{original} 物理分析失败：{exc}")
                continue
            removed_terms, removed_patterns = self._save_units(work_id, source_id, units)
            term_ids.update(removed_terms)
            pattern_ids.update(removed_patterns)
            analyzed_sources[source_id] = source
            for unit in units:
                warnings.extend(unit["transcript_json"].get("warnings", []))
            if analyze:
                selected.extend(self.db.query("SELECT * FROM visual_units WHERE source_id=? ORDER BY ordinal",
                                              (source_id,)))

        def decompose(unit):
            path = Path(analyzed_sources[unit["source_id"]]["path"])
            analyze_with_meta = getattr(self.router, "analyze_unit_with_meta", None)
            if callable(analyze_with_meta):
                return analyze_with_meta(unit, path, tier=tier)
            return self.router.analyze_unit(unit, path, tier=tier), {}

        def save(conn, unit, result):
            blocks, meta = result
            current = unpack(conn.execute("SELECT * FROM visual_units WHERE id=?", (unit["id"],)).fetchone())
            _write_lego(conn, current, blocks, meta.get("model_used", ""), term_ids, pattern_ids)
            return meta

        if selected:
            self._parallel_units(
                selected, decompose, save, warnings, models_used, job_id=job_id,
                stage="拆解积木", progress_base=.25, progress_span=.5,
                error_message=lambda unit: f"{analyzed_sources[unit['source_id']]['original_name']} "
                                           f"单元 {unit['ordinal']} 智能拆解失败",
            )
        return bool(analyzed_sources)

    def _parallel_units(self, units, analyze, save, warnings, models_used, *, job_id, stage, progress_base,
                        progress_span, error_message):
        lock = Lock()
        done = 0
        total = len(units)
        failures = [None] * total
        if job_id is not None and total:
            self._progress(job_id, f"{stage} · 0/{total}", progress_base)

        def worker(entry):
            nonlocal done
            index, unit = entry
            warning = None
            try:
                result = analyze(unit)
            except (RouterError, OSError, ValueError) as exc:
                result = None
                warning = f"{error_message(unit)}：{exc}"
            with lock:
                failures[index] = warning
                if result is not None:
                    with self.db.connect(write=True) as conn:
                        meta = save(conn, unit, result)
                    _record_models(models_used, meta)
                done += 1
                if job_id is not None:
                    self._progress(job_id, f"{stage} · {done}/{total}", progress_base + progress_span * done / total)

        try:
            with ThreadPoolExecutor(max_workers=max(1, self.settings.llm_concurrency)) as executor:
                for _ in executor.map(worker, enumerate(units)):
                    pass
        finally:
            warnings.extend(message for message in failures if message)

    def _save_units(self, work_id, source_id, units):
        with self.db.connect(write=True) as conn:
            existing = [unpack(row) for row in conn.execute(
                "SELECT * FROM visual_units WHERE source_id=? ORDER BY ordinal", (source_id,),
            )]
            by_bounds = {(row["unit_type"], round(row["start_sec"], 4), round(row["end_sec"], 4)): row
                         for row in existing}
            conn.execute("UPDATE visual_units SET ordinal=-ordinal WHERE source_id=?", (source_id,))
            for ordinal, unit in enumerate(units, 1):
                saved = by_bounds.get((unit["unit_type"], round(unit["start_sec"], 4), round(unit["end_sec"], 4)))
                if saved is None:
                    unit_id = conn.execute(
                        """INSERT INTO visual_units(work_id,source_id,ordinal,unit_type,start_sec,end_sec)
                           VALUES(?,?,?,?,?,?)""",
                        (work_id, source_id, ordinal, unit["unit_type"], unit["start_sec"], unit["end_sec"]),
                    ).lastrowid
                else:
                    unit_id = saved["id"]
                update(conn, "visual_units", unit_id, {**unit, "ordinal": ordinal})
            term_ids, pattern_ids = _affected(conn, work_id, source_id)
            conn.execute("DELETE FROM visual_units WHERE source_id=? AND ordinal<0", (source_id,))
        return term_ids, pattern_ids

    def _blueprint(self, work, units, warnings, models_used=None):
        blueprint = work["commercial_blueprint_json"]
        analyze = getattr(self.router, "analyze_work_blueprint", None)
        if blueprint or analyze is None:
            return blueprint
        try:
            inferred = analyze(units, work_title=work["title"], track=work["track"], existing_blueprint=blueprint)
            _record_models(models_used, inferred)
            with self.db.connect(write=True) as conn:
                current = unpack(conn.execute("SELECT * FROM works WHERE id=?", (work["id"],)).fetchone())
                if current is None:
                    raise KeyError(work["id"])
                if current["commercial_blueprint_json"]:
                    return current["commercial_blueprint_json"]
                update(conn, "works", work["id"], {"commercial_blueprint_json": inferred})
            return inferred
        except (RouterError, ValueError, OSError) as exc:
            warnings.append(f"全片结构蓝图生成失败：{exc}")
            return blueprint

    def _analyze_lenses(self, unit, path, units, blueprint, skill_digests, tier):
        previous, following = neighbor_units(unit, units)
        result = self.router.analyze_four_lens(
            unit, path, work_blueprint=blueprint,
            prev_digest=unit_digest(previous) if previous is not None else None,
            next_digest=unit_digest(following) if following is not None else None,
            skill_digests=skill_digests, tier=tier,
        )
        return validate_deep_report(result, unit, source="deep_v1")

    def analyze_unit_lenses(self, unit_id, *, tier=None):
        with self.db.connect(write=True) as conn:
            unit = unpack(conn.execute("SELECT * FROM visual_units WHERE id=?", (unit_id,)).fetchone())
            if unit is None:
                raise KeyError(unit_id)
            work_id = unit["work_id"]
            job_id = self._enqueue(conn, work_id, "analyze_lenses")
        self._start_job(job_id, "分析单镜四视角")
        warnings, models_used = [], []
        try:
            if not callable(getattr(self.router, "analyze_four_lens", None)):
                raise RouterError("当前模型路由未提供四视角分析")
            work = self.db.get("works", work_id)
            path = Path(self.db.get("work_sources", unit["source_id"])["path"])
            units = self.db.query("SELECT * FROM visual_units WHERE work_id=? ORDER BY source_id,ordinal", (work_id,))
            blueprint = self._blueprint(work, units, warnings, models_used=models_used)
            report = self._analyze_lenses(unit, path, units, blueprint, load_skill_digests(), tier)
            with self.db.connect(write=True) as conn:
                current = unpack(conn.execute("SELECT * FROM visual_units WHERE id=?", (unit_id,)).fetchone())
                _write_lenses(conn, current, report)
            _record_models(models_used, report)
        except BaseException as exc:
            self._complete_job(job_id, warnings, error=str(exc) or type(exc).__name__, models_used=models_used)
            raise
        self._complete_job(job_id, warnings, models_used=models_used)
        return self.db.get("visual_units", unit_id)

    def _summarize(self, work_id, warnings, analyze, *, tier=None, source_ids=(), models_used=None,
                   job_id=None, progress_base=0):
        units = self.db.query("SELECT * FROM visual_units WHERE work_id=? ORDER BY source_id,ordinal", (work_id,))
        fields = {"kind": _work_kind(units)}
        stills = [unit for unit in units if unit["unit_type"] == "still" and unit["lego_blocks_json"]]
        if analyze and len(stills) > 1:
            try:
                fields["style_bible_json"] = self.router.style_bible(stills)
                _record_models(models_used, fields["style_bible_json"])
            except (RouterError, ValueError) as exc:
                warnings.append(f"图集风格手册汇总失败：{exc}")
        with self.db.connect(write=True) as conn:
            update(conn, "works", work_id, fields)
        if analyze and callable(getattr(self.router, "analyze_four_lens", None)):
            work = self.db.get("works", work_id)
            blueprint = self._blueprint(work, units, warnings, models_used=models_used)
            paths = {row["id"]: Path(row["path"]) for row in self.db.query(
                "SELECT * FROM work_sources WHERE work_id=?", (work_id,))}
            digests = load_skill_digests()
            selected = [unit for unit in units if not source_ids or unit["source_id"] in source_ids]
            term_ids = set()

            def analyze_lenses(unit):
                return self._analyze_lenses(unit, paths[unit["source_id"]], units, blueprint, digests, tier)

            def save(conn, unit, report):
                current = unpack(conn.execute("SELECT * FROM visual_units WHERE id=?", (unit["id"],)).fetchone())
                _write_lenses(conn, current, report, term_ids)
                return report

            try:
                self._parallel_units(
                    selected, analyze_lenses, save, warnings, models_used, job_id=job_id, stage="四视角拆解",
                    progress_base=progress_base, progress_span=1 - progress_base,
                    error_message=lambda unit: f"单元 {unit['id']} 四视角分析失败",
                )
            finally:
                if term_ids:
                    with self.db.connect(write=True) as conn:
                        sync_term_statistics(conn, term_ids)

    def export_work_units(self, work_id: int) -> dict:
        with self.db.connect() as conn:
            conn.execute("BEGIN")
            work, sources, units = _work_snapshot(conn, work_id)
        paths = {source["id"]: source["path"] for source in sources}
        neighbors = _ordered_neighbors(units)
        exported = []
        for unit in units:
            source_path = paths[unit["source_id"]]
            previous, following = neighbors[unit["id"]]
            context = build_four_lens_context(
                unit, Path(source_path), work_blueprint=work["commercial_blueprint_json"],
                prev_digest=previous, next_digest=following,
            )
            exported.append({
                **{key: unit[key] for key in ("source_id", "ordinal", "unit_type", "start_sec", "end_sec",
                                              "contact_sheet_path", "keyframes_json", "physics_json", "transcript_json")},
                "unit_id": unit["id"], "source_path": source_path, "unit_digest": context["digest"],
                "evidence_ids": list(context["evidence"]), "visual_refs": context["visual_refs"],
                "prev_digest": previous, "next_digest": following,
            })
        return {"work": work, "sources": sources, "units": exported, "skill_digests": load_skill_digests(),
                "card_registry": CARD_REGISTRY, "block_guide": BLOCK_GUIDE,
                "four_lens_schema_guide": FOUR_LENS_SCHEMA_GUIDE}

    def apply_lego_batch(self, work_id: int, items: dict[int, dict], *,
                         model_used: str = "", dry_run: bool = False) -> dict:
        return self.apply_analysis(work_id, lego=items, model_used=model_used, dry_run=dry_run)

    def apply_blueprint(self, work_id: int, blueprint: dict, *,
                        model_used: str = "", dry_run: bool = False) -> dict:
        if blueprint is None:
            raise ValueError("全片结构蓝图须为对象")
        return self.apply_analysis(work_id, blueprint=blueprint, model_used=model_used, dry_run=dry_run)

    def apply_lenses_batch(self, work_id: int, items: dict[int, dict], *,
                           model_used: str = "", dry_run: bool = False) -> dict:
        return self.apply_analysis(work_id, lenses=items, model_used=model_used, dry_run=dry_run)

    def apply_analysis(self, work_id: int, *, lego=None, blueprint=None, lenses=None,
                       model_used: str = "", dry_run: bool = False) -> dict:
        with self.db.connect(write=not dry_run) as conn:
            if dry_run:
                conn.execute("BEGIN")
            work, sources, units = _work_snapshot(conn, work_id)
            by_id = {unit["id"]: unit for unit in units}
            blocks = _batch_validate("积木", {} if lego is None else lego, by_id, validate_lego_blocks)
            meta = {"model_used": model_used, "analyzed_at": _utc_now()}
            current_blueprint = work["commercial_blueprint_json"]
            has_blueprint = blueprint is not None
            if has_blueprint:
                merged = merge_work_blueprint(validate_work_blueprint(blueprint), current_blueprint, meta)
                current_blueprint = _stamp_provenance({**merged, "schema_version": 1}, meta)

            reports = {}
            if lenses is not None:
                staged = [dict(unit, lego_blocks_json=blocks[unit["id"]]) if unit["id"] in blocks else unit
                          for unit in units]
                neighbors = _ordered_neighbors(staged)
                paths = {source["id"]: Path(source["path"]) for source in sources}

                def validate(report, unit):
                    previous, following = neighbors[unit["id"]]
                    return _stamp_provenance(validate_four_lens_result(
                        report, unit, source=paths[unit["source_id"]], work_blueprint=current_blueprint,
                        prev_digest=previous, next_digest=following,
                    ), meta)

                reports = _batch_validate("四视角", lenses, {unit["id"]: unit for unit in staged}, validate)

            if not dry_run:
                term_ids, pattern_ids = set(), set()
                for unit_id, payload in blocks.items():
                    _write_lego(conn, by_id[unit_id], payload, model_used, term_ids, pattern_ids)
                if lego is not None and units and work["kind"] == "pending":
                    update(conn, "works", work_id, {"kind": _work_kind(units)})
                if has_blueprint:
                    update(conn, "works", work_id, {"commercial_blueprint_json": current_blueprint})
                for unit_id, report in reports.items():
                    unit = by_id[unit_id]
                    if unit_id in blocks:
                        unit = dict(unit, lego_blocks_json=blocks[unit_id])
                    _write_lenses(conn, unit, report, term_ids)
                if blocks or reports:
                    sync_term_statistics(conn, term_ids)
                if blocks:
                    refresh_patterns(conn, pattern_ids)
        return {"work_id": work_id, "dry_run": dry_run, "lego_updated": len(blocks),
                "blueprint_updated": has_blueprint, "lenses_updated": len(reports)}

    def _queue_inbox_source(self, conn, path, *, track, metadata, batch_id=None):
        if conn.execute("SELECT 1 FROM work_sources WHERE path=? LIMIT 1", (str(path),)).fetchone():
            return None
        work_metadata = {"origin": "inbox"}
        if batch_id:
            work_metadata["batch_id"] = batch_id
        work_id = self._create_work(conn, path.stem, track, work_metadata)
        source_id = conn.execute(
            "INSERT INTO work_sources(work_id,path,original_name,metadata_json) VALUES (?,?,?,?)",
            (work_id, str(path), path.name, encode(metadata)),
        ).lastrowid
        return work_id, self._enqueue(conn, work_id, "inbox"), [source_id]

    def queue_inbox(self, *, track=1, source_metadata=None):
        inbox = self.settings.data_dir / "inbox"
        if not any(path.is_file() and path.suffix.lower() in MEDIA_EXTENSIONS for path in inbox.rglob("*")):
            return []
        jobs = []
        with self.db.connect(write=True) as conn:
            for path in discover_media(inbox):
                job = self._queue_inbox_source(
                    conn, path, track=track, metadata=_source_metadata(path, source_metadata, path.name),
                )
                if job is not None:
                    jobs.append(job)
        return jobs

    def delete_work(self, work_id):
        with self.db.connect(write=True) as conn:
            if conn.execute("SELECT 1 FROM jobs WHERE work_id=? AND status IN ('queued','running')",
                            (work_id,)).fetchone():
                raise BusyWork("作品正在处理中")
            term_ids, pattern_ids = _affected(conn, work_id)
            if conn.execute("DELETE FROM works WHERE id=?", (work_id,)).rowcount == 0:
                raise KeyError(work_id)
            sync_term_statistics(conn, term_ids)
            refresh_patterns(conn, pattern_ids)

