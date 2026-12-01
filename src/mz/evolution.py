import json
import re
from collections import defaultdict
from itertools import combinations
from pathlib import Path

from .db import encode, unpack, update
from .llm_router import RouterError

PROMOTION_THRESHOLD = 3
WIN_SCORE = 4
MIN_TRIALS = 3
HIGH_WIN_RATE = .8


def _normalized(name):
    return " ".join(name.split()).casefold()


def _proposal(conn, kind, subject_id, title, payload):
    conn.execute(
        """INSERT INTO evolution_proposals(proposal_type,subject_id,title,payload_json)
           VALUES(?,?,?,?) ON CONFLICT(proposal_type,subject_id) DO UPDATE SET
           title=excluded.title, payload_json=excluded.payload_json,
           status=CASE WHEN status='withdrawn' THEN 'pending_review' ELSE status END""",
        (kind, subject_id, title, encode(payload)),
    )


def _withdraw(conn, kind, subject_id):
    conn.execute(
        """UPDATE evolution_proposals SET status='withdrawn'
           WHERE proposal_type=? AND subject_id=? AND status='pending_review'""",
        (kind, subject_id),
    )


def sync_term_statistics(conn, term_ids):
    for term_id in sorted(set(term_ids)):
        term = unpack(conn.execute("SELECT * FROM ontology_terms WHERE id=?", (term_id,)).fetchone())
        if term is None:
            continue
        evidence = [row[0] for row in conn.execute(
            "SELECT unit_id FROM term_evidence WHERE term_id=? ORDER BY unit_id", (term_id,)
        )]
        update(conn, "ontology_terms", term_id, {"seen_count": len(evidence), "evidence_unit_ids_json": evidence})
        if term["status"] == "candidate" and len(evidence) >= PROMOTION_THRESHOLD:
            _proposal(conn, "term_promotion", term_id, f"术语晋升｜{term['canonical']}", {
                "canonical": term["canonical"], "seen_count": len(evidence),
                "evidence_unit_ids": evidence, "requires_human_approval": True,
            })
        else:
            _withdraw(conn, "term_promotion", term_id)


def index_unit_terms(conn, unit_id, names, *, block_by_term=None, deferred_term_ids=None):
    if conn.execute("SELECT 1 FROM visual_units WHERE id=?", (unit_id,)).fetchone() is None:
        raise KeyError(unit_id)
    known = {}
    for row in conn.execute("SELECT * FROM ontology_terms ORDER BY status='archived' DESC, status='canonical', id"):
        term = unpack(row)
        for name in [term["canonical"], *term["aliases_json"]]:
            known[_normalized(name)] = term
    previous = [row[0] for row in conn.execute("SELECT term_id FROM term_evidence WHERE unit_id=?", (unit_id,))]
    conn.execute("DELETE FROM term_evidence WHERE unit_id=?", (unit_id,))
    seen, canonical_names = set(), []
    for value in names:
        if not isinstance(value, str) or not value.strip():
            continue
        name = " ".join(value.split())
        key = _normalized(name)
        term = known.get(key)
        if term is None:
            term_id = conn.execute(
                "INSERT INTO ontology_terms(canonical,block) VALUES (?,?)",
                (name, (block_by_term or {}).get(value)),
            ).lastrowid
            term = known[key] = {"id": term_id, "canonical": name, "status": "candidate"}
        if term["id"] in seen:
            continue
        seen.add(term["id"])
        canonical_names.append(term["canonical"])
        conn.execute("INSERT INTO term_evidence(term_id,unit_id) VALUES (?,?)", (term["id"], unit_id))
    update(conn, "visual_units", unit_id, {"terms_json": canonical_names})
    if deferred_term_ids is None:
        sync_term_statistics(conn, [*previous, *seen])
    else:
        deferred_term_ids.update(previous, seen)
    return canonical_names


def extract_terms(db, unit_id, names):
    with db.connect(write=True) as conn:
        return index_unit_terms(conn, unit_id, names)


