import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .config import DATA_DIR

BASE_SCHEMA = """
CREATE TABLE IF NOT EXISTS works (
    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, track INTEGER NOT NULL DEFAULT 1,
    kind TEXT NOT NULL DEFAULT 'pending',
    commercial_blueprint_json TEXT NOT NULL DEFAULT '{}',
    packaging_notes_json TEXT NOT NULL DEFAULT '{}',
    style_bible_json TEXT NOT NULL DEFAULT '{}', metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS work_sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT, work_id INTEGER NOT NULL REFERENCES works ON DELETE CASCADE,
    path TEXT NOT NULL, original_name TEXT NOT NULL, metadata_json TEXT NOT NULL DEFAULT '{}',
    UNIQUE(work_id, path)
);
CREATE TABLE IF NOT EXISTS visual_units (
    id INTEGER PRIMARY KEY AUTOINCREMENT, work_id INTEGER NOT NULL REFERENCES works ON DELETE CASCADE,
    source_id INTEGER NOT NULL REFERENCES work_sources ON DELETE CASCADE,
    ordinal INTEGER NOT NULL, unit_type TEXT NOT NULL CHECK(unit_type IN ('still','shot')),
    start_sec REAL NOT NULL, end_sec REAL NOT NULL, thumbnail_path TEXT,
    keyframes_json TEXT NOT NULL DEFAULT '[]', contact_sheet_path TEXT,
    physics_json TEXT NOT NULL DEFAULT '{}', transcript_json TEXT NOT NULL DEFAULT '{}',
    lego_blocks_json TEXT NOT NULL DEFAULT '{}', compiled_prompts_json TEXT NOT NULL DEFAULT '{}',
    overview_json TEXT NOT NULL DEFAULT '{}',
    analysis_cards_json TEXT NOT NULL DEFAULT '{}',
    lego_model_used TEXT NOT NULL DEFAULT '',
    terms_json TEXT NOT NULL DEFAULT '[]', starred INTEGER NOT NULL DEFAULT 0,
    user_notes TEXT NOT NULL DEFAULT '', repro_score REAL, repro_note TEXT NOT NULL DEFAULT '',
    quiz_progress_json TEXT NOT NULL DEFAULT '{}',
    UNIQUE(source_id, ordinal)
);
CREATE INDEX IF NOT EXISTS visual_units_work ON visual_units(work_id, source_id, ordinal);
CREATE TABLE IF NOT EXISTS ontology_terms (
    id INTEGER PRIMARY KEY AUTOINCREMENT, canonical TEXT NOT NULL UNIQUE COLLATE NOCASE,
    block TEXT, definition_zh TEXT NOT NULL DEFAULT '', aigc_tip TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'candidate' CHECK(status IN ('canonical','candidate','archived')),
    aliases_json TEXT NOT NULL DEFAULT '[]', mutex_group TEXT, seen_count INTEGER NOT NULL DEFAULT 0,
    evidence_unit_ids_json TEXT NOT NULL DEFAULT '[]',
    perspective TEXT NOT NULL DEFAULT 'aigc', card_code TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS term_evidence (
    term_id INTEGER NOT NULL REFERENCES ontology_terms ON DELETE CASCADE,
    unit_id INTEGER NOT NULL REFERENCES visual_units ON DELETE CASCADE,
    PRIMARY KEY(term_id, unit_id)
);
CREATE TABLE IF NOT EXISTS pattern_cards (
    id INTEGER PRIMARY KEY AUTOINCREMENT, fingerprint TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
    summary TEXT NOT NULL, terms_json TEXT NOT NULL DEFAULT '[]',
    trial_count INTEGER NOT NULL DEFAULT 0, win_count INTEGER NOT NULL DEFAULT 0,
    win_rate REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pattern_units (
    pattern_id INTEGER NOT NULL REFERENCES pattern_cards ON DELETE CASCADE,
    unit_id INTEGER NOT NULL REFERENCES visual_units ON DELETE CASCADE,
    PRIMARY KEY(pattern_id, unit_id)
);
CREATE TABLE IF NOT EXISTS evolution_proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT, proposal_type TEXT NOT NULL, subject_id INTEGER NOT NULL,
    title TEXT NOT NULL, payload_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'pending_review',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(proposal_type, subject_id)
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, work_id INTEGER NOT NULL REFERENCES works ON DELETE CASCADE,
    kind TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued', progress REAL NOT NULL DEFAULT 0,
    stage TEXT NOT NULL DEFAULT '排队中', error TEXT, warnings_json TEXT NOT NULL DEFAULT '[]',
    models_used_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS jobs_one_active ON jobs(work_id)
    WHERE status IN ('queued','running');
CREATE VIRTUAL TABLE IF NOT EXISTS visual_units_fts USING fts5(
    title, notes, analysis, terms, transcript, tokenize='trigram'
);
"""

