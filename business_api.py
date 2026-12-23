"""Flask Blueprint for business owners, public campaigns, photos and AI recommendations."""

import json
import os
import re
import secrets
from datetime import date

from flask import Blueprint, request

import auth
import catalog
import campaign_reminders
import feedback_api
import geocoder
import google_auth
import hours
from account_api import ApiError, NO_SESSION, empty_response, get_preferences, json_response, read_body
from recommend import GeminiRecommender, recommend
from ai_provider import create_recommender, provider_info
from storage import connect, timestamp, uploads_dir, utc_now

bp = Blueprint("business", __name__, url_prefix="/api")

MAX_PHOTO_BYTES = 2 * 1024 * 1024
MAX_PHOTOS_PER_BUSINESS = 5
PHOTO_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
# Gemini direct v26
gemini = create_recommender()
gemini.require_ai = os.getenv("ONERSENE_AI", "").lower() != "off" and (
    catalog.ANKARA_CATALOG or os.getenv("ONERSENE_AI", "").lower() == "on"
    or bool(os.getenv("GEMINI_API_KEY", "").strip())
    or bool(os.getenv("EVREN_API_KEY", "").strip())
)
ai_requests = auth.RateLimit(int(os.environ.get("AI_REQUESTS_PER_HOUR", "30")), 3600)
review_requests = auth.RateLimit(int(os.environ.get("REVIEW_WRITES_PER_HOUR", "20")), 3600)
geocode_requests = auth.RateLimit(int(os.environ.get("GEOCODE_REQUESTS_PER_HOUR", "30")), 3600)


# ---------- input validation ----------

def text(body, name, label, max_length, required=False):
    value = body.get(name)
    if value is None:
        value = ""
    if not isinstance(value, str) or "\x00" in value:
        raise ApiError(400, f"{label} metin olmalı", name)
    value = value.strip()
    if required and not value:
        raise ApiError(400, f"{label} gerekli", name)
    if len(value) > max_length:
        raise ApiError(400, f"{label} en fazla {max_length} karakter olabilir", name)
    return value


def number(body, name, label, minimum, maximum, required=True):
    value = body.get(name)
    if value is None or value == "":
        if required:
            raise ApiError(400, f"{label} gerekli", name)
        return None
    if isinstance(value, bool):
        raise ApiError(400, f"{label} sayı olmalı", name)
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ApiError(400, f"{label} sayı olmalı", name) from None
    if not minimum <= result <= maximum:
        raise ApiError(400, f"{label} {minimum} ile {maximum} arasında olmalı", name)
    return result


def day(body, name, label):
    value = body.get(name)
    if value is None or value == "":
        return None
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise ApiError(400, f"{label} YYYY-AA-GG biçiminde olmalı", name) from None


def opening_hours_value(body):
    if "schedule" in body and body["schedule"] is not None:
        valid = hours.validate_schedule(body["schedule"])
        if not valid:
            raise ApiError(400, "Geçerli 7 günlük çalışma saatleri seçin (açılış ve kapanış saati farklı olmalı)", "openingHours")
        return json.dumps(valid, separators=(",", ":"))
    raw = body.get("openingHours")
    if isinstance(raw, dict):
        valid = hours.validate_schedule(raw)
        if not valid:
            raise ApiError(400, "Geçerli 7 günlük çalışma saatleri seçin (açılış ve kapanış saati farklı olmalı)", "openingHours")
        return json.dumps(valid, separators=(",", ":"))
    if isinstance(raw, str) and raw.strip().startswith("{"):
        try:
            parsed = json.loads(raw)
        except ValueError:
            raise ApiError(400, "Geçersiz çalışma saatleri biçimi", "openingHours") from None
        valid = hours.validate_schedule(parsed)
        if not valid:
            raise ApiError(400, "Geçerli 7 günlük çalışma saatleri seçin (açılış ve kapanış saati farklı olmalı)", "openingHours")
        return json.dumps(valid, separators=(",", ":"))
    return text(body, "openingHours", "Çalışma saatleri", 100)


def business_fields(body):
    category_id = body.get("categoryId")
    try:
        category_id = int(category_id)
    except (TypeError, ValueError):
        raise ApiError(400, "Kategori seçin", "categoryId") from None
    if not catalog.category(category_id):
        raise ApiError(400, "Geçersiz kategori", "categoryId")
    amenities = body.get("amenities") or []
    if not isinstance(amenities, list) or any(key not in catalog.AMENITIES for key in amenities):
        raise ApiError(400, "Geçersiz fiziki özellik", "amenities")
    return {
        "name": text(body, "name", "İşletme adı", 80, required=True),
        "category_id": category_id,
        "description": text(body, "description", "Açıklama", 500),
        "address": text(body, "address", "Adres", 200, required=True),
        "phone": text(body, "phone", "Telefon", 30),
        "opening_hours": opening_hours_value(body),
        "latitude": number(body, "latitude", "Enlem", -90, 90),
        "longitude": number(body, "longitude", "Boylam", -180, 180),
        "amenities": json.dumps(list(dict.fromkeys(amenities))),
    }


def coupon_limit(value):
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 9:
        value = int(value)
    if type(value) is not int or not 1 <= value <= 999999999:
        raise ApiError(400, "Kullanım sınırı pozitif bir tam sayı olmalı")
    return value


def campaign_fields(body):
    starts_on = day(body, "startsOn", "Başlangıç tarihi") or catalog.campaign_day().isoformat()
    ends_on = day(body, "endsOn", "Bitiş tarihi")
    if ends_on and ends_on < starts_on:
        raise ApiError(400, "Bitiş tarihi başlangıçtan önce olamaz", "endsOn")
    return {
        "title": text(body, "title", "Kampanya başlığı", 80, required=True),
        "description": text(body, "description", "Açıklama", 500),
        "discount_text": text(body, "discountText", "İndirim etiketi", 30),
        **({"per_user_limit": coupon_limit(body["perUserLimit"])} if "perUserLimit" in body else {}),
        **({"total_limit": None if body["totalLimit"] in ("", None) else coupon_limit(body["totalLimit"])}
           if "totalLimit" in body else {}),
        "starts_on": starts_on,
        "ends_on": ends_on,
        "is_active": 0 if body.get("isActive") is False else 1,
    }


