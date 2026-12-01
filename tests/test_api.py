import io
import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from mz.config import Settings
from mz.server import create_app

def test_storyboard_sheets_are_jpeg_and_use_first_keyframe(tmp_path):
    from PIL import Image

    from mz.exports import build_phase_overview_sheet, build_video_storyboard_sheet

    evidence = tmp_path / "关键帧.png"
    Image.new("RGB", (320, 180), "#fa1500").save(evidence)
    work = {"title": "风格样片", "track": 2, "kind": "video",
            "commercial_blueprint_json": {"hook_3s": "第一幕钩子", "model_used": "test-model"}}
    unit = {"ordinal": 2, "source_id": 1, "unit_type": "shot", "start_sec": 0, "end_sec": 3.2,
            "thumbnail_path": str(tmp_path / "missing.png"), "keyframes_json": [{"path": str(evidence)}],
            "physics_json": {"width": 320, "height": 180, "motion_energy_peak": 2.1},
            "analysis_cards_json": {"source": "deep_v1", "e04_status": "active", "model_used": "test-model"}}
    storyboard, overview = tmp_path / "storyboard.jpg", tmp_path / "overview.jpg"
    result = build_video_storyboard_sheet(work, [unit], storyboard, max_width=960)
    poster = build_phase_overview_sheet([(work, [unit])], overview, max_width=960)
    for path, expected, sample in ((storyboard, result.size, (170, 200)), (overview, poster.size, (60, 210))):
        with Image.open(path) as image:
            assert image.format == "JPEG" and image.size == expected
            assert image.width <= 960 and image.height > 180
            r, g, b = image.getpixel(sample)
            assert r > 200 and g < 55 and b < 55


@pytest.fixture
def share_library(api, video_samples):
    client, service = api
    title = '分享 </ScRiPt><img src=x onerror="globalThis.shareInjected=true"><!--<script>'
    work_id, units = import_from(client, video_samples["cut"], title=title, track=2, asr_engine="none")
    blueprint = {"hook_3s": "开场钩子", "structure_axis": [{"phase": "开场", "time_range": "0–1s"}]}
    assert client.patch(f"/api/works/{work_id}", json={"commercial_blueprint_json": blueprint}).is_success
    other_work = client.post("/api/works", json={"title": "未选作品"}).json()["id"]
    with service.db.connect(write=True) as conn:
        conn.executemany("INSERT INTO ontology_terms(canonical) VALUES(?)", [("包内候选",), ("包外候选",)])
        conn.execute("UPDATE visual_units SET terms_json=? WHERE id=?",
                     (json.dumps(["包内候选"], ensure_ascii=False), units[0]["id"]))
        conn.execute("INSERT INTO pattern_cards(fingerprint,title,summary) VALUES('share','招式示例','拆解记录')")
    return client, service, work_id, other_work, title, blueprint


def test_share_bundle_api_downloads_and_safe_deduplicated_payload(share_library):
    import re
    from base64 import b64decode

    from PIL import Image

    client, service, work_id, other_work, title, blueprint = share_library
    assert client.post("/api/export-share", json={"work_ids": [999999]}).status_code == 422
    response = client.post("/api/export-share", json={"work_ids": [work_id, work_id]})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["work_count"] == 1 and result["unit_count"] == 2
    html = client.get(result["html_url"])
    assert html.is_success and len(html.content) == result["html_bytes"]
    assert title not in html.text and "data:video/" not in html.text and "<script type=\"module\"" not in html.text
    assert "<\\/ScRiPt>" in html.text
    assert "url(\"/assets/" not in html.text and "data:font/woff2;base64," in html.text
    assert "data:image/svg+xml;base64," in html.text
    data = json.loads(re.search(r'<script id="mz-bundle-data" type="application/json">(.*?)</script>', html.text).group(1))
    work = data["works"][0]
    assert work["id"] == work_id and work["title"] == title
    assert work["commercial_blueprint_json"] == blueprint and work["sources"][0]["media_url"] == ""
    assert "path" not in work["sources"][0]
    assert data["patterns"][0]["title"] == "招式示例"
    assert any(term["canonical"] == "包内候选" and term["status"] == "candidate" for term in data["ontology"])
    assert not any(term["canonical"] == "包外候选" for term in data["ontology"])
    assert any(term["status"] == "canonical" for term in data["ontology"])
    assets = data["assets"]
    storyboard_key = work["storyboard_url"].split("://")[1]
    assert assets[storyboard_key].startswith("data:image/webp;base64,")
    referenced = {storyboard_key}
    for unit in data["units"]:
        assert unit["media_mode"] == "thumbnail_only" and unit["media_url"] == ""
        assert unit["four_lens_view"] and unit["contact_sheet_url"] == f"canvas://unit-{unit['id']}"
        urls = [frame["url"] for frame in unit["keyframes_json"]]
        assert unit["thumbnail_url"] in urls
        referenced.update(url.split("://")[1] for url in urls)
    assert referenced == assets.keys() and len(referenced) == 1 + sum(len(unit["keyframes_json"]) for unit in data["units"])
    for asset in assets.values():
        with Image.open(io.BytesIO(b64decode(asset.split(",")[1]))) as decoded:
            assert decoded.format == "WEBP"
    for route, nbytes in [(result["overview_url"], result["overview_bytes"]),
                          (result["storyboards"][0]["url"], result["storyboards"][0]["bytes"]),
                          (client.get(f"/api/works/{work_id}").json()["storyboard_url"], None)]:
        jpeg = client.get(route)
        assert jpeg.status_code == 200 and jpeg.headers["content-type"] == "image/jpeg"
        if nbytes is not None:
            assert len(jpeg.content) == nbytes
        with Image.open(io.BytesIO(jpeg.content)) as image:
            assert image.format == "JPEG"
    assert client.get("/api/works/999999/storyboard").status_code == 404
    assert client.post("/api/export-share").json()["work_count"] == 2
    assert service.db.get("works", other_work)["title"] == "未选作品"