UNIT_SEARCH_VIEW_SQL = """
CREATE VIEW IF NOT EXISTS unit_search_content AS
    SELECT u.id, w.title, u.user_notes || ' ' || u.repro_note AS notes,
        COALESCE((SELECT group_concat(atom, ' ') FROM json_tree(u.lego_blocks_json)
                  WHERE type = 'text'), '') || ' ' ||
        COALESCE((SELECT group_concat(atom, ' ') FROM json_tree(u.compiled_prompts_json)
                  WHERE type = 'text' AND key IN ('prompt_zh','prompt_en')), '') || ' ' ||
        COALESCE(json_extract(u.overview_json, '$.summary_zh'), '') || ' ' ||
        COALESCE(json_extract(u.overview_json, '$.full_prompt_zh'), '') || ' ' ||
        COALESCE(json_extract(u.overview_json, '$.full_prompt_en'), '') || ' ' ||
        COALESCE((SELECT group_concat(atom, ' ') FROM json_each(u.overview_json, '$.overviews')
                  WHERE type = 'text'), '') || ' ' ||
        COALESCE(json_extract(u.overview_json, '$.bundle_zh'), '') || ' ' ||
        COALESCE((SELECT group_concat(atom, ' ') FROM json_tree(u.analysis_cards_json)
                  WHERE type = 'text' AND (key IN ('title_zh','observation_zh','inference_zh','takeaway_zh',
                      'e04_note','intent_zh','summary_zh','description_zh','description','copy','text',
                      'copy_structure','action','cue','layout_notes','safe_area','treatment','geometry')
                      OR path LIKE '%.terms' OR path = '$.overviews'
                      OR path LIKE '%.layout_notes' OR path LIKE '%.unknowns')), '') AS analysis,
        COALESCE((SELECT group_concat(value, ' ') FROM json_each(u.terms_json)), '') AS terms,
        COALESCE(json_extract(u.transcript_json, '$.text'), '') AS transcript
    FROM visual_units u JOIN works w ON w.id = u.work_id;
"""

UNIT_FTS_UPDATE_TRIGGER_SQL = """
CREATE TRIGGER IF NOT EXISTS unit_fts_update
    AFTER UPDATE OF user_notes,repro_note,terms_json,lego_blocks_json,compiled_prompts_json,overview_json,transcript_json,
                    analysis_cards_json
    ON visual_units
    WHEN NEW.user_notes <> OLD.user_notes OR NEW.repro_note <> OLD.repro_note OR
         NEW.terms_json <> OLD.terms_json OR NEW.lego_blocks_json <> OLD.lego_blocks_json OR
         NEW.compiled_prompts_json <> OLD.compiled_prompts_json OR NEW.overview_json <> OLD.overview_json OR
         NEW.transcript_json <> OLD.transcript_json OR NEW.analysis_cards_json <> OLD.analysis_cards_json
    BEGIN
    DELETE FROM visual_units_fts WHERE rowid = OLD.id;
    INSERT INTO visual_units_fts(rowid,title,notes,analysis,terms,transcript)
        SELECT id,title,notes,analysis,terms,transcript FROM unit_search_content WHERE id = NEW.id;
END;
"""

SEARCH_STATEMENTS = (
    UNIT_SEARCH_VIEW_SQL,
    """CREATE TRIGGER IF NOT EXISTS unit_fts_insert AFTER INSERT ON visual_units BEGIN
    INSERT INTO visual_units_fts(rowid,title,notes,analysis,terms,transcript)
        SELECT id,title,notes,analysis,terms,transcript FROM unit_search_content WHERE id = NEW.id;
END;""",
    UNIT_FTS_UPDATE_TRIGGER_SQL,
    """CREATE TRIGGER IF NOT EXISTS unit_fts_delete AFTER DELETE ON visual_units BEGIN
    DELETE FROM visual_units_fts WHERE rowid = OLD.id;
END;""",
    """CREATE TRIGGER IF NOT EXISTS work_fts_update AFTER UPDATE OF title ON works BEGIN
    DELETE FROM visual_units_fts WHERE rowid IN (SELECT id FROM visual_units WHERE work_id = NEW.id);
    INSERT INTO visual_units_fts(rowid,title,notes,analysis,terms,transcript)
        SELECT c.* FROM unit_search_content c JOIN visual_units u ON c.id = u.id WHERE u.work_id = NEW.id;
END;""",
)


