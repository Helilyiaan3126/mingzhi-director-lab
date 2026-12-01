from pathlib import Path

import pytest

from mz.config import Settings
from mz.evolution import cluster_patterns, export_proposal_bundle, extract_terms, record_repro_feedback, transition_term
from mz.ingest import IngestService
from mz.llm_router import RouterError
from mz.ontology_seed import normalize_term, seed_ontology


@pytest.fixture
def inventory(tmp_path, still_file, router):
    service = IngestService(Settings(tmp_path / "library"), router)
    service.initialize()
    unit_ids = []
    for name in ("旅途一", "旅途二", "旅途三"):
        work_id, job_id, sources = service.queue_paths([still_file], title=name)
        service.run_job(work_id, job_id, sources, analyze=False)
        unit_ids.append(service.db.query("SELECT id FROM visual_units WHERE work_id=?", (work_id,))[0]["id"])
    return service, unit_ids


def test_schema_wal_seed_is_idempotent_and_covers_ten_blocks(inventory):
    service, _ = inventory
    with service.db.connect() as conn:
        assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    seed = service.db.query("SELECT * FROM ontology_terms WHERE status='canonical'")
    assert 160 <= len(seed) <= 175
    assert {term["block"] for term in seed} == {f"B{i:02}" for i in range(1, 11)}
    assert all(term["definition_zh"] and term["aigc_tip"] for term in seed)
    assert {term["perspective"] for term in seed} == {"idea", "shoot", "edit", "aigc"}
    spellings = [normalize_term(name) for term in seed for name in (term["canonical"], *term["aliases_json"])]
    assert len(set(spellings)) == len(spellings)
    hook = next(term for term in seed if term["canonical"] == "黄金三秒钩子")
    assert "倒装黄金三秒钩子" in hook["aliases_json"]
    with service.db.connect(write=True) as conn:
        conn.execute("UPDATE ontology_terms SET perspective='aigc', card_code='' WHERE canonical='固定机位'")
    assert seed_ontology(service.db) == 0
    fixed = service.db.query("SELECT * FROM ontology_terms WHERE canonical='固定机位'")[0]
    assert (fixed["perspective"], fixed["card_code"], fixed["mutex_group"]) == ("shoot", "S04", "camera_motion_state")


def test_occurrences_are_unique_and_third_evidence_proposes_promotion(inventory):
    service, ids = inventory
    for unit in ids:
        assert extract_terms(service.db, unit, ["硬切", "Hard Cut", "晨窗跟拍"]) == ["硬切", "晨窗跟拍"]
    extract_terms(service.db, ids[0], ["硬切", "晨窗跟拍"])
    candidate = service.db.query("SELECT * FROM ontology_terms WHERE canonical='晨窗跟拍'")[0]
    hard_cut = service.db.query("SELECT * FROM ontology_terms WHERE canonical='硬切'")[0]
    assert hard_cut["seen_count"] == candidate["seen_count"] == 3
    assert candidate["evidence_unit_ids_json"] == ids
    proposal = service.db.query("SELECT * FROM evolution_proposals")[0]
    assert proposal["proposal_type"] == "term_promotion"
    assert proposal["payload_json"]["requires_human_approval"]
    transition_term(service.db, candidate["id"], "promote")
    assert service.db.get("ontology_terms", candidate["id"])["status"] == "canonical"
    assert service.db.get("evolution_proposals", proposal["id"])["status"] == "approved"


def test_merge_reassigns_evidence_reindexes_and_preserves_alias(inventory):
    service, ids = inventory
    extract_terms(service.db, ids[0], ["晨窗直切", "硬切"])
    old = service.db.query("SELECT * FROM ontology_terms WHERE canonical='晨窗直切'")[0]
    target = service.db.query("SELECT * FROM ontology_terms WHERE canonical='硬切'")[0]
    assert transition_term(service.db, old["id"], "merge", target_id=target["id"])["status"] == "archived"
    assert service.db.get("ontology_terms", old["id"])["seen_count"] == 0
    assert service.db.get("visual_units", ids[0])["terms_json"] == ["硬切"]
    assert service.db.search("晨窗直切") == []
    assert extract_terms(service.db, ids[1], ["晨窗直切"]) == ["硬切"]
    assert service.db.get("ontology_terms", target["id"])["seen_count"] == 2


def test_fallback_patterns_feedback_and_export_red_light(inventory):
    service, ids = inventory
    for unit_id in ids:
        extract_terms(service.db, unit_id, ["硬切", "横移"])

    class Unavailable:
        def complete_json(self, *_args, **_kwargs):
            raise RouterError("gateway offline")

    patterns = cluster_patterns(service.db, Unavailable())
    assert len(patterns) == 1
    pattern = patterns[0]
    assert pattern["unit_ids_json"] == ids
    assert pattern["trial_count"] == 0
    for unit_id in ids:
        record_repro_feedback(service.db, unit_id, 4.5, "衣摆余势保留")
    assert service.db.get("pattern_cards", pattern["id"])["win_rate"] == 1
    proposal = service.db.query("SELECT * FROM evolution_proposals WHERE proposal_type='pattern_promotion'")[0]
    assert proposal["status"] == "pending_review"
    export = export_proposal_bundle(service.db, service.settings.data_dir / "exports", [proposal["id"]])
    assert "红灯 · 人工审批" in Path(export["markdown_path"]).read_text(encoding="utf-8")
    assert Path(export["json_path"]).is_file()
    record_repro_feedback(service.db, ids[0], 1)
    assert service.db.get("pattern_cards", pattern["id"])["win_rate"] == pytest.approx(2 / 3)
    assert service.db.get("evolution_proposals", proposal["id"])["status"] == "withdrawn"


def test_cluster_uses_text_router_and_deleting_work_drops_evidence(inventory):
    service, ids = inventory
    for unit_id in ids:
        extract_terms(service.db, unit_id, ["横移", "侧窗桥接"])

    class ClusterRouter:
        def complete_json(self, prompt, *, validate, fallbacks):
            assert "跨作品" in prompt and not fallbacks
            return validate({"patterns": [{"title": "窗侧移动", "summary": "窗框经过前景时横移", "unit_ids": ids}]})

    pattern = cluster_patterns(service.db, ClusterRouter())[0]
    assert pattern["title"] == "窗侧移动"
    work_id = service.db.get("visual_units", ids[0])["work_id"]
    service.delete_work(work_id)
    candidate = service.db.query("SELECT * FROM ontology_terms WHERE canonical='侧窗桥接'")[0]
    assert candidate["evidence_unit_ids_json"] == ids[1:]
    assert service.db.query("SELECT status FROM evolution_proposals WHERE subject_id=?", (candidate["id"],))[0]["status"] == "withdrawn"
    assert cluster_patterns(service.db)[0]["unit_ids_json"] == ids[1:]