def test_share_cli_exports_existing_db(share_library, blocks, monkeypatch, tmp_path, capsys):
    import re
    from mz.cli import main

    _, service, work_id, other_work, *_ = share_library
    with service.db.connect(write=True) as conn:
        conn.execute("UPDATE visual_units SET lego_blocks_json=? WHERE work_id=?",
                     (json.dumps(blocks, ensure_ascii=False), work_id))
    monkeypatch.setenv("MZ_DATA_DIR", str(service.settings.data_dir))
    out = tmp_path / "share-cli"
    assert main(["export-share", "--work-id", str(work_id), "--work-id", str(other_work),
                 "--out-dir", str(out)]) == 0
    bundle = json.loads(capsys.readouterr().out)
    assert bundle["work_count"] == 2 and bundle["unit_count"] == 2
    assert [item["work_id"] for item in bundle["storyboards"]] == [other_work, work_id]
    assert Path(bundle["html_path"]).parent == out and Path(bundle["html_path"]).is_file()
    page = Path(bundle["html_path"]).read_text(encoding="utf-8")
    payload = json.loads(re.search(r'<script id="mz-bundle-data" type="application/json">(.*?)</script>', page).group(1))
    compiled_unit = next(u for u in payload["units"] if u["work_id"] == work_id)
    assert set(compiled_unit["compiled_prompts_json"]) == {"static_asset", "minimax_h3", "seedance_25"}


@pytest.fixture
def api(tmp_path, router):
    settings = Settings(tmp_path / "library")
    app = create_app(settings, router=router)
    with TestClient(app) as client:
        yield client, app.state.ingest


def import_from(client, path, **options):
    response = client.post("/api/works/ingest", json={"path": str(path), **options})
    assert response.status_code == 202, response.text
    result = response.json()
    jobs = client.get(f"/api/jobs/{result['job_id']}").json()
    assert jobs["status"] == "completed", jobs
    assert jobs["progress"] == 1
    return result["work_id"], client.get(f"/api/works/{result['work_id']}/units").json()


def test_health_work_crud_and_track_two_slots(api):
    client, _ = api
    health = client.get("/api/health").json()
    assert health == {"status": "ok", "port": 8194, "journal_mode": "wal", "fts5": True,
                      "compilers": ["static_asset", "minimax_h3", "seedance_25"]}
    assert client.get("/").status_code == 200
    assert client.app.title == "明知分析台 · API"
    paths = client.get("/openapi.json").json()["paths"]
    operation_ids = [method["operationId"] for methods in paths.values() for method in methods.values()]
    assert len(operation_ids) == len(set(operation_ids))
    response = client.post("/api/works", json={"title": "暖场广告", "track": 2,
                                              "commercial_blueprint_json": {"structure": ["开场"]}})
    assert response.status_code == 201
    work_id = response.json()["id"]
    route = f"/api/works/{work_id}"
    work = client.patch(route, json={"packaging_notes_json": {"subtitle": "短片"}}).json()
    assert work["track"] == 2 and work["commercial_blueprint_json"]["structure"] == ["开场"]
    assert work["packaging_notes_json"]["subtitle"] == "短片"
    assert client.get("/api/works").json()[0]["unit_count"] == 0
    assert client.delete(route).status_code == 204
    assert client.get(route).status_code == 404


def test_gallery_metadata_style_bible_artifacts_and_portable_html(api, still_file, router, tmp_path):
    client, service = api
    gallery = tmp_path / "图集"
    gallery.mkdir()
    for name in ("甲.png", "乙.png"):
        (gallery / name).write_bytes(still_file.read_bytes())
    metadata = tmp_path / "业务.csv"
    metadata.write_text("filename,scene,product\n甲.png,场景A,甲商品\n乙.png,场景B,乙商品\n", encoding="utf-8-sig")
    work_id, units = import_from(client, gallery, source_metadata_path=str(metadata), title="<b>靛色图集</b>")
    work = client.get(f"/api/works/{work_id}").json()
    assert work["kind"] == "gallery" and len(units) == 2
    assert len(router.stills) == 2 and "柔和侧光" in work["style_bible_json"]["summary_zh"]
    assert {source["original_name"]: source["metadata_json"]["product"] for source in work["sources"]} == {
        "甲.png": "甲商品", "乙.png": "乙商品",
    }
    assert Path(work["sources"][0]["path"]).parent == gallery
    assert client.get(units[0]["thumbnail_url"]).headers["content-type"] == "image/jpeg"
    response = client.get(f"/api/works/{work_id}/export")
    assert response.status_code == 200
    assert "data:image/png;base64," in response.text and "data:image/jpeg;base64," in response.text
    assert "&lt;b&gt;靛色图集&lt;/b&gt;" in response.text
    assert "/api/" not in response.text