def encode(value) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def unpack(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    return {key: json.loads(value) if key.endswith("_json") else value for key, value in dict(row).items()}


def update(conn, table, row_id, fields):
    """字段名由内部代码或显式白名单提供。"""
    if fields:
        columns = ", ".join(f"{field} = ?" for field in fields)
        values = [encode(value) if key.endswith("_json") else value for key, value in fields.items()]
        conn.execute(f"UPDATE {table} SET {columns} WHERE id = ?", (*values, row_id))


class Database:
    def __init__(self, path: Path = DATA_DIR / "mz.db"):
        self.path = Path(path)

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript("BEGIN IMMEDIATE;\n" + BASE_SCHEMA)
            additions = {
                "visual_units": {
                    "overview_json": "'{}'",
                    "analysis_cards_json": "'{}'",
                    "lego_model_used": "''",
                },
                "ontology_terms": {"perspective": "'aigc'", "card_code": "''"},
                "jobs": {"models_used_json": "'[]'"},
            }
            rebuild = False
            for table, fields in additions.items():
                columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
                for name, default in fields.items():
                    if name not in columns:
                        conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} TEXT NOT NULL DEFAULT {default}")
                        rebuild = rebuild or table == "visual_units"
            for kind, name, sql in (
                ("view", "unit_search_content", UNIT_SEARCH_VIEW_SQL),
                ("trigger", "unit_fts_update", UNIT_FTS_UPDATE_TRIGGER_SQL),
            ):
                row = conn.execute(
                    "SELECT sql FROM sqlite_master WHERE type=? AND name=?", (kind, name),
                ).fetchone()
                expected = sql.strip().removesuffix(";").replace(" IF NOT EXISTS ", " ", 1)
                if row is None or row["sql"] != expected:
                    conn.execute(f"DROP {kind.upper()} IF EXISTS {name}")
                    rebuild = True
            for sql in SEARCH_STATEMENTS:
                conn.execute(sql)
            if rebuild:
                conn.execute("DELETE FROM visual_units_fts")
                conn.execute("INSERT INTO visual_units_fts(rowid,title,notes,analysis,terms,transcript) "
                             "SELECT id,title,notes,analysis,terms,transcript FROM unit_search_content")

    @contextmanager
    def connect(self, *, write=False):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys=ON")
            if write:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get(self, table, row_id):
        with self.connect() as conn:
            return unpack(conn.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone())

    def query(self, sql, parameters=()):
        with self.connect() as conn:
            return [unpack(row) for row in conn.execute(sql, parameters)]

    def search(self, query, *, work_id=None, limit=50):
        parts = query.split()
        if not parts:
            return []
        joins, tests, params = [], [], []
        long_parts = [part for part in parts if len(part) >= 3]
        if long_parts:
            joins.append("JOIN visual_units_fts ON visual_units_fts.rowid = u.id")
            tests.append("visual_units_fts MATCH ?")
            params.append(" AND ".join('"' + part.replace('"', '""') + '"' for part in long_parts))
        short_parts = [part for part in parts if len(part) < 3]
        if short_parts:
            joins.append("JOIN unit_search_content c ON c.id = u.id")
            for part in short_parts:
                tests.append("instr(lower(c.title || ' ' || c.notes || ' ' || c.analysis || ' ' || c.terms || ' ' || c.transcript), lower(?)) > 0")
                params.append(part)
        if work_id is not None:
            tests.append("u.work_id = ?")
            params.append(work_id)
        order = "bm25(visual_units_fts), u.id" if long_parts else "u.id"
        return self.query(
            f"SELECT u.* FROM visual_units u {' '.join(joins)} WHERE {' AND '.join(tests)} ORDER BY {order} LIMIT ?",
            (*params, limit),
        )

