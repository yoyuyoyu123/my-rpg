"""Wuji 2.0 SQLite persistence — WAL mode, foreign keys ON, clean single-source-of-truth schema."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.config import V2_DATA_DIR

DB_PATH = V2_DATA_DIR / "wuji_v2.db"


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_conn(db_path: Path = DB_PATH) -> Iterator[sqlite3.Connection]:
    conn = _connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path = DB_PATH) -> None:
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                world_id TEXT NOT NULL,
                world_name TEXT NOT NULL,
                pace TEXT NOT NULL DEFAULT 'medium',
                narrative_style TEXT NOT NULL DEFAULT 'webnovel',
                turn_no INTEGER NOT NULL DEFAULT 0,
                intent_json TEXT NOT NULL DEFAULT '{}',
                state_json TEXT NOT NULL DEFAULT '{}',
                clocks_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS turns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                turn_no INTEGER NOT NULL,
                mode TEXT NOT NULL DEFAULT 'action',
                player_input TEXT NOT NULL DEFAULT '',
                event_json TEXT NOT NULL DEFAULT '{}',
                narrative TEXT NOT NULL DEFAULT '',
                options_json TEXT NOT NULL DEFAULT '[]',
                deltas_json TEXT NOT NULL DEFAULT '[]',
                state_snapshot_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                UNIQUE(session_id, turn_no)
            );

            CREATE TABLE IF NOT EXISTS npcs (
                id TEXT NOT NULL,
                session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT '',
                speaking_style TEXT NOT NULL DEFAULT '',
                micro_status TEXT NOT NULL DEFAULT '',
                attitude INTEGER NOT NULL DEFAULT 0,
                lock_level TEXT NOT NULL DEFAULT 'none',
                knows_json TEXT NOT NULL DEFAULT '[]',
                memoir TEXT NOT NULL DEFAULT '',
                updated_turn INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (session_id, id)
            );

            CREATE INDEX IF NOT EXISTS ix_turns_session_no ON turns(session_id, turn_no);

            CREATE TABLE IF NOT EXISTS webnovel_blueprints (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT '通用经典',
                region TEXT NOT NULL DEFAULT '中日经典',
                icon TEXT NOT NULL DEFAULT '📖',
                summary TEXT NOT NULL DEFAULT '',
                references_json TEXT NOT NULL DEFAULT '[]',
                match_worlds_json TEXT NOT NULL DEFAULT '[]',
                match_tags_json TEXT NOT NULL DEFAULT '[]',
                stages_json TEXT NOT NULL DEFAULT '{}',
                anti_patterns_json TEXT NOT NULL DEFAULT '[]',
                linked_works_json TEXT NOT NULL DEFAULT '[]',
                builtin INTEGER NOT NULL DEFAULT 1,
                usage_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS ix_blueprints_cat ON webnovel_blueprints(category, builtin);
            """
        )
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(webnovel_blueprints)").fetchall()}
        if "corpus_json" not in cols:
            conn.execute("ALTER TABLE webnovel_blueprints ADD COLUMN corpus_json TEXT NOT NULL DEFAULT '{}'")


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return default
