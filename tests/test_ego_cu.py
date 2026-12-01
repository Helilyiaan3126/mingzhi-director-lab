import json
import shutil
from datetime import datetime, timedelta

import pytest
from pydantic import ValidationError

from mz.cli import main
from mz.collectors.ego_cu import (
    CollectionItem,
    CollectionManifest,
    scan_inbox_batches,
    stage_inbox_batch,
    validate_inbox_batch,
)
from mz.config import Settings
from mz.ingest import IngestService, read_metadata


def test_stage_copies_media_and_writes_ingest_metadata(tmp_path, still_file):
    item = CollectionItem(
        filename="参考.PNG", source_url="https://example.test/post/1", platform="bilibili",
        author="作者", title="侧窗光", caption="静帧", tags=["侧光"], metrics={"likes": 13},
        track=2, notes="参考构图",
    )
    manifest = CollectionManifest(batch_id="  构图?01  ", query="构图", platform="bilibili", items=[item])
    original = still_file.read_bytes()
    before = still_file.stat().st_mtime_ns
    inbox = tmp_path / "inbox"
    batch = stage_inbox_batch(inbox, manifest, {item.filename: still_file})

    assert batch == inbox / "构图_01"
    assert (batch / item.filename).read_bytes() == still_file.read_bytes() == original
    assert still_file.stat().st_mtime_ns == before
    assert CollectionManifest.model_validate_json((batch / "manifest.json").read_bytes()) == manifest
    assert read_metadata(batch / "metadata.json") == {
        item.filename: {**item.model_dump(exclude={"filename"}), "batch_id": manifest.batch_id},
    }
    assert datetime.fromisoformat(item.collected_at).utcoffset() == timedelta(0)
    assert datetime.fromisoformat(manifest.created_at).utcoffset() == timedelta(0)


@pytest.mark.parametrize("filename", ["", ".", "..", "../bad.png", r"sub\bad.png", "C:bad.png"])
def test_item_rejects_filename_components(filename):
    with pytest.raises(ValidationError, match="单一名称"):
        CollectionItem(filename=filename)


@pytest.mark.parametrize("batch_id", ["", "  ", "..", "../other", r"nested\other", r"C:\other"])
def test_stage_rejects_invalid_batch_ids(tmp_path, batch_id):
    inbox = tmp_path / "inbox"
    with pytest.raises(ValueError, match="批次 ID"):
        stage_inbox_batch(inbox, CollectionManifest(batch_id=batch_id))
    assert not inbox.exists()


def test_stage_requires_supported_and_present_media(tmp_path, still_file):
    with pytest.raises(ValidationError, match="赛道"):
        CollectionItem(filename="frame.png", track=3)

    manifest = CollectionManifest(batch_id="demo", items=[CollectionItem(filename="frame.txt")])
    inbox = tmp_path / "inbox"
    with pytest.raises(ValueError, match="不支持"):
        stage_inbox_batch(inbox, manifest, {"frame.txt": still_file})
    assert not inbox.exists()

    manifest.items = [CollectionItem(filename="frame.png")]
    with pytest.raises(FileNotFoundError, match="缺少媒体"):
        stage_inbox_batch(inbox, manifest, {"frame.png": still_file}, copy_files=False)
    batch = inbox / "demo"
    batch.mkdir(parents=True)
    target = batch / "frame.png"
    target.write_bytes(b"existing")
    assert stage_inbox_batch(inbox, manifest, {"frame.png": still_file}, copy_files=False) == batch
    assert target.read_bytes() == b"existing"


def test_validate_reports_missing_orphan_and_bad_sidecar(tmp_path, still_file):
    manifest = CollectionManifest(batch_id="demo", items=[CollectionItem(filename=still_file.name)])
    inbox = tmp_path / "inbox"
    batch = stage_inbox_batch(inbox, manifest, {"capture": still_file})
    assert validate_inbox_batch(batch) == {
        "batch_dir": str(batch), "valid": True, "media_count": 1, "matched_metadata": 1,
        "missing_files": [], "orphan_files": [], "errors": [],
    }
    (batch / still_file.name).rename(batch / "orphan.png")
    report = validate_inbox_batch(batch)
    assert report["valid"] is False
    assert report["media_count"] == 1
    assert report["matched_metadata"] == 0
    assert report["missing_files"] == [still_file.name]
    assert report["orphan_files"] == ["orphan.png"]

    (batch / "metadata.json").write_text("[]", encoding="utf-8")
    assert "metadata.json" in validate_inbox_batch(batch)["errors"][0]


def test_validate_aggregates_batches_and_loose_files(tmp_path, still_file):
    inbox = tmp_path / "inbox"
    for batch_id in ("a", "b"):
        manifest = CollectionManifest(batch_id=batch_id, items=[CollectionItem(filename=still_file.name)])
        stage_inbox_batch(inbox, manifest, {still_file.name: still_file})
    report = validate_inbox_batch(inbox)
    assert report["valid"] is True
    assert report["media_count"] == report["matched_metadata"] == 2

    loose = inbox / "loose.png"
    shutil.copy2(still_file, loose)
    report = validate_inbox_batch(inbox)
    assert not report["valid"]
    assert report["orphan_files"] == ["loose.png"]
    (inbox / "metadata.json").write_text(
        json.dumps({str(loose): {"title": "散放静帧"}}), encoding="utf-8",
    )
    report = validate_inbox_batch(inbox)
    assert report["valid"] is True
    assert report["media_count"] == report["matched_metadata"] == 3
    (inbox / "a" / still_file.name).unlink()
    assert validate_inbox_batch(inbox)["missing_files"] == [str(inbox.joinpath("a", still_file.name).relative_to(inbox))]


