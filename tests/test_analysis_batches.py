import json
from copy import deepcopy
from threading import Barrier, Event

import pytest

from mz.cli import main
from mz.config import Settings
from mz.db import update
from mz.ingest import IngestService
from mz.llm_router import RouterError


def _shots(path, count):
    return [
        {"unit_type": "shot", "start_sec": index, "end_sec": index + 1,
         "physics_json": {"has_audio": False}, "transcript_json": {},
         "contact_sheet_path": str(path),
         "keyframes_json": [{"index": 1, "time_sec": index + .1}, {"index": 2, "time_sec": index + .5}]}
        for index in range(count)
    ]


def _report(*refs):
    return {"status": "ready", "overviews": {"idea": "借光建立场景"}, "cards": [
        {"type_id": "D01", "perspective": "idea", "kind": "standard", "observation_zh": "侧光塑形",
         "terms": ["lensbatchneedle"], "evidence_refs": list(refs)},
    ]}


def test_two_passes_commit_each_unit_before_later_failure(tmp_path, still_file, blocks, monkeypatch):
    barriers = {stage: Barrier(2, timeout=5) for stage in ("lego", "lenses")}
    written = {stage: Event() for stage in barriers}
    progress_values = []
    observations = []

    class Router:
        def _process(self, unit, stage, field, result):
            assert unit["id"] > 0
            barriers[stage].wait()
            if unit["ordinal"] == 1:
                return result
            assert written[stage].wait(5)
            first, second = service.db.query("SELECT * FROM visual_units ORDER BY ordinal")
            observations.append((stage, bool(first[field]), bool(second[field])))
            raise RouterError(f"{stage} 第 2 镜失败")

        def analyze_unit_with_meta(self, unit, source, *, tier=None):
            return self._process(unit, "lego", "lego_blocks_json", (blocks, {"model_used": "lego-worker"}))

        def analyze_four_lens(self, unit, source, **kwargs):
            return self._process(unit, "lenses", "analysis_cards_json",
                                 {**_report("physics"), "model_used": "lens-worker"})

    service = IngestService(Settings(data_dir=tmp_path / "store", llm_concurrency=2), Router())
    service.initialize()
    monkeypatch.setattr("mz.ingest.analyze_media", lambda path, *_: _shots(path, 2))
    progress = service._progress

    def observe_progress(job_id, stage, value):
        progress(job_id, stage, value)
        progress_values.append(service.db.get("jobs", job_id)["progress"])
        if stage.endswith("1/2"):
            written["lego" if stage.startswith("拆解积木") else "lenses"].set()

    monkeypatch.setattr(service, "_progress", observe_progress)
    work, job, sources = service.queue_paths([still_file])
    service.run_job(work, job, sources, asr_engine="none")

    assert observations == [("lego", True, False), ("lenses", True, False)]
    assert progress_values == sorted(progress_values)
    first, second = service.db.query("SELECT * FROM visual_units ORDER BY ordinal")
    assert first["lego_blocks_json"] == blocks
    assert first["analysis_cards_json"]["source"] == "deep_v1"
    assert second["lego_blocks_json"] == second["analysis_cards_json"] == {}
    outcome = service.db.get("jobs", job)
    assert outcome["status"] == "completed"
    assert len(outcome["warnings_json"]) == 2
    assert "lego 第 2 镜失败" in outcome["warnings_json"][0]
    assert "lenses 第 2 镜失败" in outcome["warnings_json"][1]
    assert outcome["models_used_json"] == ["lego-worker", "lens-worker"]
    assert service.db.query("SELECT seen_count FROM ontology_terms WHERE canonical='lensbatchneedle'") == [
        {"seen_count": 1},
    ]


