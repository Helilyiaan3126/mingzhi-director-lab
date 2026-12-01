import argparse
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

from .collectors.ego_cu import scan_inbox_batches, validate_inbox_batch
from .config import HOST, PORT, Settings, positive_concurrency
from .db import Database
from .exports import export_share_bundle
from .ingest import BusyWork, IngestService, discover_media, read_metadata
from .llm_router import _finite_float, _invalid_constant, _unique_object


def analysis_flags(parser):
    parser.add_argument("--asr-engine", choices=("whisper", "qwen3", "none"), default="whisper")
    parser.add_argument("--tier", choices=("batch_vision", "pro_vision"))
    parser.add_argument("--physical-only", action="store_true")
    parser.add_argument("--metadata", type=Path, help="以文件名或路径绑定 JSON/CSV 业务元数据")
    parser.add_argument("--concurrency", type=int, help="覆盖模型并发数")


def _load_analysis_file(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_object,
                          parse_constant=_invalid_constant, parse_float=_finite_float)
    except ValueError as exc:
        raise ValueError(f"{path}：{exc}") from exc


def _analysis_items(path):
    value = _load_analysis_file(path)
    if isinstance(value, dict):
        entries = value.items()
    elif isinstance(value, list) and all(isinstance(row, dict) and "unit_id" in row for row in value):
        entries = ((row["unit_id"], {key: data for key, data in row.items() if key != "unit_id"}) for row in value)
    else:
        raise ValueError(f"{path}：须提供以单元 ID 为键的对象或含 unit_id 的数组")
    items = {}
    for raw_id, payload in entries:
        if type(raw_id) is int:
            unit_id = raw_id
        elif isinstance(raw_id, str) and raw_id.isdecimal():
            unit_id = int(raw_id)
        else:
            raise ValueError(f"{path}：无效单元 ID {raw_id!r}")
        if unit_id < 1 or unit_id in items:
            raise ValueError(f"{path}：单元 ID 无效或重复：{unit_id}")
        if isinstance(payload, dict) and len(payload) == 1:
            key = next(iter(payload))
            if key in {"data", "blocks", "report"}:
                payload = payload[key]
        if not isinstance(payload, dict):
            raise ValueError(f"{path}：单元 {unit_id} 的内容须为对象")
        items[unit_id] = payload
    return items