def menu_fields(body):
    return {
        "section": text(body, "section", "Menü bölümü", 50, required=True),
        "name": text(body, "name", "Ürün adı", 80, required=True),
        "description": text(body, "description", "Açıklama", 200),
        "price": number(body, "price", "Fiyat", 0, 100000),
        "is_available": 0 if body.get("isAvailable") is False else 1,
    }


TABLES = {
    "campaigns": ("campaigns", campaign_fields, catalog.campaign_from_row, "starts_on DESC, id DESC"),
    "menu": ("menu_items", menu_fields, catalog.menu_from_row, "section, id"),
}


# ---------- helpers ----------

def current_user(required=True):
    token = auth.read_token(request.headers)
    user = None
    if token and catalog.database_exists():
        with connect() as db:
            user = auth.session_user(db, token)
    if not user and required:
        raise ApiError(401, NO_SESSION)
    return user


def owner():
    user = current_user()
    if user["role"] != "business":
        raise ApiError(403, "Bu işlem yalnızca işletme hesapları içindir")
    return user


def owned_business(db, user, required=True):
    row = db.execute("SELECT * FROM businesses WHERE owner_id = ?", (user["id"],)).fetchone()
    if not row and required:
        raise ApiError(404, "Önce işletme bilgilerini kaydet")
    return row


def public_campaigns():
    businesses = {item["id"]: item for item in catalog.all_businesses()}
    result = []
    for campaign in catalog.active_campaigns():
        business = businesses.get(campaign["businessId"])
        if business:
            summary = ("id", "name", "categoryId", "categoryName", "address", "latitude", "longitude")
            result.append({**campaign, "business": {key: business[key] for key in summary}})
    return result


def dashboard(db, row):
    business = catalog.business_from_row(row, catalog.cover_photo_for(db, row["id"]))
    today = catalog.campaign_day()
    campaigns = [catalog.campaign_from_row(item) for item in db.execute(
        "SELECT * FROM campaigns WHERE business_id = ? ORDER BY starts_on DESC, id DESC", (row["id"],))]
    live = [item for item in campaigns if item["isActive"] and item["startsOn"] <= today.isoformat()
            and (item["endsOn"] is None or item["endsOn"] >= today.isoformat())]
    for item in live:
        item["daysLeft"] = (date.fromisoformat(item["endsOn"]) - today).days if item["endsOn"] else None
    live.sort(key=lambda item: (item["endsOn"] is None, item["endsOn"] or ""))
    planned = [item for item in campaigns if item["isActive"] and item["startsOn"] > today.isoformat()]
    menu_count, = db.execute("SELECT COUNT(*) FROM menu_items WHERE business_id = ?", (row["id"],)).fetchone()
    checklist = [
        ("description", "Açıklama yaz", bool(business["description"]), "/panel/edit"),
        ("phone", "Telefon ekle", bool(business["phone"]), "/panel/edit"),
        ("openingHours", "Çalışma saatlerini gir", bool(business["openingHours"]), "/panel/edit"),
        ("amenities", "Fiziki şartları işaretle", len(business["amenities"]) >= 2, "/panel/edit"),
        ("menu", "Menüye ürün ekle", menu_count > 0, "/panel/menu"),
        ("campaign", "Bir kampanya yayınla", bool(live), "/panel/campaigns"),
    ]
    review_summary = db.execute(
        "SELECT ROUND(AVG(rating), 1) AS average, COUNT(*) AS count FROM business_reviews WHERE business_id = ?",
        (row["id"],),
    ).fetchone()
    recent_reviews = [
        catalog.review_from_row(item)
        for item in db.execute(
            """SELECT r.*, u.display_name FROM business_reviews AS r
               JOIN users AS u ON u.id = r.user_id
               WHERE r.business_id = ?
               ORDER BY r.updated_at DESC, r.id DESC
               LIMIT 5""",
            (row["id"],),
        )
    ]
    if review_summary and review_summary["count"]:
        business["rating"] = review_summary["average"]
        business["reviewCount"] = review_summary["count"]
    return {
        "business": business,
        "savedCount": db.execute("SELECT COUNT(*) FROM saved_places WHERE business_id = ?",
                                 (row["id"],)).fetchone()[0],
        "views": catalog.weekly_stats(db, row["id"], "view"),
        "recommended": catalog.weekly_stats(db, row["id"], "recommended"),
        "liveCampaigns": live,
        "plannedCampaigns": planned,
        "campaignCount": len(campaigns),
        "menuCount": menu_count,
        "reviewSummary": {
            "average": review_summary["average"] if review_summary and review_summary["count"] else None,
            "count": review_summary["count"] if review_summary else 0,
        },
        "recentReviews": recent_reviews,
        "checklist": [{"key": k, "label": label, "done": done, "href": href} for k, label, done, href in checklist],
    }


def detect_image_mime(raw):
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return None


def read_photo_bytes():
    length_text = request.headers.get("Content-Length", "0")
    if not re.fullmatch(r"[0-9]+", length_text):
        raise ApiError(400, "Geçersiz istek uzunluğu", "photo")
    length = int(length_text)
    if length == 0:
        raise ApiError(400, "Fotoğraf dosyası boş olamaz", "photo")
    if length > MAX_PHOTO_BYTES:
        raise ApiError(413, "Fotoğraf en fazla 2 MB olabilir", "photo")
    return request.get_data(cache=False)