def test_upload_imports_only_managed_copy_and_rejects_invalid_payload(api, still_file):
    client, service = api
    before = sha256(still_file.read_bytes()).digest()
    upload = client.post("/api/works/upload", params={"filename": "../定妆.png", "analyze": "false"},
                         content=still_file.read_bytes(), headers={"content-type": "application/octet-stream"})
    assert upload.status_code == 202
    work = client.get(f"/api/works/{upload.json()['work_id']}").json()
    source = work["sources"][0]
    assert source["original_name"] == "定妆.png"
    path = Path(source["path"])
    assert path.parent == service.settings.data_dir / "media"
    assert sha256(path.read_bytes()).digest() == before
    assert sha256(still_file.read_bytes()).digest() == before
    assert client.post("/api/works/upload", params={"filename": "file.exe"}, content=b"bad").status_code == 415
    assert client.post("/api/works/upload", params={"filename": "file.png"}, content=b"",
                       headers={"content-type": "image/png"}).status_code == 422


def test_upload_and_inbox_accept_tier_and_source_metadata(api, still_file, router, tmp_path):
    client, service = api
    metadata = tmp_path / "metadata.json"
    metadata.write_text(json.dumps({still_file.name: {"series": "定妆"}}), encoding="utf-8")
    upload = client.post("/api/works/upload", params={
        "filename": still_file.name, "tier": "pro_vision", "source_metadata_path": str(metadata),
    }, content=still_file.read_bytes(), headers={"content-type": "image/png"})
    assert upload.status_code == 202, upload.text
    (service.settings.data_dir / "inbox" / still_file.name).write_bytes(still_file.read_bytes())
    inbox = client.post("/api/works/inbox/scan", json={
        "tier": "batch_vision", "source_metadata_path": str(metadata),
    })
    assert inbox.status_code == 202, inbox.text
    for result in (upload.json(), *inbox.json()):
        work = client.get(f"/api/works/{result['work_id']}").json()
        assert work["sources"][0]["metadata_json"] == {"series": "定妆"}
    assert [call[2] for call in router.calls] == ["pro_vision", "batch_vision"]


def test_range_206_actual_bytes_and_frame_routes(api, video_samples):
    client, _ = api
    work_id, units = import_from(client, video_samples["continuous"], analyze=False)
    unit = units[0]
    assert (unit["unit_type"], unit["start_sec"], unit["end_sec"]) == ("shot", 0, 15)
    complete = video_samples["continuous"].read_bytes()
    for path in (f"/api/works/{work_id}/media", unit["media_url"]):
        response = client.get(path, headers={"Range": "bytes=8-39"})
        assert response.status_code == 206, response.text
        assert response.content == complete[8:40]
        assert response.headers["content-range"] == f"bytes 8-39/{len(complete)}"
        assert response.headers["accept-ranges"] == "bytes"
    invalid = client.get(unit["media_url"], headers={"Range": f"bytes={len(complete) + 1}-"})
    assert invalid.status_code == 416
    assert client.head(unit["media_url"]).headers["content-length"] == str(len(complete))
    assert client.get(unit["contact_sheet_url"]).status_code == 200
    assert client.get(unit["keyframes_json"][0]["url"]).content.startswith(b"\xff\xd8")
    assert client.get(f"/api/units/{unit['id']}/frames/99").status_code == 404