def _apply_analysis(service, args):
    blueprint = _load_analysis_file(args.blueprint_file) if args.blueprint_file else None
    if args.blueprint_file and not isinstance(blueprint, dict):
        raise ValueError(f"{args.blueprint_file}：全片结构蓝图须为对象")
    return service.apply_analysis(
        args.work_id, lego=_analysis_items(args.lego_file) if args.lego_file else None, blueprint=blueprint,
        lenses=_analysis_items(args.lenses_file) if args.lenses_file else None,
        model_used=args.model_used, dry_run=args.dry_run,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(prog="mz", description="明知分析台工具")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("serve", help="启动本机 API")
    ingest = commands.add_parser("ingest", help="导入文件或目录")
    ingest.add_argument("path", type=Path)
    ingest.add_argument("--title")
    ingest.add_argument("--track", type=int, choices=(1, 2), default=1)
    ingest.add_argument("--split", action="store_true", help="目录中每份素材创建独立作品")
    analysis_flags(ingest)
    download = commands.add_parser("download", help="通过 yt-dlp 下载并分析")
    download.add_argument("url")
    download.add_argument("--title")
    download.add_argument("--track", type=int, choices=(1, 2), default=1)
    analysis_flags(download)
    watch = commands.add_parser("watch", help="扫描 data/inbox")
    watch.add_argument("--follow", action="store_true", help="持续扫描")
    watch.add_argument("--interval", type=float, default=5)
    analysis_flags(watch)
    redo = commands.add_parser("reanalyze", help="重新分析作品")
    redo.add_argument("work_id", type=int)
    analysis_flags(redo)
    validate_cmd = commands.add_parser("validate-inbox", help="校验一批或多批收件箱素材")
    validate_cmd.add_argument("--dir", type=Path)
    scan_cmd = commands.add_parser("scan-inbox", help="导入收件箱批次和散放素材")
    scan_cmd.add_argument("--dir", type=Path)
    scan_cmd.add_argument("--track", type=int, choices=(1, 2), default=1)
    analysis_flags(scan_cmd)
    export_cmd = commands.add_parser("export-work-units", help="导出作品镜头及证据上下文")
    export_cmd.add_argument("work_id", type=int)
    export_cmd.add_argument("--out", type=Path)
    share_cmd = commands.add_parser("export-share", help="导出离线分析台与故事板 JPEG")
    share_cmd.add_argument("--work-id", type=int, action="append")
    share_cmd.add_argument("--out-dir", type=Path)
    apply_cmd = commands.add_parser("apply-analysis", help="校验并提交外部分析结果")
    apply_cmd.add_argument("work_id", type=int)
    for name in ("lego", "blueprint", "lenses"):
        apply_cmd.add_argument(f"--{name}-file", type=Path)
    apply_cmd.add_argument("--model-used", default="")
    apply_cmd.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.action == "apply-analysis" and not (args.lego_file or args.blueprint_file or args.lenses_file):
        apply_cmd.error("至少提供 --lego-file、--blueprint-file、--lenses-file 之一")
    try:
        settings = Settings.from_env()
        if (concurrency := getattr(args, "concurrency", None)) is not None:
            settings = replace(settings, llm_concurrency=positive_concurrency(concurrency))
        if args.action == "serve":
            import uvicorn

            from .server import create_app

            uvicorn.run(create_app(settings), host=settings.host, port=settings.port)
            return 0
        if args.action == "validate-inbox":
            result = validate_inbox_batch(args.dir if args.dir is not None else settings.data_dir / "inbox")
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return int(not result["valid"])

        if args.action == "export-share":
            if not settings.db_path.is_file():
                raise ValueError(f"数据库不存在：{settings.db_path}")
            result = export_share_bundle(Database(settings.db_path), args.out_dir or settings.data_dir / "exports",
                                         work_ids=args.work_id)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0

        service = IngestService(settings)
        if args.action in {"export-work-units", "apply-analysis"}:
            if not settings.db_path.is_file():
                raise ValueError(f"数据库不存在：{settings.db_path}")
            if args.action == "export-work-units":
                result = json.dumps(service.export_work_units(args.work_id), ensure_ascii=False, indent=2)
                if args.out is not None:
                    args.out.write_text(result + "\n", encoding="utf-8")
                else:
                    print(result)
            else:
                print(json.dumps(_apply_analysis(service, args), ensure_ascii=False, indent=2))
            return 0

        service.initialize()
        options = {"asr_engine": args.asr_engine, "tier": args.tier, "analyze": not args.physical_only}
        metadata = read_metadata(args.metadata) if args.metadata else None

        def run(work_id, job_id, source_ids):
            service.run_job(work_id, job_id, source_ids, **options)
            return report(job_id)

        def report(job_id):
            job = service.db.get("jobs", job_id)
            print(json.dumps(job, ensure_ascii=False), flush=True)
            return int(job["status"] == "failed")

        if args.action == "scan-inbox":
            jobs = scan_inbox_batches(
                service, inbox_dir=args.dir, track=args.track, execute=True, source_metadata=metadata, **options,
            )
            print(json.dumps(jobs, ensure_ascii=False, indent=2))
            return int(any(job["status"] == "failed" for job in jobs))
        if args.action == "ingest":
            paths = discover_media(args.path)
            if args.split:
                return max(run(*service.queue_paths([path], title=args.title, track=args.track, source_metadata=metadata))
                           for path in paths)
            return run(*service.queue_paths(paths, title=args.title or args.path.resolve().stem,
                                            track=args.track, source_metadata=metadata))
        if args.action == "download":
            work_id, job_id = service.queue_download(args.url, title=args.title, track=args.track)
            service.run_download(work_id, job_id, args.url, source_metadata=metadata, **options)
            return report(job_id)
        if args.action == "reanalyze":
            if metadata:
                raise ValueError("业务元数据在导入时绑定")
            return run(args.work_id, *service.queue_reanalysis(args.work_id))
        if args.interval <= 0:
            raise ValueError("扫描间隔必须大于零")
        status = 0
        while True:
            for job in service.queue_inbox(source_metadata=metadata):
                status = max(status, run(*job))
            if not args.follow:
                return status
            time.sleep(args.interval)
    except (ValueError, OSError, KeyError, BusyWork) as exc:
        print(f"明知分析台：{exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())

