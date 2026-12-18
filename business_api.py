"""HTTP routes for business owners, public campaigns and AI recommendations."""

import json
import os
import re
import secrets
import traceback
from datetime import date

import auth
import catalog
import google_auth
from account_api import ApiError, NO_SESSION, read_body, send
from recommend import ClaudeRecommender, recommend
from storage import connect, timestamp, uploads_dir, utc_now

EXTRAS = re.compile(r"/api/businesses/([1-9][0-9]{0,18})/extras")
SAVED_CAMPAIGN = re.compile(r"/api/me/saved-campaigns/(-?[1-9][0-9]{0,17})")
MY_ITEM = re.compile(r"/api/my/(campaigns|menu)/([1-9][0-9]{0,18})")
MY_PHOTO = re.compile(r"/api/my/photos/([1-9][0-9]{0,18})")
MAX_PHOTO_BYTES = 2 * 1024 * 1024
MAX_PHOTOS_PER_BUSINESS = 5
PHOTO_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
claude = ClaudeRecommender()
ai_requests = auth.RateLimit(int(os.environ.get("AI_REQUESTS_PER_HOUR", "30")), 3600)

ROUTES = {
    ("GET", "/api/me/campaign-reminders"), ("PUT", "/api/me/campaign-reminders"),
    ("GET", "/api/me/saved-campaigns"),
    ("GET", "/api/config"), ("GET", "/api/amenities"), ("GET", "/api/campaigns"),
    ("GET", "/api/my/dashboard"), ("GET", "/api/my/business"), ("POST", "/api/my/business"),
    ("PUT", "/api/my/business"), ("GET", "/api/my/campaigns"), ("POST", "/api/my/campaigns"),
    ("GET", "/api/my/menu"), ("POST", "/api/my/menu"), ("POST", "/api/ai/recommend"),
    ("GET", "/api/my/photos"), ("POST", "/api/my/photos"),
}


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
        "opening_hours": text(body, "openingHours", "Çalışma saatleri", 100),
        "latitude": number(body, "latitude", "Enlem", -90, 90),
        "longitude": number(body, "longitude", "Boylam", -180, 180),
        "amenities": json.dumps(list(dict.fromkeys(amenities))),
    }


def campaign_fields(body):
    starts_on = day(body, "startsOn", "Başlangıç tarihi") or date.today().isoformat()
    ends_on = day(body, "endsOn", "Bitiş tarihi")
    if ends_on and ends_on < starts_on:
        raise ApiError(400, "Bitiş tarihi başlangıçtan önce olamaz", "endsOn")
    return {
        "title": text(body, "title", "Kampanya başlığı", 80, required=True),
        "description": text(body, "description", "Açıklama", 500),
        "discount_text": text(body, "discountText", "İndirim etiketi", 30),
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
    }


TABLES = {
    "campaigns": ("campaigns", campaign_fields, catalog.campaign_from_row, "starts_on DESC, id DESC"),
    "menu": ("menu_items", menu_fields, catalog.menu_from_row, "section, id"),
}


# ---------- public routes ----------

def public_campaigns():
    businesses = {item["id"]: item for item in catalog.all_businesses()}
    result = []
    for campaign in catalog.active_campaigns():
        business = businesses.get(campaign["businessId"])
        if business:
            summary = ("id", "name", "categoryId", "categoryName", "address", "latitude", "longitude")
            result.append({**campaign, "business": {key: business[key] for key in summary}})
    return result


def extras(handler, business_id, query):
    business = catalog.get_business(business_id)
    if not business:
        raise ApiError(404, "İşletme bulunamadı")
    if catalog.is_owned(business_id) and query.get("track", ["1"])[0] != "0":
        user = current_user(handler, required=False)
        owner = None
        with connect() as db:
            row = db.execute("SELECT owner_id FROM businesses WHERE id = ?", (business_id,)).fetchone()
            owner = row["owner_id"] if row else None
        if not user or user["id"] != owner:
            catalog.record([business_id], "view")
    return {
        "amenities": business.get("amenities", []),
        "amenityLabels": catalog.amenity_labels(business.get("amenities", [])),
        "phone": business.get("phone", ""),
        "openingHours": business.get("openingHours", ""),
        "campaigns": catalog.active_campaigns(business_id),
        "menu": catalog.menu_for(business_id),
        "photos": catalog.photos_for(business_id),
    }


