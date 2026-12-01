from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.staticfiles import StaticFiles

from .cards import Perspective, build_four_lens_view, object_value, validate_deep_report
from .compilers import COMPILERS, CompileError, compile_packaging_prompt, compile_prompt, remix_lego_blocks
from .config import HOST, MEDIA_EXTENSIONS, PORT, PROJECT_ROOT, Settings, VIDEO_EXTENSIONS
from .db import unpack, update
from .evolution import (
    cluster_patterns, export_proposal_bundle, list_patterns, record_repro_feedback,
    refresh_patterns, transition_term,
)
from .exports import build_video_storyboard_sheet, export_aigc_pack, export_share_bundle, export_work_html, media_type
from .ingest import BusyWork, IngestService, discover_media, index_analysis_terms, read_metadata
from .llm_router import LegoBlocks, RouterError


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class WorkPatch(Payload):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    track: int | None = Field(default=None, ge=1, le=2)
    metadata_json: dict | None = None
    commercial_blueprint_json: dict | None = None
    packaging_notes_json: dict | None = None
    style_bible_json: dict | None = None


class WorkCreate(WorkPatch):
    title: str = Field(min_length=1, max_length=300)
    track: int = Field(default=1, ge=1, le=2)


class ShareExport(Payload):
    work_ids: list[int] | None = None


class AnalysisOptions(Payload):
    asr_engine: Literal["whisper", "qwen3", "none"] = "whisper"
    tier: Literal["batch_vision", "pro_vision"] | None = None
    analyze: bool = True


class IngestRequest(AnalysisOptions):
    path: str | None = None
    paths: list[str] = Field(default_factory=list)
    url: str | None = None
    title: str | None = Field(default=None, min_length=1, max_length=300)
    track: int = Field(default=1, ge=1, le=2)
    metadata_json: dict = Field(default_factory=dict)
    source_metadata_path: str | None = None

    @model_validator(mode="after")
    def check_source(self):
        if sum(map(bool, (self.path, self.paths, self.url))) != 1:
            raise ValueError("请指定 path、paths 或 url 中的一项")
        if any(not path.strip() for path in self.paths) or self.path is not None and not self.path.strip():
            raise ValueError("素材路径不能为空")
        return self


class UnitOverview(Payload):
    mode: Literal["aigc", "live_action", "idea", "shoot", "edit"] | None = None
    summary_zh: str = ""
    full_prompt_zh: str = ""
    full_prompt_en: str = ""
    overviews: dict[Perspective, str] | None = None
    bundle_zh: str | None = None


class UnitPatch(Payload):
    starred: bool | None = None
    user_notes: str | None = None
    quiz_progress_json: dict | None = None
    overview_json: UnitOverview | None = None
    lego_blocks_json: LegoBlocks | None = None
    analysis_cards_json: dict | None = None


class CompileRequest(Payload):
    target: str
    locks: list[str] | dict[str, bool] = Field(default_factory=list)
    overrides: dict[str, dict[str, Any]] = Field(default_factory=dict)
    options: dict[str, Any] = Field(default_factory=dict)
    baseline: Literal["local_cobijada", "cloud_u32"] | None = None
    polish_with_llm: bool | None = None
    official_schema: bool | None = None


class CompilePackagingRequest(Payload):
    engine: Literal["hyperframes", "remotion"] = "hyperframes"
    payload: dict | None = None


class AnalyzeLensesRequest(Payload):
    tier: Literal["batch_vision", "pro_vision"] | None = None


class ReproRequest(Payload):
    score: float | None = Field(ge=0, le=5)
    note: str = ""


class InboxRequest(AnalysisOptions):
    source_metadata_path: str | None = None


class MergeRequest(Payload):
    target_id: int


class ClusterRequest(Payload):
    use_llm: bool = True


class ProposalExport(Payload):
    proposal_ids: list[int] | None = None