def test_cli_shards_validate_atomically_and_update_search(tmp_path, still_file, blocks, monkeypatch, capsys):
    monkeypatch.setenv("MZ_DATA_DIR", str(tmp_path / "store"))
    service = IngestService(Settings.from_env())
    service.initialize()
    other = tmp_path / "第二个来源.png"
    other.write_bytes(still_file.read_bytes())
    monkeypatch.setattr("mz.ingest.analyze_media", lambda path, *_: _shots(path, 1))
    work, job, sources = service.queue_paths([still_file, other], title="分片夹具")
    service.run_job(work, job, sources, analyze=False)
    first, second = service.db.query("SELECT * FROM visual_units ORDER BY source_id,ordinal")
    unit_id, next_id = first["id"], second["id"]
    with service.db.connect(write=True) as conn:
        update(conn, "works", work, {"kind": "pending", "commercial_blueprint_json": {"hook_3s": "人工开场"}})
        update(conn, "visual_units", unit_id, {"compiled_prompts_json": {"static_asset": {"prompt_zh": "旧提示词"}}})
        pattern_id = conn.execute(
            "INSERT INTO pattern_cards(fingerprint,title,summary) VALUES('old','旧招式','旧描述')",
        ).lastrowid
        conn.execute("INSERT INTO pattern_units VALUES(?,?)", (pattern_id, unit_id))

    output = tmp_path / "导出.json"
    assert main(["export-work-units", str(work), "--out", str(output)]) == 0
    exported = json.loads(output.read_text(encoding="utf-8"))
    assert main(["export-work-units", str(work)]) == 0
    assert json.loads(capsys.readouterr().out) == exported
    assert exported["work"]["id"] == work and len(exported["sources"]) == 2
    unit, neighbor = exported["units"]
    assert unit["unit_id"] == unit_id and unit["next_digest"]["unit_id"] == next_id
    assert neighbor["prev_digest"]["unit_id"] == unit_id
    assert unit["visual_refs"] == {"frame:1": .1, "frame:2": .5}
    assert {"physics", "work_blueprint", "frame:1", "next"}.issubset(unit["evidence_ids"])
    assert {"skill_digests", "card_registry", "block_guide", "four_lens_schema_guide"}.issubset(exported)

    def write(name, value):
        path = tmp_path / (name + ".json")
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return str(path)

    blocks["B01_medium_style"]["terms"].append("legobatchneedle")
    blueprint = {"structure_axis": [{"phase": "开场"}], "hook_3s": "机器开场", "model_used": "伪造"}
    report = _report("work_blueprint", "B01_medium_style", "next")
    report["repaired_by"] = "伪造"
    lego_file = write("积木", [{"unit_id": unit_id, "blocks": blocks}])
    blueprint_file = write("蓝图", blueprint)
    lenses_file = write("四视角", {unit_id: {"report": report}})
    submit = ["apply-analysis", str(work), "--lego-file", lego_file, "--blueprint-file", blueprint_file,
              "--lenses-file", lenses_file, "--model-used", "external-worker"]
    before = service.db.get("visual_units", unit_id)
    assert main([*submit, "--dry-run"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "work_id": work, "dry_run": True, "lego_updated": 1, "blueprint_updated": True, "lenses_updated": 1,
    }
    assert service.db.get("visual_units", unit_id) == before
    assert service.db.get("works", work)["commercial_blueprint_json"] == {"hook_3s": "人工开场"}
    assert not service.db.search("legobatchneedle")

    bad_blocks = deepcopy(blocks)
    bad_blocks["B08_action_kinetics"]["timeline"] = [
        {"start_sec": 0, "end_sec": 2, "weight_shift": "", "exertion": "", "response": "", "follow_through": ""},
    ]
    bad_file = write("越界", {unit_id: blocks, next_id: bad_blocks, next_id + 1: blocks})
    assert main(["apply-analysis", str(work), "--lego-file", bad_file]) == 1
    error = capsys.readouterr().err
    assert "相对秒数" in error and "不属于该作品" in error
    assert service.db.get("visual_units", unit_id) == before

    unsupported_e04 = {"e04_status": "active", "cards": [{
        "type_id": "E04", "perspective": "edit", "kind": "on_demand", "evidence_refs": ["frame:1"],
        "payload": {"canvas": {"width": 150, "height": 100, "fps": 24, "duration_frames": 24},
                    "layers": [{"id": "label", "role": "graphic", "visible_range": {"start_frame": 3, "end_frame": 20}}]},
    }]}
    bad_lenses = write("包装证据不足", [{"unit_id": unit_id, "data": unsupported_e04}])
    bad_submit = [bad_lenses if arg == lenses_file else arg for arg in submit]
    assert main(bad_submit) == 1
    assert "互相对照" in capsys.readouterr().err
    assert service.db.get("visual_units", unit_id) == before

    assert main(submit) == 0
    assert json.loads(capsys.readouterr().out)["dry_run"] is False
    saved = service.db.get("visual_units", unit_id)
    assert saved["lego_model_used"] == "external-worker"
    assert saved["lego_blocks_json"]["B10_audio_edit_logic"]["sound_sources"] == []
    assert saved["compiled_prompts_json"] == {}
    assert not service.db.query("SELECT * FROM pattern_units WHERE unit_id=?", (unit_id,))
    saved_work = service.db.get("works", work)
    assert saved_work["kind"] == "video"
    stored_blueprint = saved_work["commercial_blueprint_json"]
    assert stored_blueprint["hook_3s"] == "人工开场"
    assert stored_blueprint["analysis_v1"]["hook_3s"] == "机器开场"
    assert stored_blueprint["model_used"] == "external-worker"
    deep = saved["analysis_cards_json"]
    assert (deep["source"], deep["status"], deep["model_used"]) == ("deep_v1", "ready", "external-worker")
    assert deep["analyzed_at"].endswith("Z") and "repaired_by" not in deep
    for term in ("legobatchneedle", "lensbatchneedle"):
        assert service.db.query("SELECT seen_count, evidence_unit_ids_json FROM ontology_terms WHERE canonical=?",
                                (term,)) == [{"seen_count": 1, "evidence_unit_ids_json": [unit_id]}]
        assert [row["id"] for row in service.db.search(term, work_id=work)] == [unit_id]


def test_concurrency_settings_and_cli_override(tmp_path, monkeypatch):
    monkeypatch.delenv("MZ_LLM_CONCURRENCY", raising=False)
    assert Settings.from_env().llm_concurrency == 8
    monkeypatch.setenv("MZ_LLM_CONCURRENCY", "0")
    with pytest.raises(ValueError, match="MZ_LLM_CONCURRENCY"):
        Settings.from_env()
    monkeypatch.setenv("MZ_LLM_CONCURRENCY", "3")
    monkeypatch.setenv("MZ_DATA_DIR", str(tmp_path / "store"))
    assert Settings.from_env().llm_concurrency == 3
    seen = []

    def queue(service, **kwargs):
        seen.append(service.settings.llm_concurrency)
        return []

    monkeypatch.setattr(IngestService, "queue_inbox", queue)
    assert main(["watch", "--concurrency", "2"]) == 0
    assert main(["watch", "--concurrency", "-1"]) == 1
    assert seen == [2]
