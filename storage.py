"""Lazy SQLite connections and transactional schema migrations."""

import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent / "var" / "onersene.db"
MIGRATIONS = (
    (1, (
        """CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            email TEXT NOT NULL UNIQUE CHECK (email = lower(email)),
            password_hash TEXT NOT NULL,
            display_name TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""",
        """CREATE TABLE sessions (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL
        )""",
        """CREATE TABLE saved_places (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            business_id INTEGER NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('want', 'visited', 'favorite')),
            note TEXT NOT NULL CHECK (length(note) <= 500),
            updated_at TEXT NOT NULL,
            PRIMARY KEY (user_id, business_id)
        )""",
        """CREATE TABLE user_preferences (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            budget TEXT CHECK (budget IN ('low', 'mid', 'high')),
            ambience TEXT CHECK (ambience IN ('quiet', 'lively', 'any')),
            diet TEXT NOT NULL CHECK (
                json_valid(diet) AND json_type(diet) = 'array'
            ),
            updated_at TEXT NOT NULL
        )""",
    )),
)


def utc_now():
    return datetime.now(timezone.utc)


def timestamp(value):
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def schema_version(db):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_version'"
    ).fetchone():
        return 0
    return db.execute("SELECT COALESCE(MAX(version), 0) FROM schema_version").fetchone()[0]


def migrate(db):
    if schema_version(db) >= MIGRATIONS[-1][0]:
        return
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY)")
        version = schema_version(db)
        for number, statements in MIGRATIONS:
            if number > version:
                for statement in statements:
                    db.execute(statement)
                db.execute("INSERT INTO schema_version (version) VALUES (?)", (number,))


def enable_wal(db):
    # SQLite can return BUSY immediately during a concurrent journal-mode change.
    deadline = time.monotonic() + 5
    while True:
        try:
            mode, = db.execute("PRAGMA journal_mode = WAL").fetchone()
            if mode != "wal":
                raise RuntimeError("SQLite could not enable WAL")
            return
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode & 0xff not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.02)


@contextmanager
def connect():
    path = Path(os.environ.get("ONERSENE_DB") or DEFAULT_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=5)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout = 5000")
        db.execute("PRAGMA foreign_keys = ON")
        enable_wal(db)
        migrate(db)
        with db:
            yield db
    finally:
        db.close()
