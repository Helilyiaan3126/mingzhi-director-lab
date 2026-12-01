import json
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from typing import Any

from pydantic import BaseModel, Field, field_validator

from ..config import MEDIA_EXTENSIONS
from ..ingest import IngestService, _source_metadata, read_metadata

_SIDECARS = ("manifest.json", "metadata.json")
_INVALID_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _checked_filename(name: str) -> str:
    if (not name or Path(name).name != name or _INVALID_NAME.search(name)
            or name.endswith((" ", ".")) or PureWindowsPath(name).is_reserved()):
        raise ValueError(f"文件名必须是有效的单一名称：{name!r}")
    return name


class CollectionItem(BaseModel):
    filename: str
    source_url: str = ""
    platform: str = "web"
    author: str = ""
    title: str = ""
    caption: str = ""
    tags: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    track: int = 1
    collected_at: str = Field(default_factory=_utc_now)
    notes: str = ""

    @field_validator("filename")
    @classmethod
    def validate_filename(cls, value: str) -> str:
        return _checked_filename(value)

    @field_validator("track")
    @classmethod
    def validate_track(cls, value: int) -> int:
        if value not in (1, 2):
            raise ValueError("赛道须为 1 或 2")
        return value


class CollectionManifest(BaseModel):
    batch_id: str
    query: str = ""
    platform: str = "web"
    created_at: str = Field(default_factory=_utc_now)
    items: list[CollectionItem] = Field(default_factory=list)


def _manifest_metadata(manifest: CollectionManifest) -> dict[str, dict[str, Any]]:
    return {
        item.filename: {**item.model_dump(mode="json", exclude={"filename"}), "batch_id": manifest.batch_id}
        for item in manifest.items
    }


def _read_manifest(path: Path) -> CollectionManifest:
    return CollectionManifest.model_validate_json(path.read_text(encoding="utf-8-sig"))


def stage_inbox_batch(
    inbox_root: Path,
    manifest: CollectionManifest,
    media_files: dict[str, Path] | None = None,
    *,
    copy_files: bool = True,
) -> Path:
    batch_id = manifest.batch_id.strip()
    if not batch_id or any(char in batch_id for char in "/\\:") or batch_id in {".", ".."}:
        raise ValueError(f"无效批次 ID：{manifest.batch_id!r}")
    safe_batch_id = _checked_filename(_INVALID_NAME.sub("_", batch_id).rstrip(" ."))
    batch_dir = Path(inbox_root).resolve() / safe_batch_id
    if batch_dir.resolve() != batch_dir:
        raise ValueError(f"批次目录指向其他位置：{batch_dir}")

    sources = {key: Path(path) for key, path in (media_files or {}).items()} if copy_files else {}
    by_filename = {path.name.casefold(): path for path in sources.values()}
    source_paths = {path.resolve() for path in sources.values()}
    filenames = set()
    copies = {}
    for item in manifest.items:
        name = _checked_filename(item.filename)
        target = batch_dir / name
        if target.suffix.lower() not in MEDIA_EXTENSIONS:
            raise ValueError(f"不支持的媒体文件：{name}")
        if name.casefold() in filenames:
            raise ValueError(f"批次内文件名重复：{name}")
        filenames.add(name.casefold())
        if target.resolve() != target or (target.exists() and not target.is_file()):
            raise ValueError(f"无效媒体目标：{target}")
        source = _source_metadata(target, sources, name) or by_filename.get(name.casefold())
        if source is None or source.resolve() == target:
            if not target.is_file():
                raise FileNotFoundError(f"批次内缺少媒体：{target}")
            continue
        if not source.is_file():
            raise FileNotFoundError(f"缺少源媒体：{source}")
        if target in source_paths:
            raise ValueError(f"媒体目标与源文件冲突：{target}")
        copies[name] = source

    documents = {
        "manifest.json": manifest.model_dump(mode="json"),
        "metadata.json": _manifest_metadata(manifest),
    }
    for name in documents:
        target = batch_dir / name
        if target.resolve() != target or (target.exists() and not target.is_file()) or target in source_paths:
            raise ValueError(f"无效元数据目标：{target}")

    batch_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=batch_dir) as temporary:
        staging = Path(temporary)
        # 暂存文件使用非媒体名称，避免被收件箱扫描到。
        staged = {name: staging / str(index) for index, name in enumerate((*documents, *copies))}
        for name, source in copies.items():
            shutil.copy2(source, staged[name])
        for name, document in documents.items():
            staged[name].write_text(
                json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8",
            )
        for name, path in staged.items():
            path.replace(batch_dir / name)
    return batch_dir


def _inbox_folders(root: Path):
    if not root.is_dir():
        return
    children = sorted(
        (path for path in root.iterdir() if path.is_dir() and path.resolve() == path),
        key=lambda path: path.name.casefold(),
    )
    for folder in (root, *children):
        media = sorted(
            (path for path in folder.iterdir() if path.suffix.lower() in MEDIA_EXTENSIONS
             and path.is_file() and path.resolve() == path),
            key=lambda path: path.name.casefold(),
        )
        if media or any((folder / name).exists() for name in _SIDECARS):
            yield folder, media


