"""SQLite schema, seed data and row helpers."""

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED_FILE = ROOT / "data" / "demo.json"

# Physical conditions a business can declare; the AI recommender matches against these.
AMENITIES = {
    "wifi": "Wi-Fi",
    "outlets": "Priz / şarj",
    "quiet": "Sessiz ortam",
    "outdoor": "Açık alan / bahçe",
    "sea_view": "Deniz manzarası",
    "parking": "Otopark",
    "accessible": "Engelli erişimi",
    "pets": "Evcil hayvan dostu",
    "kids": "Çocuk dostu",
    "open_24h": "7/24 açık",
    "delivery": "Eve teslimat",
    "card": "Kartla ödeme",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    name TEXT NOT NULL,
    password_hash TEXT,
    google_sub TEXT UNIQUE,
    role TEXT NOT NULL CHECK (role IN ('user', 'business')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    map_icon TEXT NOT NULL,
    image TEXT
);
CREATE TABLE IF NOT EXISTS businesses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER UNIQUE REFERENCES users(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    description TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    opening_hours TEXT NOT NULL DEFAULT '',
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    rating REAL,
    amenities TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    discount_text TEXT NOT NULL DEFAULT '',
    starts_on TEXT NOT NULL,
    ends_on TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS menu_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    section TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    price REAL NOT NULL,
    position INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS stats_daily (
    business_id INTEGER NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('view', 'recommended')),
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (business_id, day, kind)
);
CREATE INDEX IF NOT EXISTS campaigns_business ON campaigns(business_id);
CREATE INDEX IF NOT EXISTS menu_business ON menu_items(business_id);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
"""


def connect(path):
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path):
    """Create tables and load the sample data into an empty database."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
            seed(conn)
    conn.close()


def seed(conn):
    data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    today = date.today()
    conn.executemany(
        "INSERT INTO categories (id, name, map_icon, image) VALUES (?, ?, ?, ?)",
        [(c["id"], c["name"], c["mapIcon"], c.get("image")) for c in data["categories"]],
    )
    conn.executemany(
        """INSERT INTO businesses (id, name, category_id, description, address, latitude, longitude, rating, amenities)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (b["id"], b["name"], b["categoryId"], b["description"], b["address"],
             b["latitude"], b["longitude"], b["rating"], json.dumps(b.get("amenities", [])))
            for b in data["businesses"]
        ],
    )
    conn.executemany(
        """INSERT INTO campaigns (business_id, title, description, discount_text, starts_on, ends_on)
           VALUES (?, ?, ?, ?, ?, ?)""",
        [
            (c["businessId"], c["title"], c["description"], c["discountText"],
             (today + timedelta(days=c["startOffsetDays"])).isoformat(),
             (today + timedelta(days=c["endOffsetDays"])).isoformat())
            for c in data.get("campaigns", [])
        ],
    )
    conn.executemany(
        "INSERT INTO menu_items (business_id, section, name, description, price, position) VALUES (?, ?, ?, ?, ?, ?)",
        [
            (m["businessId"], m["section"], m["name"], m["description"], m["price"], index)
            for index, m in enumerate(data.get("menuItems", []))
        ],
    )


def today_iso():
    return date.today().isoformat()


ACTIVE_CAMPAIGN_SQL = "c.is_active = 1 AND c.starts_on <= ? AND (c.ends_on IS NULL OR c.ends_on >= ?)"


def campaign_dict(row):
    return {
        "id": row["id"],
        "businessId": row["business_id"],
        "title": row["title"],
        "description": row["description"],
        "discountText": row["discount_text"],
        "startsOn": row["starts_on"],
        "endsOn": row["ends_on"],
        "isActive": bool(row["is_active"]),
    }


def menu_dict(row):
    return {
        "id": row["id"],
        "businessId": row["business_id"],
        "section": row["section"],
        "name": row["name"],
        "description": row["description"],
        "price": row["price"],
    }


def business_dict(row):
    amenities = json.loads(row["amenities"] or "[]")
    return {
        "id": row["id"],
        "name": row["name"],
        "categoryId": row["category_id"],
        "categoryName": row["category_name"],
        "latitude": row["latitude"],
        "longitude": row["longitude"],
        "address": row["address"],
        "phone": row["phone"],
        "openingHours": row["opening_hours"],
        "rating": row["rating"],
        "description": row["description"],
        "amenities": amenities,
        "amenityLabels": [AMENITIES[key] for key in amenities if key in AMENITIES],
        "activeCampaignCount": row["active_campaigns"],
    }


BUSINESS_SELECT = f"""
SELECT b.*, cat.name AS category_name,
       (SELECT COUNT(*) FROM campaigns c WHERE c.business_id = b.id AND {ACTIVE_CAMPAIGN_SQL}) AS active_campaigns
FROM businesses b JOIN categories cat ON cat.id = b.category_id
"""


def list_businesses(conn):
    today = today_iso()
    rows = conn.execute(BUSINESS_SELECT + " ORDER BY b.id", (today, today)).fetchall()
    return [business_dict(row) for row in rows]


def get_business(conn, business_id):
    today = today_iso()
    row = conn.execute(BUSINESS_SELECT + " WHERE b.id = ?", (today, today, business_id)).fetchone()
    return business_dict(row) if row else None


def active_campaigns(conn, business_id=None):
    today = today_iso()
    sql = f"SELECT c.* FROM campaigns c WHERE {ACTIVE_CAMPAIGN_SQL}"
    params = [today, today]
    if business_id is not None:
        sql += " AND c.business_id = ?"
        params.append(business_id)
    return [campaign_dict(row) for row in conn.execute(sql + " ORDER BY c.ends_on IS NULL, c.ends_on, c.id", params)]


def menu_for(conn, business_id):
    rows = conn.execute(
        "SELECT * FROM menu_items WHERE business_id = ? ORDER BY section, position, id", (business_id,)
    ).fetchall()
    return [menu_dict(row) for row in rows]


def count_event(conn, business_id, kind):
    conn.execute(
        """INSERT INTO stats_daily (business_id, day, kind, count) VALUES (?, ?, ?, 1)
           ON CONFLICT (business_id, day, kind) DO UPDATE SET count = count + 1""",
        (business_id, today_iso(), kind),
    )


def weekly_stats(conn, business_id, kind):
    """Totals for the last 7 days and the 7 days before, plus per-day counts (oldest first)."""
    today = date.today()
    days = [(today - timedelta(days=offset)).isoformat() for offset in range(13, -1, -1)]
    rows = dict(conn.execute(
        "SELECT day, count FROM stats_daily WHERE business_id = ? AND kind = ? AND day >= ?",
        (business_id, kind, days[0]),
    ).fetchall())
    counts = [rows.get(day, 0) for day in days]
    return {"last7": sum(counts[7:]), "previous7": sum(counts[:7]),
            "daily": [{"day": day, "count": count} for day, count in zip(days[7:], counts[7:])]}
