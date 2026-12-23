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
            diet TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""",
    )),
    (2, (
        """CREATE TABLE lists (
            id INTEGER PRIMARY KEY,
            owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 60),
            visibility TEXT NOT NULL CHECK (visibility IN ('private', 'link')),
            is_collaborative INTEGER NOT NULL DEFAULT 0 CHECK (is_collaborative IN (0, 1)),
            view_token TEXT NOT NULL UNIQUE,
            edit_token TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""",
        "CREATE INDEX lists_by_owner ON lists (owner_id, updated_at)",
        """CREATE TABLE list_items (
            list_id INTEGER NOT NULL REFERENCES lists(id) ON DELETE CASCADE,
            business_id INTEGER NOT NULL,
            added_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            position INTEGER NOT NULL CHECK (position >= 0),
            note TEXT NOT NULL CHECK (length(note) <= 500),
            added_at TEXT NOT NULL,
            PRIMARY KEY (list_id, business_id)
        )""",
    )),
    (3, (
        """CREATE TABLE list_members (
            list_id INTEGER NOT NULL REFERENCES lists(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role TEXT NOT NULL CHECK (role = 'editor'),
            joined_at TEXT NOT NULL,
            PRIMARY KEY (list_id, user_id)
        )""",
        "CREATE INDEX list_members_by_user ON list_members (user_id, list_id)",
        """CREATE TABLE list_votes (
            list_id INTEGER NOT NULL,
            business_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL,
            PRIMARY KEY (list_id, business_id, user_id),
            FOREIGN KEY (list_id, business_id) REFERENCES list_items (list_id, business_id) ON DELETE CASCADE
        )""",
    )),
    (4, (
        """CREATE TABLE visits (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            business_id INTEGER NOT NULL,
            source TEXT NOT NULL CHECK (source IN ('directions', 'manual')),
            created_at TEXT NOT NULL
        )""",
        "CREATE INDEX visits_by_user ON visits (user_id, created_at)",
        """CREATE TABLE place_feedback (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            business_id INTEGER NOT NULL,
            visit_id INTEGER UNIQUE REFERENCES visits(id) ON DELETE SET NULL,
            value INTEGER NOT NULL CHECK (value IN (1, -1)),
            created_at TEXT NOT NULL
        )""",
        "CREATE INDEX feedback_by_user ON place_feedback (user_id, created_at)",
        """CREATE TABLE feedback_reasons (
            feedback_id INTEGER NOT NULL REFERENCES place_feedback(id) ON DELETE CASCADE,
            reason_code TEXT NOT NULL,
            PRIMARY KEY (feedback_id, reason_code)
        )""",
        """CREATE TABLE hidden_businesses (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            business_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (user_id, business_id)
        )""",
        """CREATE TABLE dismissed_prompts (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            visit_id INTEGER NOT NULL REFERENCES visits(id) ON DELETE CASCADE,
            PRIMARY KEY (user_id, visit_id)
        )""",
    )),
    (5, (
        # Account type and Google link. A user without a row is a regular user.
        # Google-only accounts store a password_hash without "$", which
        # verify_password treats as "no password".
        """CREATE TABLE user_accounts (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            role TEXT NOT NULL CHECK (role IN ('user', 'business')),
            google_sub TEXT UNIQUE
        )""",
        # Owner-created businesses. Their ids start at 1000 so they never collide
        # with the demo catalog in data/demo.json.
        """CREATE TABLE businesses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
            name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
            category_id INTEGER NOT NULL,
            description TEXT NOT NULL,
            address TEXT NOT NULL,
            phone TEXT NOT NULL,
            opening_hours TEXT NOT NULL,
            latitude REAL NOT NULL CHECK (latitude BETWEEN -90 AND 90),
            longitude REAL NOT NULL CHECK (longitude BETWEEN -180 AND 180),
            amenities TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""",
        "INSERT INTO sqlite_sequence (name, seq) VALUES ('businesses', 999)",
        """CREATE TABLE campaigns (
            id INTEGER PRIMARY KEY,
            business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
            title TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 80),
            description TEXT NOT NULL,
            discount_text TEXT NOT NULL,
            starts_on TEXT NOT NULL,
            ends_on TEXT,
            is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
            created_at TEXT NOT NULL
        )""",
        "CREATE INDEX campaigns_by_business ON campaigns (business_id)",
        """CREATE TABLE menu_items (
            id INTEGER PRIMARY KEY,
            business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
            section TEXT NOT NULL CHECK (length(section) BETWEEN 1 AND 50),
            name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
            description TEXT NOT NULL,
            price REAL NOT NULL CHECK (price >= 0)
        )""",
        "CREATE INDEX menu_items_by_business ON menu_items (business_id)",
        """CREATE TABLE business_stats (
            business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
            day TEXT NOT NULL,
            kind TEXT NOT NULL CHECK (kind IN ('view', 'recommended')),
            count INTEGER NOT NULL CHECK (count > 0),
            PRIMARY KEY (business_id, day, kind)
        )""",
    )),
    (6, (
        """CREATE TABLE saved_campaigns (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            campaign_id INTEGER NOT NULL CHECK (campaign_id != 0),
            saved_at TEXT NOT NULL,
            PRIMARY KEY (user_id, campaign_id)
        )""",
        "CREATE INDEX saved_campaigns_by_campaign ON saved_campaigns(campaign_id)",
        # Demo IDs are negative and live in JSON. Remove owner campaigns before SQLite reuses IDs.
        """CREATE TRIGGER clear_saved_campaigns AFTER DELETE ON campaigns
           BEGIN DELETE FROM saved_campaigns WHERE campaign_id = OLD.id; END""",
    )),
    (7, (
        """CREATE TABLE business_photos (
            id INTEGER PRIMARY KEY,
            business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
            filename TEXT NOT NULL UNIQUE,
            mime_type TEXT NOT NULL CHECK (mime_type IN ('image/jpeg', 'image/png', 'image/webp')),
            is_cover INTEGER NOT NULL DEFAULT 0 CHECK (is_cover IN (0, 1)),
            created_at TEXT NOT NULL
        )""",
        "CREATE INDEX business_photos_by_business ON business_photos (business_id, is_cover DESC, id ASC)",
    )),
    (8, (
        """CREATE TABLE business_reviews (
            id INTEGER PRIMARY KEY,
            business_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
            comment TEXT NOT NULL CHECK (length(comment) <= 500),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE (business_id, user_id)
        )""",
        "CREATE INDEX business_reviews_by_business ON business_reviews (business_id, updated_at DESC, id DESC)",
    )),
    (9, (
        """CREATE TABLE IF NOT EXISTS muted_campaign_reminders (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS dismissed_campaign_reminders (
            user_id INTEGER NOT NULL, campaign_id INTEGER NOT NULL, day TEXT NOT NULL,
            PRIMARY KEY(user_id, campaign_id),
            FOREIGN KEY(user_id, campaign_id) REFERENCES saved_campaigns(user_id, campaign_id)
                ON DELETE CASCADE
        )""",
        """CREATE TRIGGER IF NOT EXISTS reopen_campaign_reminder AFTER UPDATE ON campaigns
            WHEN NEW.is_active = 1 AND (OLD.is_active = 0 OR NEW.ends_on IS NOT OLD.ends_on)
            BEGIN DELETE FROM dismissed_campaign_reminders
                  WHERE campaign_id = NEW.id AND day = 'ended'; END""",
    )),
    (10, (
        "ALTER TABLE campaigns ADD COLUMN per_user_limit INTEGER NOT NULL DEFAULT 1 CHECK(per_user_limit>0)",
        "ALTER TABLE campaigns ADD COLUMN total_limit INTEGER CHECK(total_limit>0)",
        "ALTER TABLE campaigns ADD COLUMN views INTEGER NOT NULL DEFAULT 0",
        """CREATE TABLE campaign_redemptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            campaign_id INTEGER REFERENCES campaigns(id) ON DELETE SET NULL,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            title TEXT NOT NULL, discount TEXT NOT NULL,
            code TEXT UNIQUE, issued_at TEXT NOT NULL, expires_at TEXT NOT NULL,
            redeemed_at TEXT, challenge TEXT, approved INTEGER NOT NULL DEFAULT 0
        )""",
        "CREATE INDEX redemption_counts ON campaign_redemptions(campaign_id,user_id,redeemed_at)",
        "CREATE INDEX redemption_history ON campaign_redemptions(user_id,redeemed_at)",
        """CREATE TABLE coupon_attempts (
            owner INTEGER REFERENCES users(id) ON DELETE CASCADE, action TEXT NOT NULL, attempted TEXT NOT NULL
        )""",
        "CREATE INDEX coupon_time ON coupon_attempts(attempted)",
        """CREATE TRIGGER forget_coupons BEFORE DELETE ON users BEGIN
            UPDATE campaign_redemptions SET code=NULL, challenge=NULL, approved=0 WHERE user_id=OLD.id;
        END""",
    )),
    (11, (
        """CREATE TABLE password_reset_tokens (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            used_at TEXT
        )""",
        "CREATE INDEX password_reset_tokens_by_user ON password_reset_tokens (user_id, created_at)",
    )),
    (12, (
        """CREATE TABLE user_accounts_new (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            role TEXT NOT NULL CHECK (role IN ('user', 'business', 'admin')),
            google_sub TEXT UNIQUE,
            suspended_at TEXT
        )""",
        "INSERT INTO user_accounts_new (user_id, role, google_sub) SELECT user_id, role, google_sub FROM user_accounts",
        "DROP TABLE user_accounts",
        "ALTER TABLE user_accounts_new RENAME TO user_accounts",
        "ALTER TABLE businesses ADD COLUMN removed_at TEXT",
        "ALTER TABLE businesses ADD COLUMN removal_reason TEXT",
        "ALTER TABLE campaigns ADD COLUMN removed_at TEXT",
        "ALTER TABLE campaigns ADD COLUMN removal_reason TEXT",
        """CREATE TABLE admin_actions (
            id INTEGER PRIMARY KEY,
            admin_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            action TEXT NOT NULL,
            target_type TEXT NOT NULL,
            target_id INTEGER NOT NULL,
            reason TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )""",
        "CREATE INDEX admin_actions_by_time ON admin_actions (created_at DESC, id DESC)",
    )),
    (13, (
        "ALTER TABLE businesses ADD COLUMN status TEXT NOT NULL DEFAULT 'approved' CHECK (status IN ('draft', 'pending', 'approved', 'rejected'))",
        "ALTER TABLE businesses ADD COLUMN status_note TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE businesses ADD COLUMN submitted_at TEXT",
        "ALTER TABLE businesses ADD COLUMN reviewed_at TEXT",
        "ALTER TABLE businesses ADD COLUMN reviewed_by INTEGER REFERENCES users(id) ON DELETE SET NULL",
    )),
    (14, (
        "ALTER TABLE campaigns ADD COLUMN image_filename TEXT",
        """CREATE TABLE campaign_stats (
            campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
            day TEXT NOT NULL,
            kind TEXT NOT NULL CHECK (kind IN ('view', 'recommended')),
            count INTEGER NOT NULL CHECK (count > 0),
            PRIMARY KEY (campaign_id, day, kind)
        )""",
    )),
    (15, (
        "ALTER TABLE business_reviews ADD COLUMN owner_reply TEXT",
        "ALTER TABLE business_reviews ADD COLUMN owner_replied_at TEXT",
    )),
    (16, (
        "ALTER TABLE menu_items ADD COLUMN image_filename TEXT",
    )),
    (17, (
        "ALTER TABLE menu_items ADD COLUMN is_available INTEGER NOT NULL DEFAULT 1 CHECK (is_available IN (0, 1))",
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
        # Early reminder builds used version 8 before reviews landed on main.
        if version == 8:
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "muted_campaign_reminders" in tables and "business_reviews" not in tables:
                for statement in dict(MIGRATIONS)[8]:
                    db.execute(statement)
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
            message = str(error).lower()
            if "locked" not in message and "busy" not in message:
                raise
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.02)


def database_path():
    return Path(os.environ.get("ONERSENE_DB") or DEFAULT_PATH)


def uploads_dir():
    configured = os.environ.get("ONERSENE_UPLOAD_DIR")
    return Path(configured) if configured else database_path().parent / "uploads"


def database_exists():
    """Reads that only need owner data can skip a database that was never created."""
    return database_path().is_file()


@contextmanager
def connect():
    path = database_path()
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