def ai_recommend(handler):
    body = read_body(handler, required=True)
    user = current_user(handler, required=False)
    key = f"user:{user['id']}" if user else f"ip:{handler.client_address[0]}"
    if not ai_requests.accept_request(key):
        raise ApiError(429, "Saatlik öneri sınırına ulaştın. Biraz sonra tekrar dene.")
    message = text(body, "message", "Mesaj", 500, required=True)
    latitude = number(body, "latitude", "Enlem", -90, 90, required=False)
    longitude = number(body, "longitude", "Boylam", -180, 180, required=False)
    if latitude is None or longitude is None:
        latitude = longitude = None
    result = recommend(message, latitude, longitude, claude)
    catalog.record([item["business"]["id"] for item in result["recommendations"]], "recommended")
    return result


# ---------- owner routes ----------

def current_user(handler, required=True):
    token = auth.read_token(handler.headers)
    user = None
    if token and catalog.database_exists():
        with connect() as db:
            user = auth.session_user(db, token)
    if not user and required:
        raise ApiError(401, NO_SESSION)
    return user


def owner(handler):
    user = current_user(handler)
    if user["role"] != "business":
        raise ApiError(403, "Bu işlem yalnızca işletme hesapları içindir")
    return user


def owned_business(db, user, required=True):
    row = db.execute("SELECT * FROM businesses WHERE owner_id = ?", (user["id"],)).fetchone()
    if not row and required:
        raise ApiError(404, "Önce işletme bilgilerini kaydet")
    return row


def dashboard(db, row):
    business = catalog.business_from_row(row, catalog.cover_photo_for(db, row["id"]))
    today = date.today()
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
        "checklist": [{"key": k, "label": label, "done": done, "href": href} for k, label, done, href in checklist],
    }


def my_business(handler, method):
    # Read the body first so an early 401/403 never leaves unread bytes on the socket.
    body = read_body(handler, required=True) if method != "GET" else None
    user = owner(handler)
    with connect() as db:
        if method != "GET":
            db.execute("BEGIN IMMEDIATE")
        row = owned_business(db, user, required=False)
        if method == "GET":
            return 200, {"business": catalog.business_from_row(row, catalog.cover_photo_for(db, row["id"])) if row else None}
        fields = business_fields(body)
        if method == "POST":
            if row:
                raise ApiError(409, "Hesabına bağlı bir işletme zaten var")
            business_id = db.execute(
                f"""INSERT INTO businesses (owner_id, {", ".join(fields)}, created_at)
                    VALUES (?, {", ".join("?" for _ in fields)}, ?)""",
                (user["id"], *fields.values(), timestamp(utc_now())),
            ).lastrowid
            status = 201
        else:
            if not row:
                raise ApiError(404, "Önce işletme bilgilerini kaydet")
            business_id = row["id"]
            db.execute(f"UPDATE businesses SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?",
                       (*fields.values(), business_id))
            status = 200
        saved = db.execute("SELECT * FROM businesses WHERE id = ?", (business_id,)).fetchone()
        return status, {"business": catalog.business_from_row(saved, catalog.cover_photo_for(db, business_id))}


def detect_image_mime(raw):
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return None


def read_photo_bytes(handler):
    length_text = handler.headers.get("Content-Length", "0")
    if not re.fullmatch(r"[0-9]+", length_text):
        raise ApiError(400, "Geçersiz istek uzunluğu", "photo")
    length = int(length_text)
    if length == 0:
        raise ApiError(400, "Fotoğraf dosyası boş olamaz", "photo")
    if length > MAX_PHOTO_BYTES:
        raise ApiError(413, "Fotoğraf en fazla 2 MB olabilir", "photo")
    return handler.rfile.read(length)