def create_app(settings=None, *, router=None):
    settings = settings or Settings.from_env()
    service = IngestService(settings, router)
    db = service.db

    @asynccontextmanager
    async def lifespan(_app):
        service.initialize()
        yield

    app = FastAPI(title="明知分析台 · API", version="0.1.0", lifespan=lifespan)
    app.state.ingest = service

    @app.exception_handler(KeyError)
    async def not_found(_request, _exc):
        return JSONResponse({"detail": "记录不存在"}, status_code=404)

    @app.exception_handler(BusyWork)
    async def busy(_request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(ValueError)
    async def invalid(_request, exc):
        body = {"detail": str(exc)}
        if isinstance(exc, CompileError):
            body["lint"] = exc.issues
        return JSONResponse(body, status_code=422)

    def require(table, row_id):
        row = db.get(table, row_id)
        if row is None:
            raise KeyError(row_id)
        return row

    def sources_for(work_id):
        return db.query("SELECT * FROM work_sources WHERE work_id=? ORDER BY id", (work_id,))

    def public_source(source):
        return {**source, "media_url": f"/api/sources/{source['id']}/media"}

    def public_unit(unit, *, work=None, sibling_units=()):
        prefix = f"/api/units/{unit['id']}"
        return {
            **unit, "starred": bool(unit["starred"]), "media_url": f"/api/sources/{unit['source_id']}/media",
            "thumbnail_url": prefix + "/thumbnail" if unit["thumbnail_path"] else None,
            "contact_sheet_url": prefix + "/contact-sheet" if unit["contact_sheet_path"] else None,
            "keyframes_json": [{**frame, "url": prefix + f"/frames/{frame['index']}"}
                               for frame in unit["keyframes_json"]],
            "four_lens_view": build_four_lens_view(work, unit, sibling_units),
        }

    def units_for(work_id):
        return db.query("SELECT * FROM visual_units WHERE work_id=? ORDER BY source_id,ordinal", (work_id,))

    def public_units(units):
        work_ids = tuple(dict.fromkeys(unit["work_id"] for unit in units))
        if not work_ids:
            return []
        placeholders = ",".join("?" for _ in work_ids)
        works = {row["id"]: row for row in db.query(f"SELECT * FROM works WHERE id IN ({placeholders})", work_ids)}
        siblings = defaultdict(list)
        for row in db.query(f"SELECT * FROM visual_units WHERE work_id IN ({placeholders}) ORDER BY source_id,ordinal",
                            work_ids):
            siblings[row["work_id"]].append(row)
        return [public_unit(unit, work=works.get(unit["work_id"]), sibling_units=siblings[unit["work_id"]])
                for unit in units]

    def ontology_for_compile():
        return db.query("SELECT * FROM ontology_terms WHERE status='canonical' AND mutex_group IS NOT NULL")

    def queued(background, work_id, job_id, source_ids, options):
        background.add_task(service.run_job, work_id, job_id, source_ids, **options)
        return {"work_id": work_id, "job_id": job_id, "status": "queued"}

    def source_metadata(path):
        try:
            return read_metadata(Path(path)) if path else None
        except OSError as exc:
            raise HTTPException(422, f"无法读取元数据：{exc}") from exc

    def file_response(path, *, filename=None, managed=False):
        if not path:
            raise HTTPException(404, "文件不存在")
        resolved = Path(path).resolve()
        if managed and not resolved.is_relative_to((settings.data_dir / "frames").resolve()):
            raise HTTPException(404, "帧文件不存在")
        if not resolved.is_file():
            raise HTTPException(404, "文件不存在")
        return FileResponse(resolved, media_type=media_type(resolved), filename=filename,
                            headers={"Cache-Control": "no-cache, must-revalidate"})

    @app.get("/", include_in_schema=False)
    def index():
        index_path = PROJECT_ROOT / "web" / "index.html"
        if index_path.is_file():
            return FileResponse(index_path, media_type="text/html")
        return HTMLResponse("<!doctype html><html lang='zh-CN'><meta charset='utf-8'>"
                            "<title>明知分析台</title><h1>明知分析台</h1><p>拉片 API 已启动。</p>"
                            "<a href='/docs'>接口文档</a></html>")

    @app.get("/api/health")
    @app.get("/health", include_in_schema=False)
    def health():
        with db.connect() as conn:
            journal = conn.execute("PRAGMA journal_mode").fetchone()[0]
            conn.execute("SELECT count(*) FROM visual_units_fts").fetchone()
        return {"status": "ok", "port": settings.port, "journal_mode": journal, "fts5": True,
                "compilers": list(COMPILERS)}

    @app.get("/api/works")
    def list_works():
        return db.query("""SELECT w.*, (SELECT count(*) FROM visual_units u WHERE u.work_id=w.id)
                           AS unit_count FROM works w ORDER BY w.id DESC""")

    @app.post("/api/works", status_code=201)
    def create_work(body: WorkCreate):
        with db.connect(write=True) as conn:
            data = body.model_dump(exclude_none=True)
            work_id = service._create_work(conn, data.pop("title"), data.pop("track"), data.pop("metadata_json", None))
            update(conn, "works", work_id, data)
        return require("works", work_id)

    @app.get("/api/works/{work_id:int}")
    def get_work(work_id: int):
        work = require("works", work_id)
        return {**work, "sources": [public_source(source) for source in sources_for(work_id)],
                "storyboard_url": f"/api/works/{work_id}/storyboard",
                "unit_count": len(units_for(work_id))}

    @app.patch("/api/works/{work_id:int}")
    def patch_work(work_id: int, body: WorkPatch):
        with db.connect(write=True) as conn:
            update(conn, "works", work_id, body.model_dump(exclude_none=True))
        return require("works", work_id)

    @app.delete("/api/works/{work_id:int}", status_code=204)
    def delete_work(work_id: int):
        service.delete_work(work_id)

    @app.post("/api/works/ingest", status_code=202)
    @app.post("/api/works/{work_id:int}/ingest", status_code=202)
    def ingest(body: IngestRequest, background: BackgroundTasks, work_id: int | None = None):
        options = body.model_dump(include={"asr_engine", "tier", "analyze"})
        kwargs = {"title": body.title, "track": body.track, "metadata": body.metadata_json, "work_id": work_id}
        try:
            metadata = source_metadata(body.source_metadata_path)
            if body.url:
                work_id, job_id = service.queue_download(body.url, **kwargs)
                background.add_task(service.run_download, work_id, job_id, body.url, source_metadata=metadata, **options)
                return {"work_id": work_id, "job_id": job_id, "status": "queued"}
            paths = [media for location in (body.paths or [body.path]) for media in discover_media(Path(location))]
            if body.path and not body.title and Path(body.path).is_dir():
                kwargs["title"] = Path(body.path).resolve().name
            work_id, job_id, source_ids = service.queue_paths(paths, source_metadata=metadata, **kwargs)
        except OSError as exc:
            raise HTTPException(422, f"无法读取来源：{exc}") from exc
        return queued(background, work_id, job_id, source_ids, options)

    @app.post("/api/works/upload", status_code=202, openapi_extra={
        "requestBody": {"required": True, "content": {"application/octet-stream": {
            "schema": {"type": "string", "format": "binary"}
        }}}
    })
    async def upload(request: Request, background: BackgroundTasks, filename: str = Query(min_length=1, max_length=300),
                     title: str | None = Query(None, min_length=1, max_length=300),
                     work_id: int | None = None, track: int = Query(1, ge=1, le=2),
                     asr_engine: Literal["whisper", "qwen3", "none"] = "whisper", analyze: bool = True,
                     tier: Literal["batch_vision", "pro_vision"] | None = None,
                     source_metadata_path: str | None = None):
        original = Path(filename.replace("\\", "/")).name
        suffix = Path(original).suffix.lower()
        if suffix not in MEDIA_EXTENSIONS:
            raise HTTPException(415, "不支持的媒体扩展名")
        if not request.headers.get("content-type", "").lower().startswith(("application/octet-stream", "image/", "video/")):
            raise HTTPException(415, "请求正文应为媒体文件原始二进制")
        metadata = source_metadata(source_metadata_path)
        managed = settings.data_dir / "media" / f"{uuid4().hex}{suffix}"
        try:
            with managed.open("xb") as file:
                async for chunk in request.stream():
                    file.write(chunk)
            if not managed.stat().st_size:
                raise HTTPException(422, "上传文件为空")
            work_id, job_id, source_ids = service.queue_paths(
                [managed], title=title or Path(original).stem, track=track, work_id=work_id,
                original_names={managed.resolve(): original}, source_metadata=metadata,
            )
        except BaseException:
            managed.unlink(missing_ok=True)
            raise
        return queued(background, work_id, job_id, source_ids,
                      {"asr_engine": asr_engine, "analyze": analyze, "tier": tier})

    @app.post("/api/works/inbox/scan", status_code=202)
    def scan_inbox(background: BackgroundTasks, body: InboxRequest | None = None):
        body = body or InboxRequest()
        options = body.model_dump(exclude={"source_metadata_path"})
        metadata = source_metadata(body.source_metadata_path)
        return [queued(background, *job, options) for job in service.queue_inbox(source_metadata=metadata)]

    @app.post("/api/works/{work_id:int}/reanalyze", status_code=202)
    def reanalyze(work_id: int, background: BackgroundTasks, body: AnalysisOptions | None = None):
        job_id, source_ids = service.queue_reanalysis(work_id)
        return queued(background, work_id, job_id, source_ids, (body or AnalysisOptions()).model_dump())

    @app.get("/api/jobs")
    def jobs(work_id: int | None = None, limit: int = Query(50, ge=1, le=200)):
        if work_id is None:
            return db.query("SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (limit,))
        return db.query("SELECT * FROM jobs WHERE work_id=? ORDER BY id DESC LIMIT ?", (work_id, limit))

    @app.get("/api/jobs/{job_id:int}")
    def job(job_id: int):
        return require("jobs", job_id)

    @app.get("/api/works/{work_id:int}/units")
    def list_units(work_id: int):
        work = require("works", work_id)
        units = units_for(work_id)
        return [public_unit(unit, work=work, sibling_units=units) for unit in units]

    @app.get("/api/units/{unit_id:int}")
    def get_unit(unit_id: int):
        return public_units([require("visual_units", unit_id)])[0]

    @app.patch("/api/units/{unit_id:int}")
    def patch_unit(unit_id: int, body: UnitPatch):
        with db.connect(write=True) as conn:
            previous = unpack(conn.execute("SELECT * FROM visual_units WHERE id=?", (unit_id,)).fetchone())
            if previous is None:
                raise KeyError(unit_id)
            values = body.model_dump(exclude_none=True)
            if body.overview_json is not None:
                overview = body.overview_json.model_dump(exclude_unset=True, exclude_none=True)
                current = previous["overview_json"]
                if "overviews" in overview:
                    overview["overviews"] = {**object_value(current.get("overviews")), **overview["overviews"]}
                values["overview_json"] = {**current, **overview}
            if body.lego_blocks_json is not None or body.analysis_cards_json is not None:
                if conn.execute("SELECT 1 FROM jobs WHERE work_id=? AND status IN ('queued','running')",
                                (previous["work_id"],)).fetchone():
                    raise BusyWork("作品正在分析，请在完成后修改积木或分析卡片")
                if body.analysis_cards_json:
                    values["analysis_cards_json"] = validate_deep_report(body.analysis_cards_json, previous, source="deep_v1")
                index_analysis_terms(conn, unit_id, values.get("lego_blocks_json", previous["lego_blocks_json"]),
                                     values.get("analysis_cards_json", previous["analysis_cards_json"]))
            if body.lego_blocks_json is not None:
                pattern_ids = [row[0] for row in conn.execute(
                    "SELECT pattern_id FROM pattern_units WHERE unit_id=?", (unit_id,))]
                conn.execute("DELETE FROM pattern_units WHERE unit_id=?", (unit_id,))
                refresh_patterns(conn, pattern_ids)
                values["compiled_prompts_json"] = {}
            update(conn, "visual_units", unit_id, values)
        return get_unit(unit_id)

    @app.post("/api/units/{unit_id:int}/compile")
    def compile_unit(unit_id: int, body: CompileRequest):
        unit = require("visual_units", unit_id)
        blocks = remix_lego_blocks(unit["lego_blocks_json"], body.locks, body.overrides)
        if not blocks:
            raise CompileError("当前单元没有积木可编译")
        for key in blocks:
            field = LegoBlocks.model_fields[key]
            try:
                blocks[key] = field.annotation.model_validate(blocks[key]).model_dump()
            except ValueError as exc:
                raise CompileError(f"积木字段校验失败：{key}，{exc}") from exc
        options = {**body.options, **body.model_dump(exclude_none=True, include={
            "baseline", "polish_with_llm", "official_schema",
        })}
        result = compile_prompt(body.target, blocks, unit=unit, options=options, router=service.router,
                                ontology=ontology_for_compile())
        with db.connect(write=True) as conn:
            current = unpack(conn.execute("SELECT * FROM visual_units WHERE id=?", (unit_id,)).fetchone())
            if current is None:
                raise KeyError(unit_id)
            if current["lego_blocks_json"] != unit["lego_blocks_json"]:
                raise BusyWork("积木已更新，请重新编译")
            update(conn, "visual_units", unit_id, {
                "compiled_prompts_json": {**current["compiled_prompts_json"], body.target: result},
            })
        return result

    @app.post("/api/units/{unit_id:int}/compile-packaging")
    def compile_packaging(unit_id: int, body: CompilePackagingRequest):
        unit = require("visual_units", unit_id)
        payload = body.payload
        if payload is None:
            view = public_units([unit])[0]["four_lens_view"]
            payload = next((card["payload"] for card in view["cards"] if card["type_id"] == "E04"), None)
            if payload is None:
                raise CompileError("当前单元没有包装规格可编译")
        return compile_packaging_prompt(payload, engine=body.engine, unit=unit)

    @app.post("/api/units/{unit_id:int}/analyze-lenses")
    def analyze_lenses(unit_id: int, body: AnalyzeLensesRequest | None = None):
        try:
            unit = service.analyze_unit_lenses(unit_id, tier=body.tier if body else None)
        except (RouterError, OSError) as exc:
            raise HTTPException(502, str(exc)) from exc
        return public_units([unit])[0]

    @app.post("/api/units/{unit_id:int}/repro")
    def repro(unit_id: int, body: ReproRequest):
        return public_units([record_repro_feedback(db, unit_id, body.score, body.note)])[0]

    @app.get("/api/works/{work_id:int}/media")
    @app.head("/api/works/{work_id:int}/media")
    def work_media(work_id: int):
        require("works", work_id)
        sources = sources_for(work_id)
        primary = next((source for source in sources if Path(source["path"]).suffix.lower() in VIDEO_EXTENSIONS),
                       sources[0] if sources else None)
        return file_response(primary["path"] if primary else None)

    @app.get("/api/sources/{source_id:int}/media")
    @app.head("/api/sources/{source_id:int}/media")
    def source_media(source_id: int):
        return file_response(require("work_sources", source_id)["path"])

    @app.get("/api/units/{unit_id:int}/thumbnail")
    def thumbnail(unit_id: int):
        return file_response(require("visual_units", unit_id)["thumbnail_path"], managed=True)

    @app.get("/api/units/{unit_id:int}/contact-sheet")
    def contact_sheet(unit_id: int):
        return file_response(require("visual_units", unit_id)["contact_sheet_path"], managed=True)

    @app.get("/api/units/{unit_id:int}/frames/{index:int}")
    def frame(unit_id: int, index: int):
        unit = require("visual_units", unit_id)
        path = next((frame["path"] for frame in unit["keyframes_json"] if frame["index"] == index), None)
        return file_response(path, managed=True)

    @app.get("/api/units/{unit_id:int}/export-aigc-pack")
    def export_unit(unit_id: int):
        unit = require("visual_units", unit_id)
        source = require("work_sources", unit["source_id"])
        output = export_aigc_pack(unit, source, settings.data_dir / "exports", ontology_for_compile())
        return file_response(output, filename=f"unit-{unit_id}-aigc.zip")

    @app.get("/api/works/{work_id:int}/export")
    def export_work(work_id: int):
        work = require("works", work_id)
        output = export_work_html(work, sources_for(work_id), units_for(work_id), settings.data_dir / "exports")
        return file_response(output, filename=f"work-{work_id}.html")

    @app.get("/api/works/{work_id:int}/storyboard")
    def work_storyboard(work_id: int):
        work = require("works", work_id)
        exports = settings.data_dir / "exports"
        exports.mkdir(parents=True, exist_ok=True)
        output = exports / f"work-{work_id}-{uuid4().hex[:8]}-storyboard.jpg"
        build_video_storyboard_sheet(work, units_for(work_id), output)
        return file_response(output, filename=f"work-{work_id}-storyboard.jpg")

    @app.post("/api/export-share")
    def export_share(body: ShareExport | None = None):
        result = export_share_bundle(db, settings.data_dir / "exports", work_ids=body.work_ids if body else None)
        return {
            **result,
            **{f"{name}_url": f"/api/exports/{Path(result[f'{name}_path']).name}" for name in ("html", "overview")},
            "storyboards": [{**item, "url": f"/api/exports/{Path(item['path']).name}"}
                            for item in result["storyboards"]],
        }

    @app.get("/api/search")
    def search(q: str = Query(min_length=1, max_length=350), work_id: int | None = None,
               limit: int = Query(50, ge=1, le=200)):
        return public_units(db.search(q, work_id=work_id, limit=limit))

    @app.get("/api/ontology")
    def ontology(status: Literal["canonical", "candidate", "archived"] | None = None,
                 perspective: Perspective | None = None):
        filters = {key: value for key, value in {"status": status, "perspective": perspective}.items()
                   if value is not None}
        where = " WHERE " + " AND ".join(f"{key}=?" for key in filters) if filters else ""
        return db.query(f"SELECT * FROM ontology_terms{where} ORDER BY status,seen_count DESC,id", tuple(filters.values()))

    @app.post("/api/ontology/{term_id:int}/promote")
    def promote(term_id: int):
        return transition_term(db, term_id, "promote")

    @app.post("/api/ontology/{term_id:int}/archive")
    def archive(term_id: int):
        return transition_term(db, term_id, "archive")

    @app.post("/api/ontology/{term_id:int}/merge")
    def merge(term_id: int, body: MergeRequest):
        return transition_term(db, term_id, "merge", target_id=body.target_id)

    @app.get("/api/patterns")
    def patterns():
        return list_patterns(db)

    @app.post("/api/patterns/cluster")
    def cluster(body: ClusterRequest | None = None):
        return cluster_patterns(db, service.router if (body or ClusterRequest()).use_llm else None)

    @app.get("/api/proposals")
    def proposals(status: str | None = None):
        if status:
            return db.query("SELECT * FROM evolution_proposals WHERE status=? ORDER BY id DESC", (status,))
        return db.query("SELECT * FROM evolution_proposals ORDER BY id DESC")

    @app.post("/api/proposals/export")
    def export_proposals(body: ProposalExport | None = None):
        result = export_proposal_bundle(db, settings.data_dir / "exports", (body or ProposalExport()).proposal_ids)
        return {**result, **{f"{fmt}_url": f"/api/exports/{Path(result[f'{fmt}_path']).name}" for fmt in ("json", "markdown")}}

    @app.get("/api/exports/{filename}")
    def download_export(filename: str):
        root = (settings.data_dir / "exports").resolve()
        path = (root / filename).resolve()
        if path.parent != root:
            raise HTTPException(404, "文件不存在")
        return file_response(path, filename=path.name)

    app.mount("/", StaticFiles(directory=PROJECT_ROOT / "web"), name="web")
    return app


app = create_app()


def main():
    import uvicorn

    settings = Settings.from_env()
    uvicorn.run("mz.server:app", host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()

