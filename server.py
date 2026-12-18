"""Local discovery demo for the HTML/JavaScript frontend."""

import json
import os
import re
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import account_api
import business_api
import catalog
import storage

ROOT = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", "5050"))
UPLOAD_PATH = re.compile(r"/uploads/([A-Za-z0-9_-]{16,64}\.(?:jpg|png|webp))")
UPLOAD_TYPES = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}

CATEGORIES = catalog.CATEGORIES
CITIES = catalog.CITIES


def search_text(value):
    """Normalize text for case- and accent-insensitive Turkish searches."""
    value = value.casefold().replace("ı", "i")
    folded = unicodedata.normalize("NFKD", value)
    return "".join(char for char in folded if not unicodedata.combining(char))


def positive_integer(values, name, default=None):
    if values and len(values) > 1:
        raise ValueError(name)
    raw = (values or [None])[0]
    if raw is None:
        return default
    if not raw or raw.strip() != raw:
        raise ValueError(name)
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError(name)
    if value < 1:
        raise ValueError(name)
    return value

def matches_business(business, category_id, term):
    if category_id is not None and str(business["categoryId"]) != category_id:
        return False
    if term:
        searchable = " ".join((
            business["name"],
            business["categoryName"],
            business["address"],
        ))
        if term not in search_text(searchable):
            return False
    return True


class Handler(BaseHTTPRequestHandler):
    def send_json(self, status, value):
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query, keep_blank_values=True)
        if path.startswith("/api/") and self.dispatch_api(path, query):
            return
        if path.startswith("/api/"):
            businesses = catalog.all_businesses()
            if path == "/api/categories":
                return self.send_json(200, CATEGORIES)
            if path in ("/api/businesses", "/api/businesses/search"):
                try:
                    category_id = positive_integer(query.get("categoryId"), "categoryId")
                    page = positive_integer(query.get("page"), "page", 1)
                    size = positive_integer(query.get("pageSize"), "pageSize", 12)
                except ValueError as error:
                    field = str(error)
                    return self.send_json(400, {"message": f"{field} parametresi pozitif bir tam sayı olmalıdır.", "field": field})
                if category_id is not None:
                    category_id = str(category_id)
                    if category_id not in {str(category["id"]) for category in CATEGORIES}:
                        return self.send_json(404, {"message": "Kategori bulunamadı"})
                term = search_text((query.get("q") or query.get("search") or [""])[0].strip())
                size = min(100, size)
                items = [b for b in businesses if matches_business(b, category_id, term)]
                if path.endswith("/search"):
                    total = len(items)
                    start = (page - 1) * size
                    return self.send_json(200, {"items": items[start:start + size], "total": total})
                return self.send_json(200, items)
            if path.startswith("/api/businesses/") and path.rsplit("/", 1)[-1].isdigit():
                business_id = int(path.rsplit("/", 1)[-1])
                business = next((b for b in businesses if b["id"] == business_id), None)
                return self.send_json(200, business) if business else self.send_json(404, {"message": "İşletme bulunamadı"})
            if path == "/api/locations/cities":
                return self.send_json(200, CITIES)
            if path == "/api/locations/cities/1/districts":
                return self.send_json(200, [{"id": 1, "name": "Çankaya"}, {"id": 2, "name": "Yenimahalle"}, {"id": 3, "name": "Keçiören"}])
            if path == "/api/locations/districts/1/neighborhoods":
                return self.send_json(200, [{"id": 1, "name": "Çarşı"}])
            if path == "/api/locations/cities/1/tax-offices":
                return self.send_json(200, [{"id": 1, "name": "Maltepe Vergi Dairesi"}])
            if path == "/api/visits/frequent":
                return self.send_json(200, [])
            if path == "/api/yeri/status":
                return self.send_json(200, {"status": "unavailable", "errorCode": "DEMO_ONLY"})
            if path.startswith("/api/auth/me"):
                return self.send_json(401, {"message": "Oturum açılmadı"})
            return self.send_json(404, {"message": "Bu API demo sunucusunda bulunmuyor"})

        upload_match = UPLOAD_PATH.fullmatch(path)
        if upload_match:
            file_path = storage.uploads_dir() / upload_match[1]
            if not file_path.is_file():
                return self.send_json(404, {"message": "Dosya bulunamadı"})
            body = file_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", UPLOAD_TYPES[file_path.suffix])
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)
            return

        public_files = {"/discovery.js", "/discovery-map.js", "/style.css", "/index.html", "/brand-logo-light.png", "/brand-logo-dark.png", "/saved-store.js", "/account.js", "/feedback.js", "/business.js", "/app.css", "/icons.js", "/ui.css"}
        spa_routes = {"/", "/auth", "/categories", "/campaigns", "/business-detail", "/profile", "/profile.html", "/ai-chat", "/business-profile", "/business-campaigns", "/menu", "/privacy", "/panel", "/panel/edit", "/panel/campaigns", "/panel/menu"}
        if path in public_files:
            file_path = ROOT / path.lstrip("/")
        elif path in spa_routes:
            file_path = ROOT / "index.html"
        else:
            return self.send_json(404, {"message": "Dosya bulunamadı"})
        try:
            body = file_path.read_bytes()
        except FileNotFoundError:
            return self.send_json(404, {"message": "Dosya bulunamadı"})
        content_type = {".html": "text/html", ".js": "application/javascript", ".css": "text/css", ".png": "image/png"}[file_path.suffix]
        self.send_response(200)
        self.send_header("Content-Type", content_type if file_path.suffix == ".png" else content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def dispatch_api(self, path, query):
        if business_api.dispatch(self, path, query):
            return True
        return account_api.dispatch(self, path, catalog.all_businesses())

    def do_POST(self):
        parsed = urlparse(self.path)
        if self.dispatch_api(parsed.path, parse_qs(parsed.query, keep_blank_values=True)):
            return
        body = json.dumps(
            {"message": "Bu özellik için gerçek backend gerekli"},
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_response(405)
        self.send_header("Allow", "GET")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    do_PUT = do_POST
    do_DELETE = do_POST


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Önersene yerel demo: http://127.0.0.1:{PORT}", flush=True)
    server.serve_forever()