def my_photos(handler, method, query, photo_id=None):
    raw = read_photo_bytes(handler) if method == "POST" else None
    body = read_body(handler, required=True) if method == "PUT" else None
    user = owner(handler)
    if method == "POST":
        declared = handler.headers.get_content_type()
        if declared not in PHOTO_TYPES:
            raise ApiError(415, "Yalnızca JPEG, PNG veya WebP fotoğraf yüklenebilir", "photo")
        detected = detect_image_mime(raw)
        if detected != declared:
            raise ApiError(400, "Geçersiz veya bozuk görsel dosyası", "photo")
        make_cover = (query.get("cover") or ["0"])[0] == "1"
        replace_cover = (query.get("replaceCover") or ["0"])[0] == "1"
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
        return 201, catalog.photo_from_row(row)

    with connect() as db:
        if method != "GET":
            db.execute("BEGIN IMMEDIATE")
        business_id = owned_business(db, user)["id"]
        if method == "GET":
            rows = db.execute(
                "SELECT * FROM business_photos WHERE business_id = ? ORDER BY is_cover DESC, id ASC",
                (business_id,),
            )
            return 200, [catalog.photo_from_row(row) for row in rows]
        row = db.execute(
            "SELECT * FROM business_photos WHERE id = ? AND business_id = ?",
            (photo_id, business_id),
        ).fetchone()
        if not row:
            raise ApiError(404, "Fotoğraf bulunamadı")
        if method == "PUT":
            if body.get("isCover") is not True:
                raise ApiError(400, "Geçersiz fotoğraf güncellemesi", "isCover")
            db.execute("UPDATE business_photos SET is_cover = 0 WHERE business_id = ?", (business_id,))
            db.execute("UPDATE business_photos SET is_cover = 1 WHERE id = ?", (photo_id,))
            updated = db.execute("SELECT * FROM business_photos WHERE id = ?", (photo_id,)).fetchone()
            return 200, catalog.photo_from_row(updated)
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
    return 204, None


