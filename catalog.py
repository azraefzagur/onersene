"""Businesses, campaigns and menus: the demo catalog plus what owners add.

The demo catalog in data/demo.json is static. Owner-created businesses and
their campaigns, menus and counters live in SQLite and are read only when the
database already exists, so public GET requests never create files.
"""

import json
from datetime import date, timedelta
from pathlib import Path

from storage import connect, database_exists

ROOT = Path(__file__).resolve().parent
DEMO = json.loads((ROOT / "data" / "demo.json").read_text(encoding="utf-8"))
CATEGORIES = DEMO["categories"]
CITIES = DEMO["cities"]
DEMO_BUSINESSES = DEMO["businesses"]
FIRST_OWNER_ID = 1000

# Physical conditions a business can declare; the recommender matches requests against them.
AMENITIES = {
    "wifi": "Wi-Fi",
    "outlets": "Priz / şarj",
    "quiet": "Sessiz ortam",
    "outdoor": "Açık alan / bahçe",
    "sea_view": "Manzara",
    "parking": "Otopark",
    "accessible": "Engelli erişimi",
    "pets": "Evcil hayvan dostu",
    "kids": "Çocuk dostu",
    "open_24h": "7/24 açık",
    "delivery": "Eve teslimat",
    "card": "Kartla ödeme",
}
ACTIVE_SQL = "c.is_active = 1 AND c.starts_on <= ? AND (c.ends_on IS NULL OR c.ends_on >= ?)"


def category(category_id):
    return next((item for item in CATEGORIES if item["id"] == category_id), None)


def amenity_labels(keys):
    return [AMENITIES[key] for key in keys if key in AMENITIES]


def is_owned(business_id):
    return business_id >= FIRST_OWNER_ID


# ---------- rows ----------

def photo_from_row(row):
    return {
        "id": row["id"],
        "businessId": row["business_id"],
        "url": f"/uploads/{row['filename']}",
        "mimeType": row["mime_type"],
        "isCover": bool(row["is_cover"]),
        "createdAt": row["created_at"],
    }


def business_from_row(row, cover_photo=None):
    return {
        "id": row["id"],
        "name": row["name"],
        "categoryId": row["category_id"],
        "categoryName": (category(row["category_id"]) or {}).get("name", ""),
        "latitude": row["latitude"],
        "longitude": row["longitude"],
        "address": row["address"],
        "rating": None,
        "description": row["description"],
        "amenities": json.loads(row["amenities"]),
        "phone": row["phone"],
        "openingHours": row["opening_hours"],
        "coverPhoto": cover_photo,
    }


def campaign_from_row(row):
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


def menu_from_row(row):
    return {
        "id": row["id"],
        "businessId": row["business_id"],
        "section": row["section"],
        "name": row["name"],
        "description": row["description"],
        "price": row["price"],
    }


# ---------- reads ----------

def demo_campaigns(today=None):
    today = today or date.today()
    return [
        {
            "id": -index,
            "businessId": item["businessId"],
            "title": item["title"],
            "description": item["description"],
            "discountText": item["discountText"],
            "startsOn": (today + timedelta(days=item["startOffsetDays"])).isoformat(),
            "endsOn": (today + timedelta(days=item["endOffsetDays"])).isoformat(),
            "isActive": True,
        }
        for index, item in enumerate(DEMO.get("campaigns", []), start=1)
    ]


def cover_photo_for(db, business_id):
    row = db.execute(
        "SELECT filename FROM business_photos WHERE business_id = ? ORDER BY is_cover DESC, id ASC LIMIT 1",
        (business_id,),
    ).fetchone()
    return f"/uploads/{row['filename']}" if row else None


def photos_for(business_id):
    if not is_owned(business_id) or not database_exists():
        return []
    with connect() as db:
        rows = db.execute(
            "SELECT * FROM business_photos WHERE business_id = ? ORDER BY is_cover DESC, id ASC",
            (business_id,),
        )
        return [photo_from_row(row) for row in rows]


def owner_businesses():
    if not database_exists():
        return []
    with connect() as db:
        covers = {}
        for row in db.execute(
            "SELECT business_id, filename FROM business_photos ORDER BY is_cover DESC, id ASC"
        ):
            covers.setdefault(row["business_id"], f"/uploads/{row['filename']}")
        return [
            business_from_row(row, covers.get(row["id"]))
            for row in db.execute("SELECT * FROM businesses ORDER BY id")
        ]


def all_businesses():
    return DEMO_BUSINESSES + owner_businesses()


def get_business(business_id):
    return next((item for item in all_businesses() if item["id"] == business_id), None)


def active_campaigns(business_id=None):
    today = date.today()
    campaigns = [
        item for item in demo_campaigns(today)
        if item["startsOn"] <= today.isoformat() <= item["endsOn"]
        and (business_id is None or item["businessId"] == business_id)
    ]
    if database_exists() and (business_id is None or is_owned(business_id)):
        sql = f"SELECT c.* FROM campaigns AS c WHERE {ACTIVE_SQL}"
        params = [today.isoformat(), today.isoformat()]
        if business_id is not None:
            sql += " AND c.business_id = ?"
            params.append(business_id)
        with connect() as db:
            campaigns += [campaign_from_row(row) for row in db.execute(sql, params)]
    campaigns.sort(key=lambda item: (item["endsOn"] is None, item["endsOn"] or "", item["id"]))
    return campaigns


def menu_for(business_id):
    if not is_owned(business_id):
        return [
            {"id": -index, "businessId": item["businessId"], "section": item["section"],
             "name": item["name"], "description": item["description"], "price": item["price"]}
            for index, item in enumerate(DEMO.get("menuItems", []), start=1)
            if item["businessId"] == business_id
        ]
    if not database_exists():
        return []
    with connect() as db:
        rows = db.execute("SELECT * FROM menu_items WHERE business_id = ? ORDER BY section, id", (business_id,))
        return [menu_from_row(row) for row in rows]


# ---------- counters for the owner dashboard ----------

def record(business_ids, kind):
    """Count a view or a recommendation. Only owner businesses have a dashboard."""
    owned = [business_id for business_id in business_ids if is_owned(business_id)]
    if not owned or not database_exists():
        return
    with connect() as db:
        for business_id in owned:
            db.execute(
                """INSERT INTO business_stats (business_id, day, kind, count)
                   SELECT id, ?, ?, 1 FROM businesses WHERE id = ?
                   ON CONFLICT (business_id, day, kind) DO UPDATE SET count = count + 1""",
                (date.today().isoformat(), kind, business_id),
            )


def weekly_stats(db, business_id, kind):
    """Totals for the last 7 days and the 7 days before, plus daily counts (oldest first)."""
    today = date.today()
    days = [(today - timedelta(days=offset)).isoformat() for offset in range(13, -1, -1)]
    rows = dict(db.execute(
        "SELECT day, count FROM business_stats WHERE business_id = ? AND kind = ? AND day >= ?",
        (business_id, kind, days[0]),
    ).fetchall())
    counts = [rows.get(day, 0) for day in days]
    return {
        "last7": sum(counts[7:]),
        "previous7": sum(counts[:7]),
        "daily": [{"day": day, "count": count} for day, count in zip(days[7:], counts[7:])],
    }