def _my_items(method, resource, item_id=None):
    body = read_body(required=True) if method in ("POST", "PUT") else None
    user = owner()
    table, fields_for, to_dict, order = TABLES[resource]
    with connect() as db:
        if method != "GET":
            db.execute("BEGIN IMMEDIATE")
        business_id = owned_business(db, user)["id"]
        if item_id is None and method == "GET":
            rows = db.execute(f"SELECT * FROM {table} WHERE business_id = ? ORDER BY {order}", (business_id,)).fetchall()
            items = [to_dict(row) for row in rows]
            if table == "campaigns":
                stats = catalog.campaign_stats_for(db, [item["id"] for item in items])
                for item in items:
                    item["stats"] = stats.get(
                        item["id"],
                        {"views": {"last7": 0, "total": 0}, "recommended": {"last7": 0, "total": 0}},
                    )
            return json_response(items)
        if item_id is None:
            fields = fields_for(body)
            if table == "campaigns":
                fields["created_at"] = timestamp(utc_now())
            new_id = db.execute(
                f"INSERT INTO {table} (business_id, {', '.join(fields)}) VALUES (?, {', '.join('?' for _ in fields)})",
                (business_id, *fields.values()),
            ).lastrowid
            return json_response(to_dict(db.execute(f"SELECT * FROM {table} WHERE id = ?", (new_id,)).fetchone()), 201)
        if not db.execute(f"SELECT 1 FROM {table} WHERE id = ? AND business_id = ?", (item_id, business_id)).fetchone():
            raise ApiError(404, "Kayıt bulunamadı")
        if method == "DELETE":
            old_image = None
            if table in ("campaigns", "menu_items"):
                img_row = db.execute(f"SELECT image_filename FROM {table} WHERE id = ?", (item_id,)).fetchone()
                old_image = img_row["image_filename"] if img_row else None
            db.execute(f"DELETE FROM {table} WHERE id = ?", (item_id,))
            if old_image:
                (uploads_dir() / old_image).unlink(missing_ok=True)
            return empty_response(204)
        fields = fields_for(body)
        db.execute(f"UPDATE {table} SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), item_id))
        return json_response(to_dict(db.execute(f"SELECT * FROM {table} WHERE id = ?", (item_id,)).fetchone()))


# ---------- public routes ----------

@bp.get("/config")
def get_config():
    return json_response({"googleClientId": google_auth.client_id() or None, "aiEnabled": gemini.enabled,
                          "aiProvider": provider_info()})


@bp.get("/amenities")
def get_amenities():
    raw_list = request.args.getlist("categoryId")
    if not raw_list:
        return json_response([{"key": key, "label": label} for key, label in catalog.AMENITIES.items()])
    if len(raw_list) > 1:
        raise ApiError(400, "categoryId parametresi pozitif bir tam sayı olmalıdır.", "categoryId")
    raw = raw_list[0]
    if not raw or raw.strip() != raw or not raw.isdigit() or int(raw) < 1:
        raise ApiError(400, "categoryId parametresi pozitif bir tam sayı olmalıdır.", "categoryId")
    category_id = int(raw)
    if not catalog.category(category_id):
        raise ApiError(404, "Kategori bulunamadı")
    present = set()
    for business in catalog.all_businesses():
        if business["categoryId"] == category_id:
            present.update(business.get("amenities") or [])
    return json_response([{"key": key, "label": label} for key, label in catalog.AMENITIES.items() if key in present])


import hours as _cmp_hours


PRICE_LABELS = {
    "low": "₺ · Ekonomik",
    "mid": "₺₺ · Orta",
    "high": "₺₺₺ · Yüksek",
}


def _hours_summary_for(business):
    sched = _cmp_hours.schedule_for(business)
    if sched:
        rows = _cmp_hours.format_schedule_rows(sched)
        texts = {r["text"] for r in rows}
        if len(texts) == 1:
            return f"Her gün {rows[0]['text']}"
        now_idx = _cmp_hours.now_istanbul().weekday()
        today_row = rows[now_idx]
        return f"Bugün ({today_row['label']}): {today_row['text']}"
    raw = str(business.get("openingHours") or "").strip()
    return raw or "Belirtilmemiş"


@bp.get("/businesses/compare")
def compare_businesses():
    raw_ids = (request.args.get("ids") or "").strip()
    parts = [p.strip() for p in raw_ids.split(",") if p.strip()]
    if len(parts) != 2 or not all(re.fullmatch(r"[1-9][0-9]{0,18}", p) for p in parts):
        raise ApiError(400, "Karşılaştırma için 2 farklı işletme seçilmelidir", "ids")
    ids = [int(p) for p in parts]
    if ids[0] == ids[1]:
        raise ApiError(400, "Aynı işletme iki kez karşılaştırılamaz", "ids")
    by_id = {b["id"]: b for b in catalog.all_businesses()}
    for bid in ids:
        if bid not in by_id:
            raise ApiError(404, "Seçilen işletmelerden biri bulunamadı")
    levels = catalog.price_levels_for(ids)
    items = []
    for bid in ids:
        b = by_id[bid]
        level = levels.get(bid)
        amenities = b.get("amenities") or []
        items.append({
            "id": b["id"],
            "name": b["name"],
            "categoryId": b["categoryId"],
            "categoryName": b.get("categoryName", ""),
            "address": b.get("address", ""),
            "phone": b.get("phone", ""),
            "latitude": b.get("latitude"),
            "longitude": b.get("longitude"),
            "coverPhoto": b.get("coverPhoto"),
            "verified": bool(b.get("verified")),
            "rating": b.get("rating"),
            "reviewCount": b.get("reviewCount", 0),
            "priceLevel": level,
            "priceLabel": PRICE_LABELS.get(level, "Belirtilmemiş"),
            "openStatus": _cmp_hours.open_status(b),
            "openingHoursSummary": _hours_summary_for(b),
            "amenities": amenities,
            "amenityLabels": catalog.amenity_labels(amenities),
            "campaigns": catalog.active_campaigns(bid),
            "menuCount": len(catalog.menu_for(bid)),
        })
    all_amenity_keys = list(dict.fromkeys([k for item in items for k in item["amenities"] if k in catalog.AMENITIES]))
    return json_response({
        "items": items,
        "amenityMatrix": [{"key": k, "label": catalog.AMENITIES[k]} for k in all_amenity_keys],
    })


@bp.get("/campaigns")
def list_campaigns():
    return json_response(public_campaigns())


@bp.get("/businesses/<pos_int:business_id>/extras")
def business_extras(business_id):
    business = catalog.get_business(business_id)
    if not business:
        raise ApiError(404, "İşletme bulunamadı")
    active_camps = catalog.active_campaigns(business_id)
    if catalog.is_owned(business_id) and request.args.get("track", "1") != "0":
        user = current_user(required=False)
        owner_id = None
        with connect() as db:
            row = db.execute("SELECT owner_id FROM businesses WHERE id = ?", (business_id,)).fetchone()
            owner_id = row["owner_id"] if row else None
        if not user or user["id"] != owner_id:
            catalog.record([business_id], "view")
            catalog.record_campaign([c["id"] for c in active_camps], "view")
    sched = hours.schedule_for(business)
    return json_response({
        "amenities": business.get("amenities", []),
        "amenityLabels": catalog.amenity_labels(business.get("amenities", [])),
        "phone": business.get("phone", ""),
        "openingHours": business.get("openingHours", ""),
        "scheduleRows": hours.format_schedule_rows(sched) if sched else [],
        "todayDay": hours.DAYS[hours.now_istanbul().weekday()],
        "openStatus": hours.open_status(business),
        "campaigns": active_camps,
        "menu": catalog.menu_for(business_id),
        "photos": catalog.photos_for(business_id),
    })


def review_fields(body):
    rating = body.get("rating")
    if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
        raise ApiError(400, "Puan 1 ile 5 arasında tam sayı olmalı", "rating")
    comment = text(body, "comment", "Yorum", 500, required=False)
    return rating, comment


def _handle_business_review(business_id):
    method = request.method
    body = read_body(required=True) if method in ("POST", "PUT") else (
        read_body(required=False) if method == "DELETE" else None
    )
    if method == "DELETE" and body:
        raise ApiError(400, "Bu işlem istek gövdesi kabul etmiyor")
    business = catalog.get_business(business_id)
    if not business:
        raise ApiError(404, "İşletme bulunamadı")
    if method == "GET":
        viewer = current_user(required=False)
        data = catalog.reviews_for(business_id, viewer["id"] if viewer else None)
        is_owner = False
        if viewer and catalog.is_owned(business_id) and catalog.database_exists():
            with connect() as db:
                row = db.execute("SELECT owner_id FROM businesses WHERE id = ?", (business_id,)).fetchone()
                is_owner = bool(row and row["owner_id"] == viewer["id"])
        data["canReview"] = bool(viewer) and not is_owner
        data["isOwner"] = is_owner
        return json_response(data)

    user = current_user()
    if method == "DELETE":
        with connect() as db:
            db.execute("DELETE FROM business_reviews WHERE business_id = ? AND user_id = ?", (business_id, user["id"]))
        return empty_response(204)

    if catalog.is_owned(business_id):
        with connect() as db:
            row = db.execute("SELECT owner_id FROM businesses WHERE id = ?", (business_id,)).fetchone()
            if row and row["owner_id"] == user["id"]:
                raise ApiError(403, "Kendi işletmeni puanlayamazsın")

    rating, comment = review_fields(body)
    if not review_requests.accept_request(f"user:{user['id']}"):
        raise ApiError(429, "Çok sık değerlendirme gönderdin. Lütfen biraz sonra tekrar dene.")

    now = timestamp(utc_now())
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        existed = db.execute(
            "SELECT id FROM business_reviews WHERE business_id = ? AND user_id = ?",
            (business_id, user["id"]),
        ).fetchone()
        db.execute(
            """INSERT INTO business_reviews (business_id, user_id, rating, comment, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT (business_id, user_id) DO UPDATE SET
                   rating = excluded.rating,
                   comment = excluded.comment,
                   updated_at = excluded.updated_at""",
            (business_id, user["id"], rating, comment, now, now),
        )
        row = db.execute(
            """SELECT r.*, u.display_name FROM business_reviews AS r
               JOIN users AS u ON u.id = r.user_id
               WHERE r.business_id = ? AND r.user_id = ?""",
            (business_id, user["id"]),
        ).fetchone()
        summary = db.execute(
            "SELECT ROUND(AVG(rating), 1) AS average, COUNT(*) AS count FROM business_reviews WHERE business_id = ?",
            (business_id,),
        ).fetchone()
    return json_response({
        "review": catalog.review_from_row(row, user["id"]),
        "average": summary["average"],
        "count": summary["count"],
    }, 200 if existed else 201)


@bp.route("/businesses/<pos_int:business_id>/reviews", methods=["GET", "POST"])
def business_reviews(business_id):
    return _handle_business_review(business_id)


@bp.route("/businesses/<pos_int:business_id>/reviews/me", methods=["PUT", "DELETE"])
def my_business_review(business_id):
    return _handle_business_review(business_id)


@bp.post("/ai/recommend")
def ai_recommend():
    body = read_body(required=True)
    user = current_user(required=False)
    key = f"user:{user['id']}" if user else f"ip:{request.remote_addr or '127.0.0.1'}"
    if not ai_requests.accept_request(key):
        raise ApiError(429, "Saatlik öneri sınırına ulaştın. Biraz sonra tekrar dene.")
    message = text(body, "message", "Mesaj", 500, required=True)
    latitude = number(body, "latitude", "Enlem", -90, 90, required=False)
    longitude = number(body, "longitude", "Boylam", -180, 180, required=False)
    if latitude is None or longitude is None:
        latitude = longitude = None
    history = body.get("history")
    preferences = None
    user_history = None
    if user and catalog.database_exists():
        with connect() as db:
            preferences = get_preferences(db, user["id"])
            user_history = feedback_api.recommendation_history(db, user["id"])
    strict = getattr(gemini, "require_ai", False) is True
    if strict and not gemini.enabled:
        raise ApiError(503, provider_info()["name"] + " bağlı değil. API anahtarı ayarını kontrol et.")
    from onersene_trip import respond
    plan = respond(message, history, latitude, longitude, gemini, user_history) if strict else None
    result = plan or recommend(
        message, latitude, longitude, gemini,
        history=history, preferences=preferences, user_history=user_history,
    )
    if strict and result.get("source") not in ("ai","catalog_ai"):
        if result["intro"].startswith("Nöbetçi eczane"):
            raise ApiError(422,result["intro"])
        raise ApiError(502, provider_info()["name"] + " geçerli bir yanıt üretmedi. Tekrar dene.")
    catalog.record([item["business"]["id"] for item in result["recommendations"]], "recommended")
    catalog.record_campaign(
        [c["id"] for item in result["recommendations"] for c in item.get("campaigns", [])],
        "recommended",
    )
    return json_response(result)


# ---------- saved campaigns routes ----------

def _ensure_notification_reads(db):
    db.execute(
        """CREATE TABLE IF NOT EXISTS notification_reads (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            item_key TEXT NOT NULL,
            read_at TEXT NOT NULL,
            PRIMARY KEY (user_id, item_key)
        )"""
    )


def _collect_notifications(db, user):
    _ensure_notification_reads(db)
    uid = user["id"]
    read_keys = {
        row[0]
        for row in db.execute("SELECT item_key FROM notification_reads WHERE user_id = ?", (uid,))
    }
    items = []
    today = campaign_reminders.today_tr()

    if user["role"] == "business":
        biz = db.execute("SELECT * FROM businesses WHERE owner_id = ?", (uid,)).fetchone()
        if biz:
            if biz["reviewed_at"] and biz["status"] in ("approved", "rejected"):
                approved = biz["status"] == "approved"
                key = f"verify:{biz['status']}:{biz['reviewed_at']}"
                items.append({
                    "key": key,
                    "kind": "verification",
                    "title": "Başvurun onaylandı" if approved else "Başvurun reddedildi",
                    "body": (
                        f"{biz['name']} doğrulandı ve keşif ekranında doğrulanmış rozetiyle görünüyor."
                        if approved
                        else (f"Red gerekçesi: {biz['status_note']}" if biz["status_note"] else "Bilgilerini güncelleyip tekrar gönderebilirsin.")
                    ),
                    "href": "/panel",
                    "createdAt": biz["reviewed_at"],
                })

            reviews = db.execute(
                """SELECT r.id, r.rating, r.comment, r.updated_at, u.display_name
                   FROM business_reviews AS r JOIN users AS u ON u.id = r.user_id
                   WHERE r.business_id = ? AND r.user_id != ?
                   ORDER BY r.updated_at DESC, r.id DESC LIMIT 10""",
                (biz["id"], uid),
            ).fetchall()
            for rev in reviews:
                snippet = f" — “{rev['comment'][:60]}”" if rev["comment"] else ""
                items.append({
                    "key": f"review:{rev['id']}:{rev['updated_at']}",
                    "kind": "review",
                    "title": "Yeni yorum geldi",
                    "body": f"{rev['display_name']} işletmene {rev['rating']}/5 puan verdi{snippet}",
                    "href": "/panel",
                    "createdAt": rev["updated_at"],
                })

            redemptions = db.execute(
                """SELECT r.id, r.title, r.discount, r.redeemed_at
                   FROM campaign_redemptions AS r JOIN campaigns AS c ON c.id = r.campaign_id
                   WHERE c.business_id = ? AND r.redeemed_at IS NOT NULL
                   ORDER BY r.redeemed_at DESC, r.id DESC LIMIT 10""",
                (biz["id"],),
            ).fetchall()
            for red in redemptions:
                items.append({
                    "key": f"coupon:{red['id']}",
                    "kind": "coupon",
                    "title": "Kupon kullanıldı",
                    "body": f"“{red['title']}” kampanyasından bir kupon kasada doğrulandı.",
                    "href": "/panel",
                    "createdAt": red["redeemed_at"],
                })

    if user["role"] != "business":
        if campaign_reminders.enabled(db, uid):
            for rem in campaign_reminders.pending(db, uid, today):
                if rem["ended"]:
                    title = "Kaydettiğin kupon sona erdi"
                elif rem["daysLeft"] == 0:
                    title = "Kaydettiğin kupon bugün bitiyor"
                elif rem["daysLeft"] == 1:
                    title = "Kaydettiğin kupon yarın bitiyor"
                else:
                    title = f"Kaydettiğin kupon {rem['daysLeft']} gün içinde bitiyor"
                items.append({
                    "key": f"reminder:{rem['id']}:{ 'ended' if rem['ended'] else today.isoformat() }",
                    "kind": "reminder",
                    "title": title,
                    "body": f"{rem['business']} · {rem['title']}",
                    "href": "/campaigns",
                    "createdAt": f"{today.isoformat()}T09:00:00+00:00",
                })

        replies = db.execute(
            """SELECT id, business_id, owner_reply, owner_replied_at
               FROM business_reviews
               WHERE user_id = ? AND owner_reply IS NOT NULL AND owner_replied_at IS NOT NULL
               ORDER BY owner_replied_at DESC, id DESC LIMIT 10""",
            (uid,),
        ).fetchall()
        biz_names = {b["id"]: b["name"] for b in catalog.all_businesses()}
        for rep in replies:
            bname = biz_names.get(rep["business_id"], "İşletme")
            items.append({
                "key": f"reply:{rep['id']}:{rep['owner_replied_at']}",
                "kind": "reply",
                "title": "Yorumuna yanıt geldi",
                "body": f"{bname}: “{rep['owner_reply'][:70]}”",
                "href": f"/business-detail?id={rep['business_id']}",
                "createdAt": rep["owner_replied_at"],
            })

    items.sort(key=lambda item: item["createdAt"] or "", reverse=True)
    items = items[:20]
    for item in items:
        item["unread"] = item["key"] not in read_keys
    unread_count = sum(1 for item in items if item["unread"])
    return {"unreadCount": unread_count, "items": items}


@bp.get("/me/notifications")
def list_my_notifications():
    user = current_user()
    with connect() as db:
        return json_response(_collect_notifications(db, user))


@bp.post("/me/notifications/read")
def mark_my_notifications_read():
    user = current_user()
    body = read_body(required=False) or {}
    requested_keys = body.get("keys")
    if requested_keys is not None and (
        not isinstance(requested_keys, list) or not all(isinstance(k, str) and len(k) <= 200 for k in requested_keys)
    ):
        raise ApiError(400, "Geçersiz bildirim anahtarları", "keys")
    now_ts = timestamp(utc_now())
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        current = _collect_notifications(db, user)
        valid_keys = {item["key"] for item in current["items"]}
        target_keys = valid_keys if requested_keys is None else (valid_keys & set(requested_keys))
        for key in target_keys:
            db.execute(
                """INSERT INTO notification_reads (user_id, item_key, read_at)
                   VALUES (?, ?, ?)
                   ON CONFLICT (user_id, item_key) DO UPDATE SET read_at = excluded.read_at""",
                (user["id"], key, now_ts),
            )
        return json_response(_collect_notifications(db, user))


@bp.route("/me/campaign-reminders", methods=["GET", "PUT"])
def saved_campaign_reminders():
    uid = current_user()["id"]
    body = read_body(required=True) if request.method == "PUT" else None
    return json_response(campaign_reminders.handle(uid, body))


@bp.get("/me/saved-campaigns")
def list_saved_campaigns():
    user_id = current_user()["id"]
    with connect() as db:
        active = {item["id"]: item for item in public_campaigns()}
        rows = db.execute(
            "SELECT campaign_id FROM saved_campaigns WHERE user_id = ? "
            "ORDER BY saved_at DESC, campaign_id",
            (user_id,),
        )
        items = [active[cid] for cid, in rows if cid in active]
    return json_response(items)


@bp.put("/me/saved-campaigns/<signed_int:campaign_id>")
def save_campaign(campaign_id):
    if read_body(required=False):
        raise ApiError(400, "Bu işlem istek gövdesi kabul etmiyor")
    user_id = current_user()["id"]
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if not any(c["id"] == campaign_id for c in catalog.active_campaigns()):
            raise ApiError(404, "Kampanya bulunamadı veya artık geçerli değil.")
        db.execute(
            "INSERT INTO saved_campaigns(user_id, campaign_id, saved_at) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id, campaign_id) DO NOTHING",
            (user_id, campaign_id, timestamp(utc_now())),
        )
    return empty_response(204)


@bp.delete("/me/saved-campaigns/<signed_int:campaign_id>")
def unsave_campaign(campaign_id):
    if read_body(required=False):
        raise ApiError(400, "Bu işlem istek gövdesi kabul etmiyor")
    user_id = current_user()["id"]
    with connect() as db:
        db.execute(
            "DELETE FROM saved_campaigns WHERE user_id = ? AND campaign_id = ?",
            (user_id, campaign_id),
        )
    return empty_response(204)


# ---------- owner routes ----------

@bp.get("/my/dashboard")
def my_dashboard():
    user = owner()
    with connect() as db:
        row = owned_business(db, user, required=False)
        payload = dashboard(db, row) if row else {"business": None}
    return json_response(payload)


@bp.route("/my/business", methods=["GET", "POST", "PUT"])
def my_business():
    method = request.method
    body = read_body(required=True) if method != "GET" else None
    user = owner()
    with connect() as db:
        if method != "GET":
            db.execute("BEGIN IMMEDIATE")
        row = owned_business(db, user, required=False)
        if method == "GET":
            payload = {"business": catalog.business_from_row(row, catalog.cover_photo_for(db, row["id"])) if row else None}
            return json_response(payload)
        fields = business_fields(body)
        if method == "POST":
            if row:
                raise ApiError(409, "Hesabına bağlı bir işletme zaten var")
            initial_status = "approved" if os.environ.get("ONERSENE_AUTO_APPROVE") == "1" else "draft"
            business_id = db.execute(
                f"""INSERT INTO businesses (owner_id, {", ".join(fields)}, status, created_at)
                    VALUES (?, {", ".join("?" for _ in fields)}, ?, ?)""",
                (user["id"], *fields.values(), initial_status, timestamp(utc_now())),
            ).lastrowid
            status = 201
        else:
            if not row:
                raise ApiError(404, "Önce işletme bilgilerini kaydet")
            business_id = row["id"]
            identity_changed = (
                row["status"] == "approved"
                and (fields["name"] != row["name"] or fields["address"] != row["address"])
            )
            if identity_changed and os.environ.get("ONERSENE_AUTO_APPROVE") != "1":
                db.execute(
                    f"UPDATE businesses SET {', '.join(f'{k} = ?' for k in fields)}, status = 'pending', submitted_at = ? WHERE id = ?",
                    (*fields.values(), timestamp(utc_now()), business_id),
                )
            else:
                db.execute(
                    f"UPDATE businesses SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?",
                    (*fields.values(), business_id),
                )
            status = 200
        saved = db.execute("SELECT * FROM businesses WHERE id = ?", (business_id,)).fetchone()
        return json_response({"business": catalog.business_from_row(saved, catalog.cover_photo_for(db, business_id))}, status)


@bp.post("/my/business/submit")
def submit_business_verification():
    body = read_body(required=True)
    user = owner()
    note = text(body, "note", "Doğrulama açıklaması", 500, required=True)
    now_ts = timestamp(utc_now())
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = owned_business(db, user)
        if row["status"] == "approved":
            raise ApiError(409, "İşletmen zaten doğrulanmış")
        if not (row["phone"] or "").strip():
            raise ApiError(400, "Doğrulama başvurusu için önce işletme telefonunu kaydet", "phone")
        db.execute(
            "UPDATE businesses SET status = 'pending', status_note = ?, submitted_at = ? WHERE id = ?",
            (note, now_ts, row["id"]),
        )
        updated = db.execute("SELECT * FROM businesses WHERE id = ?", (row["id"],)).fetchone()
        payload = {"business": catalog.business_from_row(updated, catalog.cover_photo_for(db, row["id"]))}
    return json_response(payload, 200)


@bp.get("/my/geocode")
def my_geocode():
    user = owner()
    raw = request.args.get("q", "").strip()
    if len(raw) < 3:
        raise ApiError(400, "Konum aramak için en az 3 karakterlik adres gir", "address")
    if len(raw) > 200:
        raise ApiError(400, "Adres en fazla 200 karakter olabilir", "address")
    if not geocode_requests.accept_request(f"user:{user['id']}"):
        raise ApiError(429, "Saatlik adres arama sınırına ulaştın. Haritaya tıklayarak konumu elle seçebilirsin.")
    try:
        result = geocoder.geocode_address(raw)
    except geocoder.GeocodeError:
        raise ApiError(503, "Adres arama servisi şu an yanıt vermiyor. Haritaya tıklayarak konumu elle seçebilirsin.") from None
    if not result:
        raise ApiError(404, "Bu adres haritada bulunamadı. Haritaya tıklayarak konumu elle seçebilirsin.")
    return json_response(result)


@bp.route("/my/campaigns", methods=["GET", "POST"])
def my_campaigns():
    return _my_items(request.method, "campaigns")


@bp.route("/my/campaigns/<pos_int:item_id>", methods=["PUT", "DELETE"])
def my_campaign_item(item_id):
    return _my_items(request.method, "campaigns", item_id)


@bp.post("/my/campaigns/<pos_int:item_id>/image")
def upload_campaign_image(item_id):
    raw = read_photo_bytes()
    user = owner()
    declared = request.mimetype
    if declared not in PHOTO_TYPES:
        raise ApiError(415, "Yalnızca JPEG, PNG veya WebP görsel yüklenebilir", "photo")
    detected = detect_image_mime(raw)
    if detected != declared:
        raise ApiError(400, "Geçersiz veya bozuk görsel dosyası", "photo")
    filename = f"{secrets.token_urlsafe(24)}{PHOTO_TYPES[detected]}"
    target_dir = uploads_dir()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        business_id = owned_business(db, user)["id"]
        row = db.execute(
            "SELECT id, image_filename FROM campaigns WHERE id = ? AND business_id = ?",
            (item_id, business_id),
        ).fetchone()
        if not row:
            raise ApiError(404, "Kayıt bulunamadı")
        old_filename = row["image_filename"]
        target_dir.mkdir(parents=True, exist_ok=True)
        file_path = target_dir / filename
        file_path.write_bytes(raw)
        try:
            db.execute("UPDATE campaigns SET image_filename = ? WHERE id = ?", (filename, item_id))
            updated = db.execute("SELECT * FROM campaigns WHERE id = ?", (item_id,)).fetchone()
        except Exception:
            file_path.unlink(missing_ok=True)
            raise
    if old_filename:
        (target_dir / old_filename).unlink(missing_ok=True)
    return json_response(catalog.campaign_from_row(updated), 200)


@bp.delete("/my/campaigns/<pos_int:item_id>/image")
def delete_campaign_image(item_id):
    user = owner()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        business_id = owned_business(db, user)["id"]
        row = db.execute(
            "SELECT id, image_filename FROM campaigns WHERE id = ? AND business_id = ?",
            (item_id, business_id),
        ).fetchone()
        if not row:
            raise ApiError(404, "Kayıt bulunamadı")
        old_filename = row["image_filename"]
        db.execute("UPDATE campaigns SET image_filename = NULL WHERE id = ?", (item_id,))
    if old_filename:
        (uploads_dir() / old_filename).unlink(missing_ok=True)
    return empty_response(204)


@bp.route("/my/menu", methods=["GET", "POST"])
def my_menu():
    return _my_items(request.method, "menu")


@bp.route("/my/menu/<pos_int:item_id>", methods=["PUT", "DELETE"])
def my_menu_item(item_id):
    return _my_items(request.method, "menu", item_id)


@bp.post("/my/menu/<pos_int:item_id>/image")
def upload_menu_image(item_id):
    raw = read_photo_bytes()
    user = owner()
    declared = request.mimetype
    if declared not in PHOTO_TYPES:
        raise ApiError(415, "Yalnızca JPEG, PNG veya WebP görsel yüklenebilir", "photo")
    detected = detect_image_mime(raw)
    if detected != declared:
        raise ApiError(400, "Geçersiz veya bozuk görsel dosyası", "photo")
    filename = f"{secrets.token_urlsafe(24)}{PHOTO_TYPES[detected]}"
    target_dir = uploads_dir()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        business_id = owned_business(db, user)["id"]
        row = db.execute(
            "SELECT id, image_filename FROM menu_items WHERE id = ? AND business_id = ?",
            (item_id, business_id),
        ).fetchone()
        if not row:
            raise ApiError(404, "Kayıt bulunamadı")
        old_filename = row["image_filename"]
        target_dir.mkdir(parents=True, exist_ok=True)
        file_path = target_dir / filename
        file_path.write_bytes(raw)
        try:
            db.execute("UPDATE menu_items SET image_filename = ? WHERE id = ?", (filename, item_id))
            updated = db.execute("SELECT * FROM menu_items WHERE id = ?", (item_id,)).fetchone()
        except Exception:
            file_path.unlink(missing_ok=True)
            raise
    if old_filename:
        (target_dir / old_filename).unlink(missing_ok=True)
    return json_response(catalog.menu_from_row(updated), 200)


@bp.delete("/my/menu/<pos_int:item_id>/image")
def delete_menu_image(item_id):
    user = owner()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        business_id = owned_business(db, user)["id"]
        row = db.execute(
            "SELECT id, image_filename FROM menu_items WHERE id = ? AND business_id = ?",
            (item_id, business_id),
        ).fetchone()
        if not row:
            raise ApiError(404, "Kayıt bulunamadı")
        old_filename = row["image_filename"]
        db.execute("UPDATE menu_items SET image_filename = NULL WHERE id = ?", (item_id,))
    if old_filename:
        (uploads_dir() / old_filename).unlink(missing_ok=True)
    return empty_response(204)


@bp.get("/my/photos")
def list_my_photos():
    user = owner()
    with connect() as db:
        business_id = owned_business(db, user)["id"]
        rows = db.execute(
            "SELECT * FROM business_photos WHERE business_id = ? ORDER BY is_cover DESC, id ASC",
            (business_id,),
        )
        items = [catalog.photo_from_row(row) for row in rows]
    return json_response(items)


@bp.post("/my/photos")
def upload_my_photo():
    raw = read_photo_bytes()
    user = owner()
    declared = request.mimetype
    if declared not in PHOTO_TYPES:
        raise ApiError(415, "Yalnızca JPEG, PNG veya WebP fotoğraf yüklenebilir", "photo")
    detected = detect_image_mime(raw)
    if detected != declared:
        raise ApiError(400, "Geçersiz veya bozuk görsel dosyası", "photo")
    make_cover = request.args.get("cover", "0") == "1"
    replace_cover = request.args.get("replaceCover", "0") == "1"
    ext = PHOTO_TYPES[detected]
    filename = f"{secrets.token_urlsafe(24)}{ext}"
    target_dir = uploads_dir()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        business_id = owned_business(db, user)["id"]
        existing = db.execute(
            "SELECT id, filename, is_cover FROM business_photos WHERE business_id = ? ORDER BY is_cover DESC, id ASC",
            (business_id,),
        ).fetchall()
        old_cover_filename = None
        if replace_cover and existing:
            old_cover = next((r for r in existing if r["is_cover"]), existing[0])
            old_cover_filename = old_cover["filename"]
            make_cover = True
        elif len(existing) >= MAX_PHOTOS_PER_BUSINESS:
            raise ApiError(400, f"En fazla {MAX_PHOTOS_PER_BUSINESS} fotoğraf yükleyebilirsin", "photo")
        if not existing:
            make_cover = True
        target_dir.mkdir(parents=True, exist_ok=True)
        file_path = target_dir / filename
        file_path.write_bytes(raw)
        try:
            if replace_cover and old_cover_filename:
                db.execute("DELETE FROM business_photos WHERE id = ?", (old_cover["id"],))
            if make_cover:
                db.execute("UPDATE business_photos SET is_cover = 0 WHERE business_id = ?", (business_id,))
            new_id = db.execute(
                """INSERT INTO business_photos (business_id, filename, mime_type, is_cover, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (business_id, filename, detected, 1 if make_cover else 0, timestamp(utc_now())),
            ).lastrowid
            row = db.execute("SELECT * FROM business_photos WHERE id = ?", (new_id,)).fetchone()
        except Exception:
            file_path.unlink(missing_ok=True)
            raise
    if old_cover_filename:
        (target_dir / old_cover_filename).unlink(missing_ok=True)
    return json_response(catalog.photo_from_row(row), 201)


@bp.put("/my/photos/<pos_int:photo_id>")
def promote_my_photo(photo_id):
    body = read_body(required=True)
    user = owner()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        business_id = owned_business(db, user)["id"]
        row = db.execute(
            "SELECT * FROM business_photos WHERE id = ? AND business_id = ?",
            (photo_id, business_id),
        ).fetchone()
        if not row:
            raise ApiError(404, "Fotoğraf bulunamadı")
        if body.get("isCover") is not True:
            raise ApiError(400, "Geçersiz fotoğraf güncellemesi", "isCover")
        db.execute("UPDATE business_photos SET is_cover = 0 WHERE business_id = ?", (business_id,))
        db.execute("UPDATE business_photos SET is_cover = 1 WHERE id = ?", (photo_id,))
        updated = db.execute("SELECT * FROM business_photos WHERE id = ?", (photo_id,)).fetchone()
    return json_response(catalog.photo_from_row(updated))


@bp.delete("/my/photos/<pos_int:photo_id>")
def delete_my_photo(photo_id):
    user = owner()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        business_id = owned_business(db, user)["id"]
        row = db.execute(
            "SELECT * FROM business_photos WHERE id = ? AND business_id = ?",
            (photo_id, business_id),
        ).fetchone()
        if not row:
            raise ApiError(404, "Fotoğraf bulunamadı")
        filename = row["filename"]
        was_cover = bool(row["is_cover"])
        db.execute("DELETE FROM business_photos WHERE id = ?", (photo_id,))
        if was_cover:
            next_row = db.execute(
                "SELECT id FROM business_photos WHERE business_id = ? ORDER BY id ASC LIMIT 1",
                (business_id,),
            ).fetchone()
            if next_row:
                db.execute("UPDATE business_photos SET is_cover = 1 WHERE id = ?", (next_row["id"],))
    (uploads_dir() / filename).unlink(missing_ok=True)
    return empty_response(204)


@bp.put("/my/reviews/<pos_int:review_id>/reply")
def put_owner_review_reply(review_id):
    user = owner()
    if not review_requests.accept_request(f"reply:{user['id']}"):
        raise ApiError(429, "Çok fazla yanıt isteği gönderdiniz, lütfen biraz bekleyin.")
    body = read_body()
    raw = body.get("reply")
    if not isinstance(raw, str):
        raise ApiError(400, "Yanıt metni gerekli.", "reply")
    reply = raw.strip()
    if not reply:
        raise ApiError(400, "Yanıt boş olamaz.", "reply")
    if len(reply) > 500:
        raise ApiError(400, "Yanıt en fazla 500 karakter olabilir.", "reply")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        business_id = owned_business(db, user)["id"]
        existing = db.execute(
            "SELECT id FROM business_reviews WHERE id = ? AND business_id = ?",
            (review_id, business_id),
        ).fetchone()
        if not existing:
            raise ApiError(404, "Yorum bulunamadı")
        now = timestamp(utc_now())
        db.execute(
            "UPDATE business_reviews SET owner_reply = ?, owner_replied_at = ? WHERE id = ?",
            (reply, now, review_id),
        )
        row = db.execute(
            """SELECT r.*, u.display_name FROM business_reviews AS r
               JOIN users AS u ON u.id = r.user_id
               WHERE r.id = ?""",
            (review_id,),
        ).fetchone()
    return json_response(catalog.review_from_row(row), 200)


@bp.delete("/my/reviews/<pos_int:review_id>/reply")
def delete_owner_review_reply(review_id):
    user = owner()
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        business_id = owned_business(db, user)["id"]
        existing = db.execute(
            "SELECT id FROM business_reviews WHERE id = ? AND business_id = ?",
            (review_id, business_id),
        ).fetchone()
        if not existing:
            raise ApiError(404, "Yorum bulunamadı")
        db.execute(
            "UPDATE business_reviews SET owner_reply = NULL, owner_replied_at = NULL WHERE id = ?",
            (review_id,),
        )
    return empty_response(204)