def my_items(handler, method, resource, item_id=None):
    body = read_body(handler, required=True) if method in ("POST", "PUT") else None
    user = owner(handler)
    table, fields_for, to_dict, order = TABLES[resource]
    with connect() as db:
        if method != "GET":
            db.execute("BEGIN IMMEDIATE")
        business_id = owned_business(db, user)["id"]
        if item_id is None and method == "GET":
            rows = db.execute(f"SELECT * FROM {table} WHERE business_id = ? ORDER BY {order}", (business_id,))
            return 200, [to_dict(row) for row in rows]
        if item_id is None:
            fields = fields_for(body)
            if table == "campaigns":
                fields["created_at"] = timestamp(utc_now())
            new_id = db.execute(
                f"INSERT INTO {table} (business_id, {', '.join(fields)}) VALUES (?, {', '.join('?' for _ in fields)})",
                (business_id, *fields.values()),
            ).lastrowid
            return 201, to_dict(db.execute(f"SELECT * FROM {table} WHERE id = ?", (new_id,)).fetchone())
        if not db.execute(f"SELECT 1 FROM {table} WHERE id = ? AND business_id = ?", (item_id, business_id)).fetchone():
            raise ApiError(404, "Kayıt bulunamadı")
        if method == "DELETE":
            db.execute(f"DELETE FROM {table} WHERE id = ?", (item_id,))
            return 204, None
        fields = fields_for(body)
        db.execute(f"UPDATE {table} SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), item_id))
        return 200, to_dict(db.execute(f"SELECT * FROM {table} WHERE id = ?", (item_id,)).fetchone())


def my_dashboard(handler):
    user = owner(handler)
    with connect() as db:
        row = owned_business(db, user, required=False)
        return 200, dashboard(db, row) if row else {"business": None}


# ---------- dispatch ----------

def saved_campaigns(handler, method, campaign_id=None):
    if method != "GET" and read_body(handler, required=False):
        raise ApiError(400, "Bu işlem istek gövdesi kabul etmiyor")
    user_id = current_user(handler)["id"]
    with connect() as db:
        if method == "GET":
            active = {item["id"]: item for item in public_campaigns()}
            rows = db.execute(
                "SELECT campaign_id FROM saved_campaigns WHERE user_id = ? "
                "ORDER BY saved_at DESC, campaign_id", (user_id,))
            return 200, [active[cid] for cid, in rows if cid in active]
        if method == "DELETE":
            db.execute("DELETE FROM saved_campaigns WHERE user_id = ? AND campaign_id = ?",
                       (user_id, campaign_id))
            return 204, None

        db.execute("BEGIN IMMEDIATE")
        if not any(c["id"] == campaign_id for c in catalog.active_campaigns()):
            raise ApiError(404, "Kampanya bulunamadı veya artık geçerli değil.")
        db.execute("INSERT INTO saved_campaigns(user_id, campaign_id, saved_at) VALUES (?, ?, ?) "
                   "ON CONFLICT(user_id, campaign_id) DO NOTHING",
                   (user_id, campaign_id, timestamp(utc_now())))
        return 204, None


def respond(handler, method, path, query):
    if path == "/api/me/campaign-reminders":
        import campaign_reminders
        return campaign_reminders.handle(handler, method, current_user(handler)["id"])
    if path == "/api/me/saved-campaigns":
        return saved_campaigns(handler, method)
    saved = SAVED_CAMPAIGN.fullmatch(path)
    if saved:
        return saved_campaigns(handler, method, int(saved[1]))
    if method == "GET" and path == "/api/config":
        return 200, {"googleClientId": google_auth.client_id() or None, "aiEnabled": claude.enabled}
    if method == "GET" and path == "/api/amenities":
        return 200, [{"key": key, "label": label} for key, label in catalog.AMENITIES.items()]
    if method == "GET" and path == "/api/campaigns":
        return 200, public_campaigns()
    extras_match = EXTRAS.fullmatch(path)
    if extras_match:
        return 200, extras(handler, int(extras_match[1]), query)
    if path == "/api/ai/recommend":
        return 200, ai_recommend(handler)
    if path == "/api/my/dashboard":
        return my_dashboard(handler)
    if path == "/api/my/business":
        return my_business(handler, method)
    if path in ("/api/my/campaigns", "/api/my/menu"):
        return my_items(handler, method, path.rsplit("/", 1)[1])
    if path == "/api/my/photos":
        return my_photos(handler, method, query)
    photo = MY_PHOTO.fullmatch(path)
    if photo:
        return my_photos(handler, method, query, int(photo[1]))
    item = MY_ITEM.fullmatch(path)
    return my_items(handler, method, item[1], int(item[2]))


def dispatch(handler, path, query):
    method = handler.command
    item = (MY_ITEM.fullmatch(path) or MY_PHOTO.fullmatch(path) or SAVED_CAMPAIGN.fullmatch(path)) if method in ("PUT", "DELETE") else None
    extras_route = method == "GET" and EXTRAS.fullmatch(path)
    if (method, path) not in ROUTES and not item and not extras_route:
        return False
    try:
        if method != "GET" and handler.headers.get("X-Onersene-Request") != "1":
            if path != "/api/my/photos":
                read_body(handler, required=False)
            raise ApiError(403, "İstek doğrulanamadı")
        status, body = respond(handler, method, path, query)
        send(handler, status, body)
    except ApiError as error:
        send(handler, error.status, error.body)
    except Exception:
        traceback.print_exc()
        send(handler, 500, {"message": "Beklenmeyen bir sunucu hatası oluştu"})
    return True