def test_scan_queues_each_source_once_with_metadata_and_track(tmp_path, still_file, router):
    service = IngestService(Settings(tmp_path / "library"), router)
    service.initialize()
    inbox = service.settings.data_dir / "inbox"
    assert scan_inbox_batches(service, inbox_dir=tmp_path / "absent") == []
    manifest = CollectionManifest(batch_id="reference-1", items=[
        CollectionItem(filename="a.png", track=2, title="批次素材", source_url="https://example.test/1"),
        CollectionItem(filename="b.png", track=1),
    ])
    batch = stage_inbox_batch(inbox, manifest, {"a.png": still_file, "b.png": still_file})
    loose = inbox / "loose.png"
    shutil.copy2(still_file, loose)
    sidecar = read_metadata(batch / "metadata.json")
    sidecar["a.png"]["title"] = "更新标题"
    del sidecar["b.png"]
    (batch / "metadata.json").write_text(json.dumps(sidecar), encoding="utf-8")
    (inbox / "metadata.json").write_text(json.dumps({loose.name: {"track": 3}}), encoding="utf-8")
    manifest_only = stage_inbox_batch(
        inbox, CollectionManifest(batch_id="reference-2", items=[CollectionItem(filename="c.png", track=1)]),
        {"c.png": still_file},
    )
    (manifest_only / "metadata.json").unlink()

    jobs = scan_inbox_batches(service, track=2)
    by_filename = {service.db.get("work_sources", job["source_ids"][0])["original_name"]: job for job in jobs}
    assert set(by_filename) == {"a.png", "b.png", "c.png", loose.name}
    job = by_filename["a.png"]
    assert job["batch_dir"] == str(batch)
    assert job["files"] == [str(batch / "a.png")]
    assert job["status"] == "queued"
    assert service.db.get("jobs", job["job_id"])["kind"] == "inbox"
    assert service.db.get("work_sources", job["source_ids"][0])["metadata_json"] == sidecar["a.png"]
    assert service.db.get("works", job["work_id"])["metadata_json"] == {
        "origin": "inbox", "batch_id": "reference-1",
    }
    assert {name: service.db.get("works", job["work_id"])["track"] for name, job in by_filename.items()} == {
        "a.png": 2, "b.png": 1, "c.png": 1, loose.name: 2,
    }
    c_source = service.db.get("work_sources", by_filename["c.png"]["source_ids"][0])
    assert c_source["metadata_json"]["batch_id"] == "reference-2"
    assert scan_inbox_batches(service) == []
    assert service.queue_inbox() == []
    assert len(service.db.query("SELECT id FROM jobs")) == 4


def test_validate_cli_is_read_only(tmp_path, still_file, monkeypatch, capsys):
    library = tmp_path / "library"
    monkeypatch.setenv("MZ_DATA_DIR", str(library))
    assert main(["validate-inbox"]) == 1
    assert json.loads(capsys.readouterr().out)["errors"]

    inbox = library / "inbox"
    inbox.mkdir(parents=True)
    assert main(["validate-inbox"]) == 1
    assert json.loads(capsys.readouterr().out)["media_count"] == 0

    manifest = CollectionManifest(batch_id="demo", items=[CollectionItem(filename=still_file.name)])
    batch = stage_inbox_batch(inbox, manifest, {still_file.name: still_file})
    assert main(["validate-inbox", "--dir", str(batch)]) == 0
    assert json.loads(capsys.readouterr().out)["valid"] is True
    assert main(["validate-inbox"]) == 0
    assert json.loads(capsys.readouterr().out)["media_count"] == 1
    assert not (library / "mz.db").exists()


def test_scan_cli_executes_physical_jobs_and_reports_failure(tmp_path, still_file, monkeypatch, capsys):
    library = tmp_path / "library"
    monkeypatch.setenv("MZ_DATA_DIR", str(library))
    inbox = tmp_path / "custom-inbox"
    inbox.mkdir()
    shutil.copy2(still_file, inbox / still_file.name)
    (inbox / "bad.png").write_bytes(b"invalid image")
    metadata = tmp_path / "override.csv"
    metadata.write_text(f"filename,track,title\n{still_file.name},2,参考\n", encoding="utf-8")
    args = ["scan-inbox", "--dir", str(inbox), "--physical-only", "--metadata", str(metadata)]
    assert main(args) == 1
    result = json.loads(capsys.readouterr().out)
    assert {job["status"] for job in result} == {"completed", "failed"}
    good = next(job for job in result if job["status"] == "completed")
    assert good["files"] == [str(inbox / still_file.name)]
    service = IngestService(Settings(library))
    assert service.db.get("works", good["work_id"])["track"] == 2
    assert service.db.get("work_sources", good["source_ids"][0])["metadata_json"]["title"] == "参考"
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out) == []
