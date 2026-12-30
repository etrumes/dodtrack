# -*- coding: utf-8 -*-
import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("DODTRACK_SQLITE", str(BASE_DIR / "data" / "dodtrack.sqlite3")))


def database_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip()
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql://", 1)
    return url


def use_postgres() -> bool:
    return database_url().startswith("postgresql")


def new_id() -> str:
    return str(uuid.uuid4())


def _adapt_sql(sql: str) -> str:
    if use_postgres():
        return sql.replace("?", "%s")
    return sql


class CompatConn:
    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, params=()):
        return self._conn.execute(_adapt_sql(sql), params)

    def executescript(self, script: str):
        if use_postgres():
            for statement in script.split(";"):
                text = statement.strip()
                if text:
                    self._conn.execute(text)
            return None
        return self._conn.executescript(script)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


@contextmanager
def get_conn():
    if use_postgres():
        import psycopg
        from psycopg.rows import dict_row

        raw = psycopg.connect(database_url(), row_factory=dict_row)
        conn = CompatConn(raw)
    else:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        raw = sqlite3.connect(DB_PATH)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA foreign_keys = ON")
        conn = CompatConn(raw)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
);

CREATE TABLE IF NOT EXISTS project_members (
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    PRIMARY KEY (project_id, user_id)
);

CREATE TABLE IF NOT EXISTS dod_criteria (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    description TEXT NOT NULL,
    mandatory INTEGER NOT NULL DEFAULT 1,
    iso_characteristic TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sprints (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    sequence_number INTEGER,
    created_at TEXT,
    created_by_user_id TEXT REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS stories (
    id TEXT PRIMARY KEY,
    sprint_id TEXT NOT NULL REFERENCES sprints(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    points INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'in_progress',
    reopen_count INTEGER NOT NULL DEFAULT 0,
    ever_closed INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS acceptance_criteria (
    id TEXT PRIMARY KEY,
    story_id TEXT NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    description TEXT NOT NULL,
    mandatory INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS verifications (
    id TEXT PRIMARY KEY,
    story_id TEXT NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    target_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    result INTEGER NOT NULL,
    evidence TEXT NOT NULL,
    created_at TEXT NOT NULL,
    latency_ms INTEGER NOT NULL,
    UNIQUE(story_id, target_type, target_id)
);

CREATE TABLE IF NOT EXISTS rework_events (
    id TEXT PRIMARY KEY,
    story_id TEXT NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    reason TEXT NOT NULL,
    hours REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS report_history (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    sprint_id TEXT NOT NULL REFERENCES sprints(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    format TEXT NOT NULL,
    sprint_name TEXT NOT NULL,
    cumplimiento_dod REAL NOT NULL,
    tasa_retrabajo REAL NOT NULL,
    payload_json TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'export',
    sprint_sequence INTEGER,
    created_at TEXT NOT NULL
);
"""


def _sqlite_columns(conn, table: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    names = set()
    for row in rows:
        names.add(row["name"] if isinstance(row, dict) else row[1])
    return names


def _backfill_sprint_created_at(conn):
    from datetime import datetime, timezone

    stamp = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "UPDATE sprints SET created_at = ? WHERE created_at IS NULL OR created_at = ''",
        (stamp,),
    )


def _backfill_sprint_sequences(conn):
    from .sprint_meta import parse_sprint_number

    projects = conn.execute("SELECT id FROM projects").fetchall()
    for project in projects:
        project_id = project["id"]
        rows = conn.execute(
            """
            SELECT id, name, sequence_number
            FROM sprints
            WHERE project_id = ?
            ORDER BY name ASC
            """,
            (project_id,),
        ).fetchall()
        fallback = 0
        for row in rows:
            current = row["sequence_number"]
            if current is not None:
                continue
            fallback += 1
            parsed = parse_sprint_number(row["name"])
            seq = parsed if parsed is not None else fallback
            conn.execute(
                "UPDATE sprints SET sequence_number = ? WHERE id = ?",
                (seq, row["id"]),
            )
    conn.execute(
        """
        UPDATE report_history
        SET sprint_sequence = (
            SELECT sequence_number FROM sprints WHERE sprints.id = report_history.sprint_id
        )
        WHERE sprint_sequence IS NULL
        """
    )


def _migrate(conn):
    if use_postgres():
        conn.execute("ALTER TABLE sessions ADD COLUMN IF NOT EXISTS expires_at TEXT")
        conn.execute("ALTER TABLE stories ADD COLUMN IF NOT EXISTS ever_closed INTEGER NOT NULL DEFAULT 0")
        conn.execute(
            "ALTER TABLE stories ADD COLUMN IF NOT EXISTS work_registered INTEGER NOT NULL DEFAULT 0"
        )
        conn.execute("ALTER TABLE sprints ADD COLUMN IF NOT EXISTS sequence_number INTEGER")
        conn.execute("ALTER TABLE sprints ADD COLUMN IF NOT EXISTS created_at TEXT")
        conn.execute("ALTER TABLE sprints ADD COLUMN IF NOT EXISTS created_by_user_id TEXT")
        conn.execute("ALTER TABLE report_history ADD COLUMN IF NOT EXISTS sprint_sequence INTEGER")
        _backfill_sprint_sequences(conn)
        _backfill_sprint_created_at(conn)
        return
    session_cols = _sqlite_columns(conn, "sessions")
    if "expires_at" not in session_cols:
        conn.execute("ALTER TABLE sessions ADD COLUMN expires_at TEXT")
    story_cols = _sqlite_columns(conn, "stories")
    if "ever_closed" not in story_cols:
        conn.execute("ALTER TABLE stories ADD COLUMN ever_closed INTEGER NOT NULL DEFAULT 0")
    story_cols = _sqlite_columns(conn, "stories")
    if "work_registered" not in story_cols:
        conn.execute("ALTER TABLE stories ADD COLUMN work_registered INTEGER NOT NULL DEFAULT 0")
    conn.execute(
        "UPDATE stories SET ever_closed = 1 WHERE status = 'closed' OR reopen_count > 0"
    )
    sprint_cols = _sqlite_columns(conn, "sprints")
    if "sequence_number" not in sprint_cols:
        conn.execute("ALTER TABLE sprints ADD COLUMN sequence_number INTEGER")
    sprint_cols = _sqlite_columns(conn, "sprints")
    if "created_at" not in sprint_cols:
        conn.execute("ALTER TABLE sprints ADD COLUMN created_at TEXT")
    if "created_by_user_id" not in sprint_cols:
        conn.execute("ALTER TABLE sprints ADD COLUMN created_by_user_id TEXT")
    history_cols = _sqlite_columns(conn, "report_history")
    if history_cols and "sprint_sequence" not in history_cols:
        conn.execute("ALTER TABLE report_history ADD COLUMN sprint_sequence INTEGER")
    _backfill_sprint_sequences(conn)
    _backfill_sprint_created_at(conn)


def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        _migrate(conn)


def row_to_dict(row):
    if row is None:
        return None
    return dict(row)


def rows_to_list(rows):
    return [dict(r) for r in rows]


def dump_json(data) -> str:
    return json.dumps(data, ensure_ascii=False)


def get_app_meta(conn: CompatConn, key: str) -> str | None:
    row = conn.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
    if not row:
        return None
    return row["value"]


def set_app_meta(conn: CompatConn, key: str, value: str) -> None:
    if use_postgres():
        conn.execute(
            """
            INSERT INTO app_meta (key, value) VALUES (?, ?)
            ON CONFLICT (key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )
        return
    conn.execute(
        """
        INSERT INTO app_meta (key, value) VALUES (?, ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (key, value),
    )