def test_patch_fts_compile_aigc_zip_and_reanalysis_preserve_unit(api, still_file):
    client, _ = api
    work_id, units = import_from(client, still_file, title="古镇傍晚")
    unit_id = units[0]["id"]
    route = f"/api/units/{unit_id}"
    entry = client.patch(route, json={"starred": True, "user_notes": "松针留影，挂在逆光的位置。",
                                      "quiz_progress_json": {"B01": "known"}}).json()
    assert entry["starred"]
    assert client.get("/api/search", params={"q": "plain_why_zh"}).json() == []
    for query in ("松针留影", "逆光", "古镇傍晚", "cinematic film", '"; DROP TABLE'):
        result = client.get("/api/search", params={"q": query, "work_id": work_id})
        assert result.status_code == 200
        assert [item["id"] for item in result.json()] == ([] if "DROP" in query else [unit_id])
    response = client.post(route + "/compile", json={"target": "static_asset", "locks": ["B02"], "overrides": {
        "B01": {"prompt_zh": "东方水墨", "prompt_en": "Eastern ink wash"},
    }})
    assert response.status_code == 200, response.text
    assert "东方水墨" in response.json()["prompt_zh"]
    assert client.post(route + "/repro", json={"score": 4.5, "note": "光向正确"}).json()["repro_score"] == 4.5
    pack = client.get(route + "/export-aigc-pack")
    assert pack.status_code == 200
    with ZipFile(io.BytesIO(pack.content)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert "references/source.png" in archive.namelist()
        assert len(manifest["compiled_prompts"]) == 3
        assert "prompts/seedance_25.blocking.json" in archive.namelist()
    next_job = client.post(f"/api/works/{work_id}/reanalyze", json={"analyze": False})
    assert next_job.status_code == 202
    refreshed = client.get(route).json()
    assert refreshed["starred"] and refreshed["repro_score"] == 4.5
    assert refreshed["quiz_progress_json"] == {"B01": "known"}
    assert refreshed["compiled_prompts_json"]["static_asset"]["prompt_zh"] == response.json()["prompt_zh"]
    assert client.patch(f"/api/works/{work_id}", json={"title": "长街初晴"}).status_code == 200
    assert not client.get("/api/search", params={"q": "古镇傍晚"}).json()
    assert client.get("/api/search", params={"q": "长街初晴"}).json()[0]["id"] == unit_id
    assert client.delete(f"/api/works/{work_id}").status_code == 204
    assert client.get("/api/search", params={"q": "松针留影"}).json() == []


def test_inbox_scan_de_duplicates_and_failed_job_is_reported(api, still_file):
    client, service = api
    inbox = service.settings.data_dir / "inbox"
    (inbox / "测试.png").write_bytes(still_file.read_bytes())
    (inbox / "损坏.jpg").write_bytes(b"this is not a jpeg")
    result = client.post("/api/works/inbox/scan", json={"analyze": False}).json()
    assert len(result) == 2
    jobs = [client.get(f"/api/jobs/{item['job_id']}").json() for item in result]
    assert {job["status"] for job in jobs} == {"failed", "completed"}
    assert any(job["error"] and job["warnings_json"] for job in jobs)
    assert client.post("/api/works/inbox/scan", json={"analyze": False}).json() == []


def test_download_job_binds_metadata_without_real_network(api, still_file, tmp_path, monkeypatch):
    from mz import ingest

    client, service = api
    destination = service.settings.data_dir / "media" / "download.png"
    destination.write_bytes(still_file.read_bytes())
    monkeypatch.setattr(ingest, "download_media", lambda url, settings: (destination, "下载静图.png"))
    data = tmp_path / "metadata.json"
    data.write_text(json.dumps({"下载静图.png": {"brand": "样品"}}), encoding="utf-8")
    response = client.post("/api/works/ingest", json={"url": "https://example.com/sample",
                                                    "source_metadata_path": str(data), "analyze": False})
    assert response.status_code == 202, response.text
    result = response.json()
    assert client.get(f"/api/jobs/{result['job_id']}").json()["status"] == "completed"
    work = client.get(f"/api/works/{result['work_id']}").json()
    assert work["sources"][0]["metadata_json"] == {"brand": "样品", "source_url": "https://example.com/sample"}


def test_evolution_api_exports_and_dirty_paths_are_rejected(api, still_file):
    from mz.evolution import extract_terms

    client, service = api
    for index in range(3):
        _work_id, units = import_from(client, still_file, title=f"独立作品 {index}")
        extract_terms(service.db, units[0]["id"], ["新术语", "硬切"])
    candidates = client.get("/api/ontology", params={"status": "candidate"}).json()
    assert candidates[0]["canonical"] == "新术语" and candidates[0]["seen_count"] == 3
    assert client.post("/api/patterns/cluster", json={"use_llm": False}).json()
    assert client.get("/api/patterns").json()
    pending = client.get("/api/proposals", params={"status": "pending_review"}).json()
    result = client.post("/api/proposals/export", json={"proposal_ids": [pending[0]["id"]]}).json()
    assert client.get(result["json_url"]).json()["requires_human_approval"]
    assert "人工审批" in client.get(result["markdown_url"]).text
    term_id = candidates[0]["id"]
    assert client.post(f"/api/ontology/{term_id}/promote").json()["status"] == "canonical"
    assert client.post(f"/api/ontology/{term_id}/archive").json()["status"] == "archived"
    assert client.get("/api/exports/..%5Cmz.db").status_code == 404


def test_active_work_job_prevents_competing_reanalysis_and_delete(api, still_file):
    client, service = api
    work_id, job_id, sources = service.queue_paths([still_file])
    assert client.post(f"/api/works/{work_id}/reanalyze").status_code == 409
    assert client.delete(f"/api/works/{work_id}").status_code == 409
    service.run_job(work_id, job_id, sources, analyze=False)
    assert client.delete(f"/api/works/{work_id}").status_code == 204


def test_track_two_html_export_is_structured_styled_and_escaped(api, still_file):
    client, _ = api
    work_id, _units = import_from(client, still_file, title="商业拉片样品", track=2)
    patch = client.patch(f"/api/works/{work_id}", json={
        "commercial_blueprint_json": {
            "track_role": "ToB 品牌宣言 <script>bad()</script>",
            "hook_3s": "前三秒建立实物锚点",
            "structure_axis": [{"phase": "I · 开场", "time_range": "0-5s", "shots": "#1",
                                "purpose_plain_zh": "建立信任", "edit_logic_zh": "动作切"}],
        },
        "packaging_notes_json": {
            "platform_metrics": {"digg": 36274, "comment": 4542},
            "viral_driver_zh": "虚实结合",
        },
    })
    assert patch.status_code == 200
    response = client.get(f"/api/works/{work_id}/export")
    assert response.status_code == 200
    assert 'data-theme="rhodes"' in response.text
    assert 'class="topbar"' in response.text and 'class="blocks-grid"' in response.text
    assert "前三秒建立实物锚点" in response.text and "36274" in response.text
    assert "<script>bad()</script>" not in response.text
    assert "&lt;script&gt;bad()&lt;/script&gt;" in response.text
    assert "/api/" not in response.text


def test_unit_overview_and_per_card_quiz_persistence_and_search(api, still_file):
    client, _ = api
    work_id, units = import_from(client, still_file, title="概况与翻牌测试")
    unit_id = units[0]["id"]
    route = f"/api/units/{unit_id}"
    patched = client.patch(route, json={
        "overview_json": {
            "mode": "live_action",
            "summary_zh": "参数：中近景 50mm｜拍法：侧窗柔光跟拍｜剪法：落脚点硬切",
            "full_prompt_zh": "中近景实拍，侧窗柔光，靛色粗麻外套。",
            "full_prompt_en": "Medium close-up live action, soft side window light, indigo linen jacket.",
        },
        "quiz_progress_json": {
            "cards": {
                "B01_medium_style": {"masked": False, "flipped": True, "note": "我写的媒介判断"},
                "B02_subject_identity": {"masked": True, "flipped": False, "note": "短发旅人骨相"},
            }
        },
    })
    assert patched.status_code == 200, patched.text
    data = patched.json()
    assert data["overview_json"]["mode"] == "live_action"
    assert "落脚点硬切" in data["overview_json"]["summary_zh"]
    assert data["quiz_progress_json"]["cards"]["B01_medium_style"]["note"] == "我写的媒介判断"
    assert [item["id"] for item in client.get("/api/search", params={"q": "落脚点硬切", "work_id": work_id}).json()] == [unit_id]
    assert [item["id"] for item in client.get("/api/search", params={"q": "Medium close-up", "work_id": work_id}).json()] == [unit_id]
    assert client.get("/api/search", params={"q": "live_action", "work_id": work_id}).json() == []

    quiz = data["quiz_progress_json"]
    practice = {"entries": {"shot_size": "中近景", "subject_action": "旅人回头"}, "status": "review"}
    saved_quiz = client.patch(route, json={"quiz_progress_json": {**quiz, "practice": practice}})
    assert saved_quiz.status_code == 200, saved_quiz.text

    reanalyze = client.post(f"/api/works/{work_id}/reanalyze", json={"analyze": False})
    assert reanalyze.status_code == 202
    refreshed = client.get(route).json()
    assert refreshed["overview_json"]["summary_zh"].startswith("参数：中近景")
    assert refreshed["quiz_progress_json"]["cards"]["B02_subject_identity"]["note"] == "短发旅人骨相"
    assert refreshed["quiz_progress_json"]["practice"] == practice


def test_legacy_database_migrates_overview_json_column(tmp_path):
    import sqlite3
    from mz.db import Database

    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.executescript("""
        CREATE TABLE works (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, track INTEGER NOT NULL DEFAULT 1,
            kind TEXT NOT NULL DEFAULT 'pending', commercial_blueprint_json TEXT NOT NULL DEFAULT '{}',
            packaging_notes_json TEXT NOT NULL DEFAULT '{}', style_bible_json TEXT NOT NULL DEFAULT '{}',
            metadata_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE work_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT, work_id INTEGER NOT NULL REFERENCES works ON DELETE CASCADE,
            path TEXT NOT NULL, original_name TEXT NOT NULL, metadata_json TEXT NOT NULL DEFAULT '{}'
        );
        CREATE TABLE visual_units (
            id INTEGER PRIMARY KEY AUTOINCREMENT, work_id INTEGER NOT NULL REFERENCES works ON DELETE CASCADE,
            source_id INTEGER NOT NULL REFERENCES work_sources ON DELETE CASCADE,
            ordinal INTEGER NOT NULL, unit_type TEXT NOT NULL CHECK(unit_type IN ('still','shot')),
            start_sec REAL NOT NULL, end_sec REAL NOT NULL, thumbnail_path TEXT,
            keyframes_json TEXT NOT NULL DEFAULT '[]', contact_sheet_path TEXT,
            physics_json TEXT NOT NULL DEFAULT '{}', transcript_json TEXT NOT NULL DEFAULT '{}',
            lego_blocks_json TEXT NOT NULL DEFAULT '{}', compiled_prompts_json TEXT NOT NULL DEFAULT '{}',
            terms_json TEXT NOT NULL DEFAULT '[]', starred INTEGER NOT NULL DEFAULT 0,
            user_notes TEXT NOT NULL DEFAULT '', repro_score REAL, repro_note TEXT NOT NULL DEFAULT '',
            quiz_progress_json TEXT NOT NULL DEFAULT '{}'
        );
        CREATE VIRTUAL TABLE visual_units_fts USING fts5(title, notes, analysis, terms, transcript, tokenize='trigram');
        CREATE VIEW unit_search_content AS
            SELECT u.id, w.title, u.user_notes AS notes, '' AS analysis, '' AS terms, '' AS transcript
            FROM visual_units u JOIN works w ON w.id = u.work_id;
        CREATE TRIGGER unit_fts_update AFTER UPDATE OF user_notes ON visual_units BEGIN
            DELETE FROM visual_units_fts WHERE rowid = OLD.id;
            INSERT INTO visual_units_fts(rowid,title,notes,analysis,terms,transcript)
                SELECT id,title,notes,analysis,terms,transcript FROM unit_search_content WHERE id = NEW.id;
        END;
        CREATE TABLE jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, work_id INTEGER NOT NULL REFERENCES works ON DELETE CASCADE,
            kind TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued', progress REAL NOT NULL DEFAULT 0,
            stage TEXT NOT NULL DEFAULT '排队中', error TEXT, warnings_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        INSERT INTO works(id, title, track) VALUES (1, '旧版作品', 2);
        INSERT INTO work_sources(id, work_id, path, original_name) VALUES (1, 1, 'a.mp4', 'a.mp4');
        INSERT INTO visual_units(id, work_id, source_id, ordinal, unit_type, start_sec, end_sec, user_notes)
            VALUES (1, 1, 1, 1, 'shot', 0, 2, '原有旧手记保留');
        INSERT INTO jobs(id, work_id, kind, status, stage) VALUES (1, 1, 'ingest', 'completed', '完成');
        INSERT INTO visual_units_fts(rowid,title,notes,analysis,terms,transcript)
            SELECT id,title,notes,analysis,terms,transcript FROM unit_search_content WHERE id = 1;
    """)
    conn.close()

    db = Database(db_path)
    db.initialize()
    unit = db.get("visual_units", 1)
    assert unit["overview_json"] == {}
    assert unit["lego_model_used"] == ""
    assert db.get("jobs", 1)["models_used_json"] == []
    assert [row["id"] for row in db.search("原有旧手记")] == [1]

    with db.connect(write=True) as wconn:
        wconn.execute(
            "UPDATE visual_units SET overview_json = ? WHERE id = 1",
            ('{"mode":"aigc","summary_zh":"迁移后新概况检索"}',),
        )
    assert [row["id"] for row in db.search("迁移后新概况")] == [1]
    assert unit["analysis_cards_json"] == {}
    with db.connect(write=True) as wconn:
        wconn.execute("UPDATE visual_units SET analysis_cards_json=?", (
            '{"cards":[{"observation_zh":"升版前的定位卡"}]}',))
        wconn.execute("DROP TRIGGER unit_fts_update")
        wconn.execute("UPDATE visual_units SET analysis_cards_json=?", (
            '{"cards":[{"observation_zh":"重建索引后的定位卡"}]}',))
    db.initialize()
    db.initialize()
    assert db.search("升版前的定位卡") == []
    assert [row["id"] for row in db.search("重建索引后的定位卡")] == [1]


@pytest.mark.parametrize(("description", "subtitle_policy", "start", "transcript", "expected"), [
    ("实景展台印有黄色大字", "", 0, "", "none"),
    ("墙面上的屏幕播放全息UI", "", 0, "", "none"),
    ("实景讲台有品牌标志。画面中央后期叠加黄色大字", "", 0, "", "active"),
    ("未见任何发光HUD，无复杂包装", "", 0, "", "none"),
    ("实景球衣绣有 Logo", "28.9–31.1s 两段字幕", 27.9, "", "none"),
    ("实景球衣绣有 Logo", "28.9–31.1s 两段字幕", 29, "", "subtitle_only"),
    ("实拍采访", "全程统一底部对白字幕", 12, "访谈转写", "subtitle_only"),
    ("实拍采访", "全程统一底部对白字幕", 12, "", "none"),
])
def test_packaging_projection_requires_local_evidence(description, subtitle_policy, start, transcript, expected):
    from mz.cards import project_unit_four_lens

    work = {"packaging_notes_json": {"subtitle_packaging": subtitle_policy}}
    unit = {
        "unit_type": "shot", "ordinal": 2, "start_sec": start, "end_sec": start + 1,
        "physics_json": {"fps": 30}, "transcript_json": {"text": transcript},
        "lego_blocks_json": {"B07_space_props": {"summary_zh": description}},
    }
    view = project_unit_four_lens(work, unit)
    assert view["e04_status"] == expected
    cards = {card["type_id"]: card for card in view["cards"]}
    assert ("E04" in cards) == (expected == "active")
    if expected == "active":
        assert "power3.out" in cards["E04"]["payload"]["hyperframes_prompt"]
        assert "useCurrentFrame" in cards["E04"]["payload"]["remotion_prompt"]
    if expected == "none":
        assert view["e04_note"] == "无复杂包装"


def test_projected_lenses_use_chapter_rhythm_optics_and_adjacent_color():
    from mz.cards import project_unit_four_lens

    work = {"commercial_blueprint_json": {
        "structure_axis": [
            {"phase": "按时间兜底的幕", "time_range": "4–8s"},
            {"phase": "序号优先的幕", "shots": "#2–#4", "purpose_plain_zh": "揭示主角目标",
             "edit_logic_zh": "过渡空镜；脚点衔接（#3）；远景（#4）"},
        ],
        "hook_3s": "第 #30 镜是回收，第 #3 镜是开场钩子",
        "rhythm_profile": {"mean_shot_sec": 4, "longest_shot": {"ordinal": 3, "note": "找到启动按钮"}},
        "audio_edit_manual_zh": "全片按动作顶点落刀",
    }}
    unit = {"unit_type": "shot", "source_id": 1, "ordinal": 3, "start_sec": 4, "end_sec": 6,
            "physics_json": {"temperature": "cool", "contrast": .6, "start_sharpness": 12.5, "end_sharpness": 31.5},
            "lego_blocks_json": {
                "B05_composition_optics": {"camera_distance": "贴近主体", "composition": "门框遮挡"},
                "B07_space_props": {"plain_why_zh": "藏住出场角色"},
                "B09_camera_motion": {"summary_zh": "摄影机横移"},
            }}
    prev = {**unit, "ordinal": 2, "start_sec": 3, "end_sec": 4, "physics_json": {"temperature": "warm", "contrast": .2}}
    cards = {card["type_id"]: card for card in project_unit_four_lens(work, unit, [prev, unit])["cards"]}
    assert "序号优先的幕" in cards["D01"]["observation_zh"]
    assert "幕内第 2/3 镜" in cards["D01"]["observation_zh"]
    assert "开场钩子" in cards["D01"]["inference_zh"]
    assert "找到启动按钮" in cards["D02"]["observation_zh"]
    assert "藏住" in cards["D03"]["inference_zh"]
    assert "贴近主体" in cards["S01"]["observation_zh"]
    assert "落幅锐度 31.50" in cards["S04"]["observation_zh"]
    assert "0.50×" in cards["E02"]["observation_zh"]
    assert cards["E02"]["inference_zh"] == "脚点衔接（#3）"
    assert "全片节奏总则" in cards["E02"]["takeaway_zh"]
    assert "暖→冷" in cards["E03"]["observation_zh"]
    assert "+0.40" in cards["E03"]["observation_zh"]
    work["commercial_blueprint_json"]["structure_axis"].pop()
    assert "按时间兜底的幕" in project_unit_four_lens(work, unit)["overviews"]["idea"]


def test_deep_lenses_ingest_refresh_search_and_busy_job(api, video_samples, monkeypatch):
    from mz.llm_router import RouterError

    client, service = api
    calls = []
    fail_last = True

    def blueprint(units, **options):
        calls.append(("blueprint", [unit["ordinal"] for unit in units], options["track"]))
        assert all(unit["lego_blocks_json"] for unit in units)
        return {"structure_axis": [{"phase": "并置段", "shots": "#1–#2"}], "hook_3s": "构图反复"}

    def report(unit, source, *, work_blueprint, prev_digest, next_digest, skill_digests, tier):
        calls.append((unit["ordinal"], (prev_digest or {}).get("ordinal"), (next_digest or {}).get("ordinal")))
        assert work_blueprint["hook_3s"] == "构图反复"
        assert len(skill_digests) == 5
        if unit["ordinal"] == 2 and fail_last:
            raise RouterError("模型样本故障")
        return {"overviews": {"idea": "结构重析摘要"}, "cards": [
            {"type_id": "D01", "kind": "standard", "perspective": "idea",
             "observation_zh": "留白承接锚点", "terms": ["切点研究自定义词"], "evidence_refs": ["physics"]},
        ]}

    monkeypatch.setattr(service.router, "analyze_work_blueprint", blueprint, raising=False)
    monkeypatch.setattr(service.router, "analyze_four_lens", report, raising=False)
    work_id, units = import_from(client, video_samples["cut"], track=2, asr_engine="none")
    first, last = units
    assert calls == [("blueprint", [1, 2], 2), (1, None, 2), (2, 1, None)]
    assert first["analysis_cards_json"]["source"] == "deep_v1"
    assert first["four_lens_view"]["source"] == "deep_v1"
    assert last["lego_blocks_json"] and last["analysis_cards_json"] == {}
    assert last["four_lens_view"]["source"] == "projected"
    jobs = client.get("/api/jobs", params={"work_id": work_id}).json()
    assert any("模型样本故障" in warning for warning in jobs[0]["warnings_json"])

    route = f"/api/units/{first['id']}"
    updated = client.patch(route, json={"overview_json": {
        "mode": "idea", "overviews": {"idea": "用户调度分析", "shoot": "用户镜头设计"},
        "bundle_zh": "用户汇总总提示词",
    }})
    assert updated.status_code == 200
    assert updated.json()["four_lens_view"]["bundle_zh"] == "用户汇总总提示词"
    assert updated.json()["four_lens_view"]["overviews"]["idea"] == "用户调度分析"
    for query in ("留白承接", "用户调度", "用户汇总"):
        assert [row["id"] for row in client.get("/api/search", params={"q": query}).json()] == [first["id"]]
    cleared = client.patch(route, json={"overview_json": {"overviews": {"idea": ""}}})
    assert cleared.status_code == 200
    assert cleared.json()["four_lens_view"]["overviews"]["idea"] == "结构重析摘要"
    terms = client.get("/api/ontology", params={"perspective": "idea", "status": "candidate"}).json()
    assert [(term["canonical"], term["card_code"]) for term in terms] == [("切点研究自定义词", "D01")]

    last_route = f"/api/units/{last['id']}"
    job_id, source_ids = service.queue_reanalysis(work_id)
    assert client.post(last_route + "/analyze-lenses").status_code == 409
    service.run_job(work_id, job_id, source_ids, analyze=False)
    fail_last = False
    response = client.post(last_route + "/analyze-lenses")
    assert response.status_code == 200, response.text
    assert response.json()["four_lens_view"]["source"] == "deep_v1"
    assert calls.count(("blueprint", [1, 2], 2)) == 1


def test_compile_packaging_route_uses_explicit_payload_or_projected_spec(api, video_samples, blocks):
    client, _ = api
    _, units = import_from(client, video_samples["cut"], analyze=False, asr_engine="none")
    route = f"/api/units/{units[0]['id']}"
    assert client.post(route + "/compile-packaging", json={"engine": "remotion"}).status_code == 422
    blocks["B07_space_props"]["summary_zh"] = "图文卡在画面中央浮现"
    assert client.patch(route, json={"lego_blocks_json": blocks}).status_code == 200
    response = client.post(route + "/compile-packaging", json={"engine": "remotion"})
    assert response.status_code == 200
    assert "图文卡" in response.json()["prompt_zh"]
    payload = {"layers": [{"id": "headline", "role": "text", "z_index": 10, "copy": "自主文案"}]}
    response = client.post(route + "/compile-packaging", json={"engine": "hyperframes", "payload": payload})
    assert response.status_code == 200
    assert "自主文案" in response.json()["prompt_zh"]
    assert client.patch(route, json={"analysis_cards_json": {"cards": [], "extra": []}}).status_code == 422


def test_model_provenance_end_to_end_ingest_analyze_patch_and_exports(tmp_path, still_file, blocks):
    import httpx
    from mz.config import MODEL_TIERS
    from mz.llm_router import MagpieRouter

    lenses_calls = 0

    def respond(request):
        nonlocal lenses_calls
        payload = json.loads(request.content)
        content = payload["messages"][1]["content"]
        text = content[0]["text"] if isinstance(content, list) else content
        if "待修复响应" in text:
            return httpx.Response(200, json={
                "model": "deepseek-v4.1",
                "choices": [{"message": {"content": json.dumps({
                    "cards": [{"type_id": "D01", "perspective": "idea", "kind": "standard",
                               "observation_zh": "重析定场锚点", "evidence_refs": ["frame:1"]}],
                    "overviews": {"idea": "重析概况"},
                }, ensure_ascii=False)}}],
            })
        if "按以下十块拆解画面" in text:
            return httpx.Response(200, json={
                "model": "gpt-6.2-sol",
                "choices": [{"message": {"content": json.dumps(blocks, ensure_ascii=False)}}],
            })
        if "阶段一：依据全片镜头索引" in text:
            return httpx.Response(200, json={
                "model": "dsv4.1flash",
                "choices": [{"message": {"content": json.dumps({
                    "track_role": "品牌定场", "hook_3s": "前三秒定调",
                    "structure_axis": [{"phase": "开场", "shots": "#1"}],
                }, ensure_ascii=False)}}],
            })
        if "阶段二：按证据拆解本镜" in text:
            lenses_calls += 1
            if lenses_calls == 1:
                return httpx.Response(200, json={
                    "model": "gpt-6.2-sol",
                    "choices": [{"message": {"content": json.dumps({
                        "cards": [{"type_id": "D01", "perspective": "idea", "kind": "standard",
                                   "observation_zh": "建立定场锚点", "evidence_refs": ["frame:1"]}],
                        "overviews": {"idea": "定场概况"},
                    }, ensure_ascii=False)}}],
                })
            return httpx.Response(200, json={
                "model": "gpt-6.2-sol",
                "choices": [{"message": {"content": '{"cards": [{"type_id": "D01", "unexpected": 1}]}'}}],
            })
        raise AssertionError(f"Unexpected prompt: {text[:120]}")

    router = MagpieRouter(transport=httpx.MockTransport(respond))
    with TestClient(create_app(Settings(tmp_path / "library"), router=router)) as client:
        work_id, units = import_from(client, still_file, title="溯源测试", track=2)
        unit = units[0]
        unit_id = unit["id"]
        assert unit["lego_model_used"] == MODEL_TIERS["batch_vision"]
        assert unit["analysis_cards_json"]["model_used"] == MODEL_TIERS["batch_vision"]
        assert unit["four_lens_view"]["model_used"] == MODEL_TIERS["batch_vision"]
        assert unit["four_lens_view"]["analyzed_at"].endswith("Z")
        assert "repaired_by" not in unit["analysis_cards_json"]

        work = client.get(f"/api/works/{work_id}").json()
        assert work["commercial_blueprint_json"]["model_used"] == MODEL_TIERS["text"]
        assert work["commercial_blueprint_json"]["analyzed_at"].endswith("Z")

        ingest_job = client.get("/api/jobs", params={"work_id": work_id}).json()[0]
        assert set(ingest_job["models_used_json"]) == {MODEL_TIERS["batch_vision"], MODEL_TIERS["text"]}

        html_export = client.get(f"/api/works/{work_id}/export")
        assert html_export.status_code == 200
        assert "四视角精拆" in html_export.text
        assert MODEL_TIERS["batch_vision"] in html_export.text

        pack = client.get(f"/api/units/{unit_id}/export-aigc-pack")
        assert pack.status_code == 200
        with ZipFile(io.BytesIO(pack.content)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            assert manifest["lego_model_used"] == MODEL_TIERS["batch_vision"]
            assert manifest["analysis_cards"]["model_used"] == MODEL_TIERS["batch_vision"]

        reanalyzed = client.post(f"/api/units/{unit_id}/analyze-lenses")
        assert reanalyzed.status_code == 200, reanalyzed.text
        updated = reanalyzed.json()
        expected_repair = f"{MODEL_TIERS['text']} -> deepseek-v4.1"
        assert updated["analysis_cards_json"]["model_used"] == MODEL_TIERS["batch_vision"]
        assert updated["analysis_cards_json"]["repaired_by"] == expected_repair
        assert updated["four_lens_view"]["model_used"] == MODEL_TIERS["batch_vision"]
        assert updated["four_lens_view"]["repaired_by"] == expected_repair
        assert updated["four_lens_view"]["analyzed_at"].endswith("Z")

        lens_job = client.get("/api/jobs", params={"work_id": work_id}).json()[0]
        assert lens_job["kind"] == "analyze_lenses"
        assert set(lens_job["models_used_json"]) == {MODEL_TIERS["batch_vision"], expected_repair}

        base_report = {
            "source": "deep_v1",
            "cards": [{"type_id": "D01", "perspective": "idea", "kind": "standard", "observation_zh": "手工修订"}],
            "overviews": {"idea": "手工概况"},
        }
        cleared = client.patch(f"/api/units/{unit_id}", json={
            "analysis_cards_json": {**base_report, "model_used": "   ", "repaired_by": ""},
        })
        assert cleared.status_code == 200, cleared.text
        assert "model_used" not in cleared.json()["analysis_cards_json"]
        assert "model_used" not in cleared.json()["four_lens_view"]
        assert "repaired_by" not in cleared.json()["analysis_cards_json"]

        preserved = client.patch(f"/api/units/{unit_id}", json={
            "analysis_cards_json": {**base_report, "model_used": "manual/override"},
        })
        assert preserved.status_code == 200, preserved.text
        assert preserved.json()["analysis_cards_json"]["model_used"] == "manual/override"
        assert preserved.json()["four_lens_view"]["model_used"] == "manual/override"

        assert client.patch(f"/api/units/{unit_id}", json={
            "analysis_cards_json": {**base_report, "unknown_extra": 1},
        }).status_code == 422

        assert client.get("/api/search", params={"q": "gpt-6.2-sol", "work_id": work_id}).json() == []
        assert client.get("/api/search", params={"q": "deepseek-v4.1", "work_id": work_id}).json() == []