def _validate_folder(folder: Path, media: list[Path], relative_to: Path) -> tuple[int, list[str], list[str], list[str]]:
    manifest_path = folder / "manifest.json"
    metadata_path = folder / "metadata.json"
    prefix = folder.relative_to(relative_to)
    expected = {}
    missing, errors = [], []

    if manifest_path.exists():
        try:
            manifest = _read_manifest(manifest_path)
            for item in manifest.items:
                key = item.filename.casefold()
                if key in expected:
                    errors.append(f"{prefix / manifest_path.name}：文件名重复：{item.filename}")
                expected[key] = item.filename
        except (OSError, ValueError) as exc:
            errors.append(f"{prefix / manifest_path.name}：{exc}")

    if metadata_path.exists():
        try:
            metadata = read_metadata(metadata_path)
            for key, row in metadata.items():
                name = key.replace("\\", "/").rsplit("/", 1)[-1]
                if name and _source_metadata(folder / name, {key: row}, name) is row:
                    expected.setdefault(name.casefold(), name)
                else:
                    missing.append(str(prefix / key))
        except (OSError, ValueError) as exc:
            errors.append(f"{prefix / metadata_path.name}：{exc}")

    names = {path.name.casefold() for path in media}
    missing.extend(str(prefix / name) for key, name in expected.items() if key not in names)
    orphans = [str(prefix / path.name) for path in media if path.name.casefold() not in expected]
    if not media:
        errors.append(f"{folder} 内没有受支持的媒体")
    return len(names & expected.keys()), missing, orphans, errors


def validate_inbox_batch(batch_dir: Path) -> dict[str, Any]:
    """校验单个批次，或汇总根目录内的批次与散放媒体。"""
    directory = Path(batch_dir)
    media_count = matched = 0
    missing, orphans, errors = [], [], []
    try:
        root = directory.resolve()
        folders = list(_inbox_folders(root))
        if not root.is_dir():
            errors.append(f"收件箱目录不存在或不可用：{directory}")
        elif not folders:
            errors.append(f"{directory} 内没有受支持的媒体")
        for folder, media in folders:
            count, folder_missing, folder_orphans, folder_errors = _validate_folder(folder, media, root)
            media_count += len(media)
            matched += count
            missing.extend(folder_missing)
            orphans.extend(folder_orphans)
            errors.extend(folder_errors)
    except (OSError, RuntimeError) as exc:
        errors.append(str(exc))
    return {
        "batch_dir": str(directory),
        "valid": bool(media_count and not (errors or missing or orphans)),
        "media_count": media_count,
        "matched_metadata": matched,
        "missing_files": sorted(missing),
        "orphan_files": sorted(orphans),
        "errors": errors,
    }


def scan_inbox_batches(
    service: IngestService,
    *,
    inbox_dir: Path | None = None,
    track: int = 1,
    asr_engine: str = "whisper",
    tier: str | None = None,
    analyze: bool = True,
    execute: bool = False,
    source_metadata: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """以一份媒体一个作品的方式入队，按已登记的绝对路径去重。"""
    root = Path(inbox_dir if inbox_dir is not None else service.settings.data_dir / "inbox").resolve()
    candidates = []
    for folder, media in _inbox_folders(root):
        if not media:
            continue
        manifest_path = folder / "manifest.json"
        metadata_path = folder / "metadata.json"
        manifest = _read_manifest(manifest_path) if manifest_path.exists() else None
        manifest_metadata = _manifest_metadata(manifest) if manifest else None
        metadata = read_metadata(metadata_path) if metadata_path.exists() else None
        for path in media:
            item_metadata = {
                **_source_metadata(path, manifest_metadata, path.name),
                **_source_metadata(path, metadata, path.name),
                **_source_metadata(path, source_metadata, path.name),
            }
            batch_id = manifest.batch_id if manifest else item_metadata.get("batch_id")
            if batch_id:
                item_metadata["batch_id"] = batch_id
            item_track = str(item_metadata.get("track", ""))
            candidates.append((path, int(item_track) if item_track in {"1", "2"} else track, item_metadata, batch_id))

    jobs = []
    if not candidates:
        return jobs
    with service.db.connect(write=True) as conn:
        for path, item_track, item_metadata, batch_id in candidates:
            job = service._queue_inbox_source(conn, path, track=item_track, metadata=item_metadata, batch_id=batch_id)
            if job is None:
                continue
            work_id, job_id, source_ids = job
            jobs.append({
                "work_id": work_id, "job_id": job_id, "source_ids": source_ids,
                "batch_dir": str(path.parent), "status": "queued", "files": [str(path)],
            })

    if execute:
        for job in jobs:
            service.run_job(
                job["work_id"], job["job_id"], job["source_ids"], asr_engine=asr_engine, tier=tier, analyze=analyze,
            )
            job["status"] = service.db.get("jobs", job["job_id"])["status"]
    return jobs
