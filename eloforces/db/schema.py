"""SQLite schema, connection context manager, and key-value metadata store."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from ..config import db_path


SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
    handle TEXT PRIMARY KEY,
    virtual_rating INTEGER NOT NULL,
    cf_rating INTEGER DEFAULT 0,
    cf_max_rating INTEGER DEFAULT 0,
    cf_rank TEXT DEFAULT '',
    matches_played INTEGER DEFAULT 0,
    last_synced_at INTEGER DEFAULT 0,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS problems (
    contest_id INTEGER NOT NULL,
    problem_index TEXT NOT NULL,
    name TEXT NOT NULL,
    rating INTEGER,
    tags TEXT DEFAULT '',
    PRIMARY KEY (contest_id, problem_index)
);
CREATE INDEX IF NOT EXISTS idx_problems_rating ON problems (rating, contest_id);

CREATE TABLE IF NOT EXISTS solved_cache (
    handle TEXT NOT NULL,
    contest_id INTEGER NOT NULL,
    problem_index TEXT NOT NULL,
    solved_at INTEGER DEFAULT 0,
    PRIMARY KEY (handle, contest_id, problem_index)
);

CREATE TABLE IF NOT EXISTS matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    handle TEXT NOT NULL,
    contest_id INTEGER NOT NULL,
    problem_index TEXT NOT NULL,
    problem_name TEXT NOT NULL,
    problem_rating INTEGER NOT NULL,
    tags TEXT DEFAULT '',
    mode TEXT NOT NULL,
    started_at INTEGER NOT NULL,
    ended_at INTEGER,
    time_limit_sec INTEGER NOT NULL,
    outcome TEXT NOT NULL,
    wa_count INTEGER DEFAULT 0,
    hints_used INTEGER DEFAULT 0,
    rating_before INTEGER NOT NULL,
    rating_after INTEGER NOT NULL,
    rated INTEGER DEFAULT 1,
    notes TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_matches_handle ON matches (handle, started_at DESC);

CREATE TABLE IF NOT EXISTS upsolve_queue (
    handle TEXT NOT NULL,
    contest_id INTEGER NOT NULL,
    problem_index TEXT NOT NULL,
    problem_name TEXT NOT NULL,
    problem_rating INTEGER NOT NULL,
    tags TEXT DEFAULT '',
    added_at INTEGER NOT NULL,
    reason TEXT DEFAULT 'timeout',
    resolved_at INTEGER,
    editorial_used INTEGER DEFAULT 0,
    notes TEXT DEFAULT '',
    PRIMARY KEY (handle, contest_id, problem_index)
);

CREATE TABLE IF NOT EXISTS blacklist (
    handle TEXT NOT NULL,
    contest_id INTEGER NOT NULL,
    problem_index TEXT NOT NULL,
    reason TEXT DEFAULT '',
    added_at INTEGER NOT NULL,
    PRIMARY KEY (handle, contest_id, problem_index)
);

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class BaseDatabase:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    def get_meta(self, key: str, default: str = "") -> str:
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
            return row["value"] if row else default

    def set_meta(self, key: str, value: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )
