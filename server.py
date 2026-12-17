"""Önersene web server: static frontend + JSON API backed by SQLite."""

import json
import logging
import os
import re
import threading
import time
import unicodedata
from collections import defaultdict, deque
from datetime import date
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from backend import auth, db
from backend.recommend import ClaudeRecommender, recommend

ROOT = Path(__file__).resolve().parent
log = logging.getLogger("onersene")

MAX_BODY = 64 * 1024
PUBLIC_FILES = {
    "/discovery.js", "/style.css", "/app.css", "/index.html",
    "/brand-logo-light.png", "/brand-logo-dark.png",
}
SPA_ROUTES = {
    "/", "/auth", "/categories", "/campaigns", "/business-detail", "/profile",
    "/ai-chat", "/panel", "/panel/edit", "/panel/campaigns", "/panel/menu",
}
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".png": "image/png"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ApiError(Exception):
    def __init__(self, status, message, field=None):
        super().__init__(message)
        self.status, self.message, self.field = status, message, field


class RateLimiter:
    def __init__(self, limit, window_seconds):
        self.limit, self.window = limit, window_seconds
        self.hits = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, key):
        now = time.monotonic()
        with self.lock:
            hits = self.hits[key]
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True


class App:
    """Shared server state: database path, Google verifier, Claude client, limits."""

    def __init__(self, db_path, google_client_id=None, google_verifier=None, claude=None, secure_cookies=False):
        self.db_path = str(db_path)
        db.init_db(self.db_path)
        self.google_client_id = google_client_id or ""
        self.google_verifier = google_verifier or auth.make_google_verifier(self.google_client_id)
        self.claude = claude if claude is not None else ClaudeRecommender()
        self.secure_cookies = secure_cookies
        self.auth_limiter = RateLimiter(20, 60)
        self.ai_limiter = RateLimiter(int(os.environ.get("AI_REQUESTS_PER_HOUR", "30")), 3600)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, app):
        super().__init__(address, Handler)
        self.app = app


def search_text(value):
    folded = unicodedata.normalize("NFKD", value.casefold().replace("ı", "i"))
    return "".join(char for char in folded if not unicodedata.combining(char))


# ---------- input validation ----------

def text_field(body, name, label, max_length, required=False):
    value = body.get(name, "")
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ApiError(400, f"{label} metin olmalı", name)
    value = value.strip()
    if required and not value:
        raise ApiError(400, f"{label} gerekli", name)
    if len(value) > max_length:
        raise ApiError(400, f"{label} en fazla {max_length} karakter olabilir", name)
    return value


def number_field(body, name, label, minimum, maximum, required=True):
    value = body.get(name)
    if value in (None, ""):
        if required:
            raise ApiError(400, f"{label} gerekli", name)
        return None
    if isinstance(value, bool):
        raise ApiError(400, f"{label} sayı olmalı", name)
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ApiError(400, f"{label} sayı olmalı", name) from None
    if not (minimum <= number <= maximum):
        raise ApiError(400, f"{label} {minimum} ile {maximum} arasında olmalı", name)
    return number


def date_field(body, name, label, required):
    value = body.get(name)
    if value in (None, ""):
        if required:
            raise ApiError(400, f"{label} gerekli", name)
        return None
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise ApiError(400, f"{label} YYYY-AA-GG biçiminde olmalı", name) from None


def business_fields(conn, body):
    category_id = body.get("categoryId")
    try:
        category_id = int(category_id)
    except (TypeError, ValueError):
        raise ApiError(400, "Kategori seçin", "categoryId") from None
    if not conn.execute("SELECT 1 FROM categories WHERE id = ?", (category_id,)).fetchone():
        raise ApiError(400, "Geçersiz kategori", "categoryId")
    amenities = body.get("amenities") or []
    if not isinstance(amenities, list) or any(key not in db.AMENITIES for key in amenities):
        raise ApiError(400, "Geçersiz fiziki özellik", "amenities")
    return {
        "name": text_field(body, "name", "İşletme adı", 80, required=True),
        "category_id": category_id,
        "description": text_field(body, "description", "Açıklama", 500),
        "address": text_field(body, "address", "Adres", 200, required=True),
        "phone": text_field(body, "phone", "Telefon", 30),
        "opening_hours": text_field(body, "openingHours", "Çalışma saatleri", 100),
        "latitude": number_field(body, "latitude", "Enlem", -90, 90),
        "longitude": number_field(body, "longitude", "Boylam", -180, 180),
        "amenities": json.dumps(list(dict.fromkeys(amenities))),
    }


def campaign_fields(body):
    starts_on = date_field(body, "startsOn", "Başlangıç tarihi", required=False) or date.today().isoformat()
    ends_on = date_field(body, "endsOn", "Bitiş tarihi", required=False)
    if ends_on and ends_on < starts_on:
        raise ApiError(400, "Bitiş tarihi başlangıçtan önce olamaz", "endsOn")
    return {
        "title": text_field(body, "title", "Kampanya başlığı", 80, required=True),
        "description": text_field(body, "description", "Açıklama", 500),
        "discount_text": text_field(body, "discountText", "İndirim etiketi", 30),
        "starts_on": starts_on,
        "ends_on": ends_on,
        "is_active": 0 if body.get("isActive") is False else 1,
    }


def menu_fields(body):
    return {
        "section": text_field(body, "section", "Menü bölümü", 50, required=True),
        "name": text_field(body, "name", "Ürün adı", 80, required=True),
        "description": text_field(body, "description", "Açıklama", 200),
        "price": number_field(body, "price", "Fiyat", 0, 100000),
    }


# ---------- HTTP handler ----------

class Handler(BaseHTTPRequestHandler):
    server_version = "Onersene/1.0"

    @property
    def app(self):
        return self.server.app

    def log_message(self, format, *args):
        log.info("%s - %s", self.address_string(), format % args)

    def send_json(self, status, value, cookies=()):
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for cookie in cookies:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    # cookies and session
    def session_token(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except Exception:
            return None
        morsel = cookie.get(auth.SESSION_COOKIE)
        return morsel.value if morsel else None

    def session_cookie(self, token, max_age=auth.SESSION_DAYS * 86400):
        parts = [f"{auth.SESSION_COOKIE}={token}", "Path=/", "HttpOnly", "SameSite=Lax", f"Max-Age={max_age}"]
        if self.app.secure_cookies:
            parts.append("Secure")
        return "; ".join(parts)

    def client_key(self):
        return self.client_address[0]

    def read_json(self):
        content_type = self.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if content_type != "application/json":
            raise ApiError(415, "İstek JSON olmalı")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ApiError(400, "Geçersiz istek") from None
        if length > MAX_BODY:
            raise ApiError(413, "İstek çok büyük")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ApiError(400, "Geçersiz JSON") from None
        if not isinstance(body, dict):
            raise ApiError(400, "Geçersiz JSON")
        return body

    def check_origin(self):
        """Reject cross-site writes. JSON-only bodies already force a CORS preflight; this is a second check."""
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).netloc != self.headers.get("Host"):
            raise ApiError(403, "Bu kaynaktan gelen isteğe izin verilmiyor")

    # dispatch
    def handle_api(self, method):
        parsed = urlparse(self.path)
        conn = db.connect(self.app.db_path)
        try:
            if method != "GET":
                self.check_origin()
            user = auth.session_user(conn, self.session_token())
            result = route_api(self, conn, method, parsed.path, parse_qs(parsed.query), user)
            conn.commit()
            status, value, cookies = result if len(result) == 3 else (*result, ())
            self.send_json(status, value, cookies)
        except ApiError as error:
            conn.rollback()
            payload = {"message": error.message}
            if error.field:
                payload["field"] = error.field
            self.send_json(error.status, payload)
        except Exception:
            conn.rollback()
            log.exception("API hatası: %s %s", method, parsed.path)
            self.send_json(500, {"message": "Sunucu hatası. Lütfen tekrar deneyin."})
        finally:
            conn.close()

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/api/"):
            return self.handle_api("GET")
        if path in PUBLIC_FILES:
            file_path = ROOT / path.lstrip("/")
        elif path in SPA_ROUTES:
            file_path = ROOT / "index.html"
        else:
            return self.send_json(404, {"message": "Dosya bulunamadı"})
        try:
            body = file_path.read_bytes()
        except FileNotFoundError:
            return self.send_json(404, {"message": "Dosya bulunamadı"})
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES[file_path.suffix])
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self._write("POST")

    def do_PUT(self):
        self._write("PUT")

    def do_DELETE(self):
        self._write("DELETE")

    def _write(self, method):
        if not urlparse(self.path).path.startswith("/api/"):
            return self.send_json(405, {"message": "İzin verilmeyen yöntem"})
        self.handle_api(method)


# ---------- API routes ----------

def require_user(user):
    if not user:
        raise ApiError(401, "Bu işlem için giriş yapın")
    return user


def require_business_owner(user):
    require_user(user)
    if user["role"] != "business":
        raise ApiError(403, "Bu işlem yalnızca işletme hesapları içindir")
    return user


def owned_business_id(conn, user, required=True):
    row = conn.execute("SELECT id FROM businesses WHERE owner_id = ?", (user["id"],)).fetchone()
    if not row and required:
        raise ApiError(404, "Önce işletme bilgilerinizi kaydedin")
    return row["id"] if row else None


def me_payload(conn, user):
    business_id = owned_business_id(conn, user, required=False) if user["role"] == "business" else None
    return auth.user_dict(user, business_id)


def login_response(handler, conn, user_id, status=200):
    token = auth.create_session(conn, user_id)
    user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return status, {"user": me_payload(conn, user)}, [handler.session_cookie(token)]


def parse_role(body):
    role = body.get("role", "user")
    if role not in ("user", "business"):
        raise ApiError(400, "Geçersiz hesap türü", "role")
    return role


def route_api(handler, conn, method, path, query, user):
    app = handler.app
    parts = [part for part in path.split("/") if part][1:]  # drop "api"
    key = (method, "/".join(parts))

    # ----- public data -----
    if key == ("GET", "config"):
        return 200, {"googleClientId": app.google_client_id or None, "aiEnabled": app.claude.enabled}
    if key == ("GET", "categories"):
        rows = conn.execute("SELECT * FROM categories ORDER BY id").fetchall()
        return 200, [{"id": r["id"], "name": r["name"], "mapIcon": r["map_icon"], "image": r["image"]} for r in rows]
    if key == ("GET", "amenities"):
        return 200, [{"key": k, "label": v} for k, v in db.AMENITIES.items()]
    if key in (("GET", "businesses"), ("GET", "businesses/search")):
        items = db.list_businesses(conn)
        category_id = query.get("categoryId", [None])[0]
        if category_id:
            items = [b for b in items if str(b["categoryId"]) == category_id]
        if query.get("withCampaign", [""])[0] in ("1", "true"):
            items = [b for b in items if b["activeCampaignCount"]]
        term = search_text((query.get("q") or query.get("search") or [""])[0].strip())
        if term:
            items = [b for b in items if term in search_text(b["name"] + " " + b["categoryName"] + " " + b["address"])]
        if path.endswith("/search"):
            try:
                page = max(1, int(query.get("page", [1])[0]))
                size = min(100, max(1, int(query.get("pageSize", [12])[0])))
            except ValueError:
                raise ApiError(400, "Geçersiz sayfalama") from None
            start = (page - 1) * size
            return 200, {"items": items[start:start + size], "total": len(items)}
        return 200, items
    if method == "GET" and len(parts) == 2 and parts[0] == "businesses" and parts[1].isdigit():
        business = db.get_business(conn, int(parts[1]))
        if not business:
            raise ApiError(404, "İşletme bulunamadı")
        business["campaigns"] = db.active_campaigns(conn, business["id"])
        business["menu"] = db.menu_for(conn, business["id"])
        owner = conn.execute("SELECT owner_id FROM businesses WHERE id = ?", (business["id"],)).fetchone()["owner_id"]
        if not (user and owner == user["id"]) and query.get("track", ["1"])[0] != "0":
            db.count_event(conn, business["id"], "view")
        return 200, business
    if key == ("GET", "campaigns"):
        businesses = {b["id"]: b for b in db.list_businesses(conn)}
        campaigns = db.active_campaigns(conn)
        for campaign in campaigns:
            business = businesses[campaign["businessId"]]
            campaign["business"] = {k: business[k] for k in ("id", "name", "categoryId", "categoryName", "address", "latitude", "longitude")}
        return 200, campaigns

    # ----- accounts -----
    if key == ("GET", "auth/me"):
        return 200, {"user": me_payload(conn, require_user(user))}
    if key in (("POST", "auth/register"), ("POST", "auth/login"), ("POST", "auth/google")):
        if not app.auth_limiter.allow(handler.client_key()):
            raise ApiError(429, "Çok fazla deneme. Bir dakika sonra tekrar deneyin.")
    if key == ("POST", "auth/register"):
        body = handler.read_json()
        email = text_field(body, "email", "E-posta", 254, required=True).lower()
        if not EMAIL_RE.match(email):
            raise ApiError(400, "Geçerli bir e-posta girin", "email")
        name = text_field(body, "name", "Ad", 80, required=True)
        password = body.get("password")
        if not isinstance(password, str) or len(password) < 8:
            raise ApiError(400, "Şifre en az 8 karakter olmalı", "password")
        if len(password) > 200:
            raise ApiError(400, "Şifre çok uzun", "password")
        role = parse_role(body)
        if conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            raise ApiError(409, "Bu e-posta ile kayıtlı bir hesap var", "email")
        cursor = conn.execute(
            "INSERT INTO users (email, name, password_hash, role) VALUES (?, ?, ?, ?)",
            (email, name, auth.hash_password(password), role),
        )
        return login_response(handler, conn, cursor.lastrowid, 201)
    if key == ("POST", "auth/login"):
        body = handler.read_json()
        email = str(body.get("email") or "").strip().lower()
        password = body.get("password")
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not row or not isinstance(password, str) or not auth.verify_password(password, row["password_hash"]):
            raise ApiError(401, "E-posta veya şifre hatalı")
        return login_response(handler, conn, row["id"])
    if key == ("POST", "auth/google"):
        body = handler.read_json()
        credential = body.get("credential")
        if not isinstance(credential, str) or not credential:
            raise ApiError(400, "Google oturumu eksik")
        try:
            claims = app.google_verifier(credential)
        except auth.GoogleTokenError as error:
            raise ApiError(401, str(error)) from None
        row = conn.execute("SELECT * FROM users WHERE google_sub = ?", (claims["sub"],)).fetchone()
        if not row:
            row = conn.execute("SELECT * FROM users WHERE email = ?", (claims["email"].lower(),)).fetchone()
            if row and row["google_sub"]:
                raise ApiError(409, "Bu e-posta başka bir Google hesabına bağlı")
            if row:
                conn.execute("UPDATE users SET google_sub = ? WHERE id = ?", (claims["sub"], row["id"]))
            else:
                cursor = conn.execute(
                    "INSERT INTO users (email, name, google_sub, role) VALUES (?, ?, ?, ?)",
                    (claims["email"].lower(), claims["name"][:80], claims["sub"], parse_role(body)),
                )
                return login_response(handler, conn, cursor.lastrowid, 201)
        return login_response(handler, conn, row["id"])
    if key == ("POST", "auth/logout"):
        auth.delete_session(conn, handler.session_token())
        return 200, {"ok": True}, [handler.session_cookie("", max_age=0)]
    if key == ("PUT", "auth/profile"):
        require_user(user)
        body = handler.read_json()
        conn.execute("UPDATE users SET name = ? WHERE id = ?", (text_field(body, "name", "Ad", 80, required=True), user["id"]))
        return 200, {"user": me_payload(conn, conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone())}
    if key == ("PUT", "auth/password"):
        require_user(user)
        body = handler.read_json()
        new_password = body.get("newPassword")
        if user["password_hash"] and not auth.verify_password(str(body.get("currentPassword") or ""), user["password_hash"]):
            raise ApiError(400, "Mevcut şifre hatalı", "currentPassword")
        if not isinstance(new_password, str) or not 8 <= len(new_password) <= 200:
            raise ApiError(400, "Yeni şifre en az 8 karakter olmalı", "newPassword")
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (auth.hash_password(new_password), user["id"]))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))
        return login_response(handler, conn, user["id"])

    # ----- business owner -----
    if parts[:1] == ["my"]:
        require_business_owner(user)
        resource = parts[1] if len(parts) > 1 else ""
        item_id = int(parts[2]) if len(parts) == 3 and parts[2].isdigit() else None
        if len(parts) == 3 and item_id is None or len(parts) > 3:
            raise ApiError(404, "Bu API bulunamadı")

        if resource == "dashboard" and len(parts) == 2 and method == "GET":
            business_id = owned_business_id(conn, user, required=False)
            if not business_id:
                return 200, {"business": None}
            return 200, dashboard(conn, business_id)

        if resource == "business" and len(parts) == 2:
            business_id = owned_business_id(conn, user, required=False)
            if method == "GET":
                return 200, {"business": db.get_business(conn, business_id) if business_id else None}
            if method == "POST":
                if business_id:
                    raise ApiError(409, "Hesabınıza bağlı bir işletme zaten var")
                fields = business_fields(conn, handler.read_json())
                columns = ", ".join(fields)
                cursor = conn.execute(
                    f"INSERT INTO businesses (owner_id, {columns}) VALUES (?, {', '.join('?' for _ in fields)})",
                    (user["id"], *fields.values()),
                )
                return 201, {"business": db.get_business(conn, cursor.lastrowid)}
            if method == "PUT":
                if not business_id:
                    raise ApiError(404, "Önce işletme bilgilerinizi kaydedin")
                fields = business_fields(conn, handler.read_json())
                conn.execute(
                    f"UPDATE businesses SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?",
                    (*fields.values(), business_id),
                )
                return 200, {"business": db.get_business(conn, business_id)}

        tables = {"campaigns": ("campaigns", campaign_fields, db.campaign_dict, "starts_on DESC, id DESC"),
                  "menu": ("menu_items", menu_fields, db.menu_dict, "section, position, id")}
        if resource in tables:
            table, fields_for, to_dict, order = tables[resource]
            business_id = owned_business_id(conn, user)
            if item_id is None and method == "GET":
                rows = conn.execute(f"SELECT * FROM {table} WHERE business_id = ? ORDER BY {order}", (business_id,))
                return 200, [to_dict(row) for row in rows]
            if item_id is None and method == "POST":
                fields = fields_for(handler.read_json())
                cursor = conn.execute(
                    f"INSERT INTO {table} (business_id, {', '.join(fields)}) VALUES (?, {', '.join('?' for _ in fields)})",
                    (business_id, *fields.values()),
                )
                return 201, to_dict(conn.execute(f"SELECT * FROM {table} WHERE id = ?", (cursor.lastrowid,)).fetchone())
            if item_id is not None:
                row = conn.execute(f"SELECT * FROM {table} WHERE id = ? AND business_id = ?", (item_id, business_id)).fetchone()
                if not row:
                    raise ApiError(404, "Kayıt bulunamadı")
                if method == "PUT":
                    fields = fields_for(handler.read_json())
                    conn.execute(f"UPDATE {table} SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), item_id))
                    return 200, to_dict(conn.execute(f"SELECT * FROM {table} WHERE id = ?", (item_id,)).fetchone())
                if method == "DELETE":
                    conn.execute(f"DELETE FROM {table} WHERE id = ?", (item_id,))
                    return 200, {"ok": True}
        raise ApiError(404, "Bu API bulunamadı")

    # ----- AI recommendations -----
    if key == ("POST", "ai/recommend"):
        limit_key = f"user:{user['id']}" if user else f"ip:{handler.client_key()}"
        if not app.ai_limiter.allow(limit_key):
            raise ApiError(429, "Saatlik öneri sınırına ulaştınız. Biraz sonra tekrar deneyin.")
        body = handler.read_json()
        message = text_field(body, "message", "Mesaj", 500, required=True)
        latitude = number_field(body, "latitude", "Enlem", -90, 90, required=False)
        longitude = number_field(body, "longitude", "Boylam", -180, 180, required=False)
        if (latitude is None) != (longitude is None):
            latitude = longitude = None
        result = recommend(conn, message, latitude, longitude, app.claude)
        for item in result["recommendations"]:
            db.count_event(conn, item["business"]["id"], "recommended")
        return 200, result

    raise ApiError(404, "Bu API bulunamadı")


def dashboard(conn, business_id):
    business = db.get_business(conn, business_id)
    today = date.today()
    campaigns = [db.campaign_dict(row) for row in conn.execute(
        "SELECT * FROM campaigns WHERE business_id = ? ORDER BY starts_on DESC, id DESC", (business_id,))]
    live = db.active_campaigns(conn, business_id)
    for campaign in live:
        campaign["daysLeft"] = (date.fromisoformat(campaign["endsOn"]) - today).days if campaign["endsOn"] else None
    planned = [c for c in campaigns if c["isActive"] and c["startsOn"] > today.isoformat()]
    menu_count = conn.execute("SELECT COUNT(*) FROM menu_items WHERE business_id = ?", (business_id,)).fetchone()[0]
    checklist = [
        {"key": "description", "label": "Açıklama yaz", "done": bool(business["description"]), "href": "/panel/edit"},
        {"key": "phone", "label": "Telefon ekle", "done": bool(business["phone"]), "href": "/panel/edit"},
        {"key": "openingHours", "label": "Çalışma saatlerini gir", "done": bool(business["openingHours"]), "href": "/panel/edit"},
        {"key": "amenities", "label": "Fiziki şartları işaretle", "done": len(business["amenities"]) >= 2, "href": "/panel/edit"},
        {"key": "menu", "label": "Menüye ürün ekle", "done": menu_count > 0, "href": "/panel/menu"},
        {"key": "campaign", "label": "Bir kampanya yayınla", "done": bool(live), "href": "/panel/campaigns"},
    ]
    return {
        "business": business,
        "views": db.weekly_stats(conn, business_id, "view"),
        "recommended": db.weekly_stats(conn, business_id, "recommended"),
        "liveCampaigns": live,
        "plannedCampaigns": planned,
        "campaignCount": len(campaigns),
        "menuCount": menu_count,
        "checklist": checklist,
    }


def create_app_from_env():
    return App(
        db_path=os.environ.get("ONERSENE_DB", str(ROOT / "data" / "onersene.db")),
        google_client_id=os.environ.get("GOOGLE_CLIENT_ID", ""),
        secure_cookies=os.environ.get("COOKIE_SECURE", "").lower() in ("1", "true"),
    )


if __name__ == "__main__":
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "5050"))
    app = create_app_from_env()
    server = Server((host, port), app)
    shown_host = "localhost" if host in ("127.0.0.1", "0.0.0.0") else host
    print(f"Önersene: http://{shown_host}:{port}", flush=True)
    print(f"Google ile giriş: {'açık' if app.google_client_id else 'kapalı (GOOGLE_CLIENT_ID ayarlanmadı)'}", flush=True)
    print(f"AI önerileri: {'Claude' if app.claude.enabled else 'kurallar (anthropic paketi yüklü değil)'}", flush=True)
    server.serve_forever()