def transition_term(db, term_id, action, *, target_id=None):
    with db.connect(write=True) as conn:
        row = conn.execute("SELECT * FROM ontology_terms WHERE id=?", (term_id,)).fetchone()
        term = unpack(row)
        if term is None:
            raise KeyError(term_id)
        if action == "merge":
            target = unpack(conn.execute("SELECT * FROM ontology_terms WHERE id=?", (target_id,)).fetchone())
            if target is None or target_id == term_id or target["status"] == "archived":
                raise ValueError("合并目标须为另一个有效术语")
            aliases = list(dict.fromkeys([*target["aliases_json"], term["canonical"], *term["aliases_json"]]))
            aliases = [alias for alias in aliases if _normalized(alias) != _normalized(target["canonical"])]
            unit_ids = [row[0] for row in conn.execute("SELECT unit_id FROM term_evidence WHERE term_id=?", (term_id,))]
            update(conn, "ontology_terms", target_id, {"aliases_json": aliases})
            conn.execute(
                """INSERT OR IGNORE INTO term_evidence(term_id,unit_id)
                   SELECT ?,unit_id FROM term_evidence WHERE term_id=?""",
                (target_id, term_id),
            )
            conn.execute("DELETE FROM term_evidence WHERE term_id=?", (term_id,))
            for unit_id in unit_ids:
                values = json.loads(conn.execute("SELECT terms_json FROM visual_units WHERE id=?", (unit_id,)).fetchone()[0])
                values = [target["canonical"] if _normalized(value) == _normalized(term["canonical"]) else value
                          for value in values]
                update(conn, "visual_units", unit_id, {"terms_json": list(dict.fromkeys(values))})
        elif action not in {"promote", "archive"}:
            raise ValueError("未知术语操作")
        update(conn, "ontology_terms", term_id, {"status": "canonical" if action == "promote" else "archived"})
        conn.execute(
            """UPDATE evolution_proposals SET status=? WHERE proposal_type='term_promotion'
               AND subject_id=? AND status IN ('pending_review','withdrawn')""",
            ({"promote": "approved", "archive": "archived", "merge": "merged"}[action], term_id),
        )
        sync_term_statistics(conn, [term_id, *([target_id] if action == "merge" else [])])
        return unpack(conn.execute("SELECT * FROM ontology_terms WHERE id=?", (term_id,)).fetchone())


def _pattern_material(conn):
    rows = conn.execute("""
        SELECT u.id,u.work_id,u.lego_blocks_json,
               COALESCE((SELECT json_group_array(canonical) FROM
                 (SELECT t.canonical FROM term_evidence e JOIN ontology_terms t ON t.id=e.term_id
                  WHERE e.unit_id=u.id AND t.status <> 'archived' ORDER BY t.canonical)), '[]') AS terms_json
        FROM visual_units u ORDER BY u.id
    """)
    return [{
        "id": unit["id"], "work_id": unit["work_id"], "terms": unit["terms_json"],
        "observations": {
            key[:3]: block.get("summary_zh", "") for key, block in unit["lego_blocks_json"].items()
            if block.get("summary_zh")
        },
    } for row in rows if (unit := unpack(row))["terms_json"] or unit["lego_blocks_json"]]


def _cross_work(ids, units):
    return len({units[unit_id]["work_id"] for unit_id in ids if unit_id in units}) >= 2


def _deterministic_clusters(units):
    groups = defaultdict(list)
    for unit_id, unit in units.items():
        names = tuple(sorted(set(unit["terms"])))
        for signature in [*((name,) for name in names), *combinations(names, 2)]:
            groups[signature].append(unit_id)
    ordered = sorted(groups.items(), key=lambda pair: (-len(pair[0]), -len(pair[1]), pair[0]))
    covered = set()
    for signature, ids in ordered:
        evidence = tuple(ids)
        if evidence in covered or not _cross_work(ids, units):
            continue
        covered.add(evidence)
        title = " ＋ ".join(signature)
        yield {"title": title, "summary": f"在不同作品反复出现的可复用组合：{title}。结合证据镜头确认适用时机。",
               "terms": list(signature), "unit_ids": ids, "fingerprint": "terms:" + encode(signature)}


def _llm_clusters(router, units):
    def validate(value):
        if not isinstance(value.get("patterns"), list):
            raise ValueError("patterns 应为数组")
        for row in value["patterns"]:
            if not isinstance(row, dict) or not all(isinstance(row.get(key), str) and row[key].strip()
                                                    for key in ("title", "summary")):
                raise ValueError("招式卡缺少标题或摘要")
            ids = row.get("unit_ids")
            if (not isinstance(ids, list) or any(type(item) is not int or item not in units for item in ids)
                    or not _cross_work(ids, units)):
                raise ValueError("招式卡需要实际跨片证据")
        return value

    result = router.complete_json(
        "把跨作品复用的视听套路聚为少量招式。仅使用证据中的 ID，每张卡必须来自至少两部作品。"
        "输出 {\"patterns\":[{\"title\":\"\",\"summary\":\"写清如何复刻和适用时机\",\"unit_ids\":[]}]}。"
        f"\n{encode(list(units.values()))}", validate=validate, fallbacks=False,
    )
    for card in result["patterns"]:
        ids = sorted(set(card["unit_ids"]))
        common = sorted(set.intersection(*(set(units[unit_id]["terms"]) for unit_id in ids)))
        fingerprint = "terms:" + encode(common) if common else "evidence:" + encode(ids)
        yield {**card, "terms": common, "unit_ids": ids, "fingerprint": fingerprint}


