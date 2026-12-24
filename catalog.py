"""Businesses, campaigns and menus: the demo catalog plus what owners add.

The demo catalog in data/demo.json is static. Owner-created businesses and
their campaigns, menus and counters live in SQLite and are read only when the
database already exists, so public GET requests never create files.
"""

import json
import os
import statistics
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path

from storage import connect, database_exists

ROOT = Path(__file__).resolve().parent
DEMO = json.loads((ROOT / "data" / "demo.json").read_text(encoding="utf-8"))
CATEGORIES = DEMO["categories"]
CITIES = DEMO["cities"]
DEMO_BUSINESSES = DEMO["businesses"]

def _has_legacy_ankara():
    """Pick a catalog once at startup. Never create a database during import."""
    import sqlite3
    from contextlib import closing
    from storage import database_path

    path = database_path().resolve()
    if not path.is_file():
        return False
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='yerel20'"
        ).fetchone() is not None


CATALOG_MODE = os.getenv("ONERSENE_CATALOG", "auto").strip().lower()
if CATALOG_MODE not in ("demo", "ankara", "auto"):
    raise ValueError("ONERSENE_CATALOG: auto, demo veya ankara")
LEGACY_ANKARA = CATALOG_MODE != "demo" and _has_legacy_ankara()
ANKARA_CATALOG = CATALOG_MODE == "ankara" or LEGACY_ANKARA
ANKARA_CAMPAIGNS = []
GMK_REMOVED = {b["id"] for b in DEMO["businesses"] if b["categoryId"]==2} if ANKARA_CATALOG else set()
LOCAL_REPLACED = set()
if ANKARA_CATALOG:
    import hours
    LOCAL_REPLACED = {b["id"] for b in DEMO["businesses"] if b["categoryId"] in (1,2)}
    DEMO_BUSINESSES = [b for b in DEMO_BUSINESSES if b["id"] not in LOCAL_REPLACED]
    # Ankara marketleri 29
    LOCAL_REPLACED.update(b["id"] for b in DEMO["businesses"] if b["categoryId"] in (7, 8, 9, 10, 11))
    DEMO_BUSINESSES = [b for b in DEMO_BUSINESSES if b["categoryId"] not in (7, 8, 9, 10, 11)]
    _market_schedules = {
        951: hours.uniform_schedule("09:00", "21:00"),
        952: hours.uniform_schedule("09:00", "21:00"),
        953: hours.uniform_schedule("09:00", "21:00"),
        954: hours.weekly_schedule(("07:30", "23:00"), sat=("07:30", "23:00"), sun=("08:30", "23:00")),
        955: hours.uniform_schedule("08:30", "22:00"),
        956: hours.weekly_schedule(("08:00", "19:00"), sat=("08:00", "18:00"), sun=("09:00", "18:00")),
        957: hours.uniform_schedule("08:30", "21:00"),
        958: hours.uniform_schedule("08:30", "22:00"),
        959: hours.uniform_schedule("09:00", "21:00"),
    }
    for _id, _name, _street, _lat, _lng, _phone, _close, _delivery in [
        (951, "ŞOK Market · GMK", "Gazi Mustafa Kemal Blv. No:63/B", 39.927742, 32.846512, "0850 808 0000", "21:00", True),
        (952, "BİM · Şehit Gönenç", "Şehit Gönenç Cd. No:20/A", 39.9232706, 32.8438399, "0850 254 4444", "21:00", False),
        (953, "ŞOK Market · Necatibey", "Necatibey Cd. No:84/A", 39.922001, 32.847330, "0850 808 0000", "21:00", True),
        (954, "Ağırlar Market", "Akıncılar Sk. No:9 D:9", 39.928169, 32.844971, "0312 231 88 00", "23:00", True),
        (955, "Çağdaş Market · Milli Müdafaa", "Milli Müdafaa Cd. No:6/65-66", 39.920002, 32.852576, "0312 418 40 61", "22:00", True),
        (956, "Kızılay Başkent Market", "Ziya Gökalp Cd.", 39.920744, 32.856331, "0312 592 93 00", "19:00", False),
        (957, "Çağdaş Market · GMK", "Gazi Mustafa Kemal Blv. No:16", 39.922866, 32.850438, "0312 230 60 26", "21:00", True),
        (958, "Çağdaş Market · İzmir 1", "İzmir-1 Cd. No:19/A", 39.922908, 32.853312, "0312 419 49 63", "22:00", True),
        (959, "Tarım Kredi Kooperatif Market", "Necatibey Cd. No:60", 39.923974, 32.849423, "0312 281 24 00", "21:00", True),
    ]:
        DEMO_BUSINESSES.append(dict(id=_id,name=_name,categoryId=7,categoryName="Market",
            address=("Maltepe, " if _id<955 else "Kızılay, ")+_street+", Çankaya, Ankara", phone=_phone,
            latitude=_lat,longitude=_lng, rating=None, amenities=["delivery"] if _delivery else [],
            description=_street+" · Kapanış "+_close+(" · Tuvalet kâğıdı" if _id in (955,957,958) else ""),
            openingHours="Kapanış "+_close, schedule=_market_schedules[_id]))

    shared = json.loads((ROOT / "data" / "ankara.json").read_text(encoding="utf-8"))
    hour_sources = json.loads((ROOT / "data" / "ankara_sources.json").read_text(encoding="utf-8"))["hours"]
    for entry in shared["listings"]:
        listing = dict(entry, categoryName=next(
            c["name"] for c in CATEGORIES if c["id"] == entry["categoryId"]),
            verified=False, phone=entry.get("phone", ""), coverPhoto=None)
        if "schedule" in entry:
            valid_sched = hours.validate_schedule(entry["schedule"])
            if valid_sched:
                listing["schedule"] = valid_sched
            else:
                listing.pop("schedule", None)
        if str(entry["id"]) in hour_sources:
            listing["hoursSource"] = hour_sources[str(entry["id"])]
        DEMO_BUSINESSES.append(listing)

    # Legacy installs already have these venues in SQLite. Do not duplicate them.
    if not LEGACY_ANKARA:
        import re
        categories = {row["id"]: row["name"] for row in CATEGORIES}
        existing_ids = {row["id"] for row in DEMO_BUSINESSES}
        for entry in shared["businesses"]:
            if entry["id"] in existing_ids or not 801 <= entry["id"] <= 820:
                raise ValueError("Ankara katalog numarası geçersiz")
            existing_ids.add(entry["id"])
            business = dict(entry, categoryName=categories[entry["categoryId"]],
                            localSample=True, verified=False, rating=None, phone="", coverPhoto=None)
            valid_sched = hours.validate_schedule(entry.get("schedule"))
            if valid_sched:
                business["schedule"] = valid_sched
            else:
                match = re.fullmatch(r"(\d\d:\d\d)-(\d\d:\d\d)", entry.get("openingHours") or "")
                if match:
                    business["schedule"] = hours.uniform_schedule(*match.groups())
            DEMO_BUSINESSES.append(business)
        DEMO["menuItems"] = DEMO.get("menuItems", []) + shared["menuItems"]
        ANKARA_CAMPAIGNS = shared["campaigns"]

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
    "vegan_options": "Vegan seçenekler",
    "vegetarian_options": "Vejetaryen seçenekler",
    "gluten_free_options": "Glutensiz seçenekler",
}
PRICE_LEVEL_LOW_MAX = 150.0
PRICE_LEVEL_MID_MAX = 300.0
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
    keys = row.keys()
    item = {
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
    if "status" in keys:
        item["status"] = row["status"]
        item["statusNote"] = row["status_note"] or ""
        item["localSample"] = "yerel_ornek" in keys and bool(row["yerel_ornek"])
        item["verified"] = row["status"] == "approved" and not item["localSample"]
        if item["localSample"]:
            import re
            import hours
            m = re.fullmatch(r"(\d\d:\d\d)-(\d\d:\d\d)",item["openingHours"])
            if m:
                item["schedule"] = hours.uniform_schedule(*m.groups())
        item["submittedAt"] = row["submitted_at"]
        item["reviewedAt"] = row["reviewed_at"]
    if "removed_at" in keys and row["removed_at"]:
        item["removedAt"] = row["removed_at"]
        item["removalReason"] = row["removal_reason"] or ""
    return item


def campaign_from_row(row):
    keys = row.keys()
    image_filename = row["image_filename"] if "image_filename" in keys else None
    item = {
        "id": row["id"],
        "businessId": row["business_id"],
        "title": row["title"],
        "description": row["description"],
        "discountText": row["discount_text"],
        "perUserLimit": row["per_user_limit"],
        "totalLimit": row["total_limit"],
        "soldOut": bool(row["total_limit"] and "used" in keys and row["used"] >= row["total_limit"]),
        "startsOn": row["starts_on"],
        "endsOn": row["ends_on"],
        "isActive": bool(row["is_active"]),
        "imageUrl": f"/uploads/{image_filename}" if image_filename else None,
    }
    if "status" in keys:
        item["status"] = row["status"]
        item["statusNote"] = row["status_note"] or ""
        item["verified"] = row["status"] == "approved"
        item["submittedAt"] = row["submitted_at"]
        item["reviewedAt"] = row["reviewed_at"]
    if "removed_at" in keys and row["removed_at"]:
        item["removedAt"] = row["removed_at"]
        item["removalReason"] = row["removal_reason"] or ""
    return item


def menu_from_row(row):
    keys = row.keys()
    image_filename = row["image_filename"] if "image_filename" in keys else None
    return {
        "id": row["id"],
        "businessId": row["business_id"],
        "section": row["section"],
        "name": row["name"],
        "description": row["description"],
        "price": row["price"],
        "imageUrl": f"/uploads/{image_filename}" if image_filename else None,
        "isAvailable": bool(row["is_available"]) if "is_available" in keys else True,
    }


# ---------- reads ----------

def demo_campaigns(today=None):
    today = today or date.today()
    local = [{'businessId': 955,
      'description': 'Örnek kampanya, mağazada geçmez. 32’li tuvalet kâğıdı paketinde sepette '
                     '%20 indirim.',
      'discountText': '%20',
      'endsOn': '2027-01-05',
      'id': -9955,
      'isActive': True,
      'startsOn': '2026-12-23',
      'title': '32’li tuvalet kâğıdında %20 indirim'},
     {'businessId': 957,
      'description': 'Örnek kampanya, mağazada geçmez. 32’li tuvalet kâğıdı paketinde sepette '
                     '%20 indirim.',
      'discountText': '%20',
      'endsOn': '2027-01-05',
      'id': -9957,
      'isActive': True,
      'startsOn': '2026-12-23',
      'title': '32’li tuvalet kâğıdında %20 indirim'},
     {'businessId': 958,
      'description': 'Örnek kampanya, mağazada geçmez. 32’li tuvalet kâğıdı paketinde sepette '
                     '%20 indirim.',
      'discountText': '%20',
      'endsOn': '2027-01-05',
      'id': -9958,
      'isActive': True,
      'startsOn': '2026-12-23',
      'title': '32’li tuvalet kâğıdında %20 indirim'}] if ANKARA_CATALOG else []
    return local + [dict(c) for c in ANKARA_CAMPAIGNS] + [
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
        if item["businessId"] not in LOCAL_REPLACED
        if item["businessId"] not in GMK_REMOVED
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


def review_from_row(row, viewer_id=None):
    keys = row.keys()
    return {
        "id": row["id"],
        "businessId": row["business_id"],
        "authorName": row["display_name"],
        "rating": row["rating"],
        "comment": row["comment"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
        "isMine": viewer_id is not None and row["user_id"] == viewer_id,
        "ownerReply": row["owner_reply"] if "owner_reply" in keys else None,
        "ownerRepliedAt": row["owner_replied_at"] if "owner_replied_at" in keys else None,
    }


def review_summaries(db):
    rows = db.execute(
        "SELECT business_id, ROUND(AVG(rating), 1) AS average, COUNT(*) AS count "
        "FROM business_reviews GROUP BY business_id"
    )
    return {row["business_id"]: (row["average"], row["count"]) for row in rows}


def reviews_for(business_id, viewer_id=None, limit=50):
    if not database_exists():
        return {"average": None, "count": 0, "items": [], "mine": None}
    with connect() as db:
        summary = db.execute(
            "SELECT ROUND(AVG(rating), 1) AS average, COUNT(*) AS count FROM business_reviews WHERE business_id = ?",
            (business_id,),
        ).fetchone()
        rows = db.execute(
            """SELECT r.*, u.display_name FROM business_reviews AS r
               JOIN users AS u ON u.id = r.user_id
               WHERE r.business_id = ?
               ORDER BY r.updated_at DESC, r.id DESC
               LIMIT ?""",
            (business_id, limit),
        ).fetchall()
        mine_row = None
        if viewer_id is not None:
            mine_row = db.execute(
                """SELECT r.*, u.display_name FROM business_reviews AS r
                   JOIN users AS u ON u.id = r.user_id
                   WHERE r.business_id = ? AND r.user_id = ?""",
                (business_id, viewer_id),
            ).fetchone()
        return {
            "average": summary["average"] if summary and summary["count"] else None,
            "count": summary["count"] if summary else 0,
            "items": [review_from_row(row, viewer_id) for row in rows],
            "mine": review_from_row(mine_row, viewer_id) if mine_row else None,
        }


def _cover_photos_by_business(db):
    covers = {}
    for row in db.execute(
        "SELECT business_id, filename FROM business_photos ORDER BY is_cover DESC, id ASC"
    ):
        covers.setdefault(row["business_id"], f"/uploads/{row['filename']}")
    return covers


def owner_businesses():
    if not database_exists():
        return []
    with connect() as db:
        covers = _cover_photos_by_business(db)
        summaries = review_summaries(db)
        result = []
        for row in db.execute("SELECT * FROM businesses WHERE removed_at IS NULL AND status = 'approved' ORDER BY id"):
            item = business_from_row(row, covers.get(row["id"]))
            if item["id"] in summaries:
                avg, count = summaries[item["id"]]
                item["rating"] = avg
                item["reviewCount"] = count
            result.append(item)
        return result


def all_businesses():
    if not database_exists():
        return DEMO_BUSINESSES
    with connect() as db:
        covers = _cover_photos_by_business(db)
        summaries = review_summaries(db)
        owners = []
        for row in db.execute("SELECT * FROM businesses WHERE removed_at IS NULL AND status = 'approved' ORDER BY id"):
            item = business_from_row(row, covers.get(row["id"]))
            if item["id"] in summaries:
                avg, count = summaries[item["id"]]
                item["rating"] = avg
                item["reviewCount"] = count
            owners.append(item)
    if not summaries:
        return DEMO_BUSINESSES + owners
    demos = [
        {**item, "rating": summaries[item["id"]][0], "reviewCount": summaries[item["id"]][1], "ratingSource": "Önersene"}
        if item["id"] in summaries else item
        for item in DEMO_BUSINESSES
    ]
    return demos + owners


def get_business(business_id):
    return next((item for item in all_businesses() if item["id"] == business_id), None)


def campaign_day(now=None):
    zone = ZoneInfo("Europe/Istanbul")
    return (now or datetime.now(zone)).astimezone(zone).date()


def active_campaigns(business_id=None):
    today = campaign_day()
    campaigns = [
        item for item in demo_campaigns(today)
        if item["startsOn"] <= today.isoformat() <= item["endsOn"]
        and (business_id is None or item["businessId"] == business_id)
    ]
    if database_exists() and (business_id is None or is_owned(business_id)):
        sql = (
            f"SELECT c.*, (SELECT count(redeemed_at) FROM campaign_redemptions WHERE campaign_id=c.id) AS used "
            f"FROM campaigns AS c JOIN businesses AS b ON b.id = c.business_id "
            f"WHERE {ACTIVE_SQL} AND c.removed_at IS NULL AND b.removed_at IS NULL AND b.status = 'approved'"
        )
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
             "name": item["name"], "description": item["description"], "price": item["price"],
             "imageUrl": None, "isAvailable": True}
            for index, item in enumerate(DEMO.get("menuItems", []), start=1)
            if item["businessId"] == business_id
        ]
    if not database_exists():
        return []
    with connect() as db:
        rows = db.execute("SELECT * FROM menu_items WHERE business_id = ? ORDER BY section, id", (business_id,))
        return [menu_from_row(row) for row in rows]


def price_level_from_prices(prices):
    """Map menu item prices to a coarse budget bucket ('low', 'mid', 'high'), or None if empty."""
    valid = [float(p) for p in prices if p is not None and float(p) >= 0]
    if not valid:
        return None
    median = statistics.median(valid)
    if median <= PRICE_LEVEL_LOW_MAX:
        return "low"
    if median <= PRICE_LEVEL_MID_MAX:
        return "mid"
    return "high"


def price_level(business_id):
    return price_level_from_prices(item["price"] for item in menu_for(business_id))


def price_levels_for(business_ids):
    """Compute budget buckets for a set of businesses in a single DB read when present."""
    wanted = set(business_ids)
    if not wanted:
        return {}
    by_business = {}
    for item in DEMO.get("menuItems", []):
        if item["businessId"] in wanted:
            by_business.setdefault(item["businessId"], []).append(item["price"])
    owned_ids = [bid for bid in wanted if is_owned(bid)]
    if owned_ids and database_exists():
        placeholders = ",".join("?" for _ in owned_ids)
        with connect() as db:
            rows = db.execute(
                f"SELECT business_id, price FROM menu_items WHERE business_id IN ({placeholders})",
                owned_ids,
            )
            for row in rows:
                by_business.setdefault(row["business_id"], []).append(row["price"])
    return {bid: price_level_from_prices(prices) for bid, prices in by_business.items()}


# ---------- counters for the owner dashboard ----------

def record_campaign(campaign_ids, kind):
    """Count a view or a recommendation for owner campaigns (positive IDs only)."""
    owned = [cid for cid in set(campaign_ids) if isinstance(cid, int) and cid > 0]
    if not owned or not database_exists():
        return
    with connect() as db:
        for cid in owned:
            db.execute(
                """INSERT INTO campaign_stats (campaign_id, day, kind, count)
                   SELECT id, ?, ?, 1 FROM campaigns WHERE id = ?
                   ON CONFLICT (campaign_id, day, kind) DO UPDATE SET count = count + 1""",
                (date.today().isoformat(), kind, cid),
            )


def campaign_stats_for(db, campaign_ids):
    """Return last-7-day and all-time view/recommended counts per campaign."""
    ids = [cid for cid in campaign_ids if isinstance(cid, int) and cid > 0]
    result = {
        cid: {"views": {"last7": 0, "total": 0}, "recommended": {"last7": 0, "total": 0}}
        for cid in ids
    }
    if not ids:
        return result
    cutoff = (date.today() - timedelta(days=6)).isoformat()
    placeholders = ",".join("?" for _ in ids)
    rows = db.execute(
        f"""SELECT campaign_id, kind,
                   COALESCE(SUM(CASE WHEN day >= ? THEN count ELSE 0 END), 0) AS last7,
                   COALESCE(SUM(count), 0) AS total
            FROM campaign_stats
            WHERE campaign_id IN ({placeholders})
            GROUP BY campaign_id, kind""",
        (cutoff, *ids),
    )
    for row in rows:
        bucket = "views" if row["kind"] == "view" else "recommended"
        result[row["campaign_id"]][bucket] = {"last7": row["last7"], "total": row["total"]}
    return result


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
