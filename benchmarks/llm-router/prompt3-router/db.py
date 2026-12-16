"""SQLite access for the blog."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_posts_created_at
    ON posts (created_at DESC, id DESC);
"""


@contextmanager
def connection(db_path: str) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str) -> None:
    path = Path(db_path).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    with connection(str(path)) as conn:
        conn.executescript(SCHEMA)


def fetch_one(
    db_path: str, sql: str, params: Iterable[Any] = ()
) -> Optional[sqlite3.Row]:
    with connection(db_path) as conn:
        return conn.execute(sql, params).fetchone()


def fetch_all(
    db_path: str, sql: str, params: Iterable[Any] = ()
) -> list[sqlite3.Row]:
    with connection(db_path) as conn:
        return conn.execute(sql, params).fetchall()


def execute(db_path: str, sql: str, params: Iterable[Any] = ()) -> int:
    with connection(db_path) as conn:
        cursor = conn.execute(sql, params)
        return cursor.lastrowid or 0