def refresh_patterns(conn, pattern_ids):
    for pattern_id in sorted(set(pattern_ids)):
        rows = conn.execute(
            """SELECT u.id,u.work_id,u.repro_score FROM pattern_units p
               JOIN visual_units u ON u.id=p.unit_id WHERE p.pattern_id=? ORDER BY u.id""",
            (pattern_id,),
        ).fetchall()
        if len({row["work_id"] for row in rows}) < 2:
            _withdraw(conn, "pattern_promotion", pattern_id)
            conn.execute("DELETE FROM pattern_cards WHERE id=?", (pattern_id,))
            continue
        trials = [row for row in rows if row["repro_score"] is not None]
        wins = sum(row["repro_score"] >= WIN_SCORE for row in trials)
        rate = wins / len(trials) if trials else 0
        update(conn, "pattern_cards", pattern_id, {"trial_count": len(trials), "win_count": wins, "win_rate": rate})
        if len(trials) >= MIN_TRIALS and rate >= HIGH_WIN_RATE:
            title = conn.execute("SELECT title FROM pattern_cards WHERE id=?", (pattern_id,)).fetchone()[0]
            _proposal(conn, "pattern_promotion", pattern_id, f"招式复用｜{title}", {
                "title": title, "trial_count": len(trials), "win_count": wins, "win_rate": rate,
                "evidence_unit_ids": [row["id"] for row in trials], "requires_human_approval": True,
            })
        else:
            _withdraw(conn, "pattern_promotion", pattern_id)


def cluster_patterns(db, router=None):
    with db.connect() as conn:
        snapshot = {row["id"]: row for row in _pattern_material(conn)}
    proposed = []
    if router and _cross_work(snapshot, snapshot):
        try:
            proposed = list(_llm_clusters(router, snapshot))
        except (RouterError, ValueError):
            pass
    with db.connect(write=True) as conn:
        units = {row["id"]: row for row in _pattern_material(conn)}
        cards = proposed if proposed and units == snapshot else list(_deterministic_clusters(units))
        previous = {row["fingerprint"]: row["id"] for row in conn.execute("SELECT id,fingerprint FROM pattern_cards")}
        saved = set()
        for card in cards:
            fingerprint = card["fingerprint"]
            if fingerprint in saved:
                continue
            saved.add(fingerprint)
            pattern_id = conn.execute(
                """INSERT INTO pattern_cards(fingerprint,title,summary,terms_json) VALUES(?,?,?,?)
                   ON CONFLICT(fingerprint) DO UPDATE SET title=excluded.title,summary=excluded.summary,
                   terms_json=excluded.terms_json RETURNING id""",
                (fingerprint, card["title"], card["summary"], encode(card["terms"])),
            ).fetchone()[0]
            conn.execute("DELETE FROM pattern_units WHERE pattern_id=?", (pattern_id,))
            conn.executemany("INSERT INTO pattern_units(pattern_id,unit_id) VALUES(?,?)",
                             [(pattern_id, unit_id) for unit_id in card["unit_ids"]])
            refresh_patterns(conn, [pattern_id])
        for fingerprint in previous.keys() - saved:
            pattern_id = previous[fingerprint]
            _withdraw(conn, "pattern_promotion", pattern_id)
            conn.execute("DELETE FROM pattern_cards WHERE id=?", (pattern_id,))
    return list_patterns(db)


def list_patterns(db):
    return db.query("""
        SELECT p.*, (SELECT json_group_array(unit_id) FROM
                       (SELECT unit_id FROM pattern_units WHERE pattern_id=p.id ORDER BY unit_id)) AS unit_ids_json
        FROM pattern_cards p ORDER BY trial_count DESC,p.id
    """)


def record_repro_feedback(db, unit_id, score, note=""):
    if score is not None and (isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 5):
        raise ValueError("复刻评分应在 0–5 之间")
    with db.connect(write=True) as conn:
        update(conn, "visual_units", unit_id, {"repro_score": score, "repro_note": note})
        row = conn.execute("SELECT * FROM visual_units WHERE id=?", (unit_id,)).fetchone()
        if row is None:
            raise KeyError(unit_id)
        ids = [item[0] for item in conn.execute("SELECT pattern_id FROM pattern_units WHERE unit_id=?", (unit_id,))]
        refresh_patterns(conn, ids)
        return unpack(row)


def export_proposal_bundle(db, export_dir: Path, proposal_ids=None):
    proposals = db.query("SELECT * FROM evolution_proposals ORDER BY id")
    if proposal_ids is not None:
        wanted = set(proposal_ids)
        proposals = [item for item in proposals if item["id"] in wanted]
        if {item["id"] for item in proposals} != wanted:
            raise KeyError("部分提案不存在")
    from uuid import uuid4

    export_dir.mkdir(parents=True, exist_ok=True)
    slug = "evolution-" + uuid4().hex
    document = {"requires_human_approval": True, "proposals": proposals}
    json_path, md_path = (export_dir / f"{slug}.{ext}" for ext in ("json", "md"))
    json_path.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    sections = ["# 自演进提案\n\n**红灯 · 人工审批**\n"]
    for item in proposals:
        title = re.sub(r"\s+", " ", item["title"])
        payload = json.dumps(item["payload_json"], indent=2, ensure_ascii=False).replace("`", "\\u0060")
        sections.append(f"## {item['id']} · {title}\n\n状态：{item['status']}\n\n```json\n{payload}\n```\n")
    md_path.write_text("\n".join(sections), encoding="utf-8")
    return {"markdown_path": str(md_path), "json_path": str(json_path), "count": len(proposals)}

