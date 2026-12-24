"""Flask application for the Önersene local discovery demo."""

import os
import re
import traceback
import unicodedata
from pathlib import Path

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
    os.environ.setdefault("ONERSENE_CATALOG", "ankara")

from flask import Flask, Response, request
from werkzeug.exceptions import HTTPException
from werkzeug.routing import BaseConverter
from werkzeug.serving import WSGIRequestHandler, make_server as _make_wsgi_server

import account_api
import admin_api
import business_api
import coupons
import catalog
import feedback_api
import hours
import pharmacies_api
import privacy_api
import storage
from account_api import ApiError, json_response

ROOT = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", "5050"))
UPLOAD_PATH = re.compile(r"([A-Za-z0-9_-]{16,64}\.(?:jpg|png|webp))")
UPLOAD_TYPES = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
PUBLIC_FILES = {
    "/maplibre-gl.js": "application/javascript; charset=utf-8",
    "/maplibre-gl.css": "text/css; charset=utf-8",
    "/maplibre-license.txt": "text/plain; charset=utf-8",
    "/discovery.js": "application/javascript; charset=utf-8",
    "/discovery-map.js": "application/javascript; charset=utf-8",
    "/style.css": "text/css; charset=utf-8",
    "/index.html": "text/html; charset=utf-8",
    "/brand-logo-light.png": "image/png",
    "/brand-logo-dark.png": "image/png",
    "/favicon.svg": "image/svg+xml; charset=utf-8",
    "/manifest.json": "application/manifest+json; charset=utf-8",
    "/saved-store.js": "application/javascript; charset=utf-8",
    "/account.js": "application/javascript; charset=utf-8",
    "/admin.js": "application/javascript; charset=utf-8",
    "/feedback.js": "application/javascript; charset=utf-8",
    "/qrcode.js": "application/javascript; charset=utf-8",
    "/coupons.js": "application/javascript; charset=utf-8",
    "/business.js": "application/javascript; charset=utf-8",
    "/pharmacies.js": "application/javascript; charset=utf-8",
    "/icons.js": "application/javascript; charset=utf-8",
}
SPA_ROUTES = {
    "/", "/auth", "/reset-password", "/admin", "/categories", "/campaigns", "/pharmacies", "/business-detail", "/profile",
    "/profile.html", "/ai-chat", "/business-profile", "/business-campaigns",
    "/menu", "/privacy", "/panel", "/panel/edit", "/panel/campaigns", "/panel/menu",
}

CATEGORIES = catalog.CATEGORIES
CITIES = catalog.CITIES


class PositiveIntConverter(BaseConverter):
    """Matches positive decimal identifiers up to 19 digits (no leading zero)."""

    regex = r"[1-9][0-9]{0,18}"

    def to_python(self, value):
        return int(value)

    def to_url(self, value):
        return str(value)


class SignedIntConverter(BaseConverter):
    """Matches non-zero signed decimal identifiers (supports negative demo campaign IDs)."""

    regex = r"-?[1-9][0-9]{0,17}"

    def to_python(self, value):
        return int(value)

    def to_url(self, value):
        return str(value)


class PrivacyRequestHandler(WSGIRequestHandler):
    """WSGI handler that strips query parameters on /suggest so coordinates are never logged."""

    def log_request(self, code="-", size="-"):
        if hasattr(self, "requestline") and "/suggest?" in self.requestline:
            parts = self.requestline.split(" ")
            if len(parts) >= 3:
                parts[1] = parts[1].split("?", 1)[0]
                self.requestline = " ".join(parts)
        super().log_request(code, size)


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


def create_app():
    flask_app = Flask(__name__, static_folder=None)
    flask_app.json.ensure_ascii = False
    flask_app.url_map.converters["pos_int"] = PositiveIntConverter
    flask_app.url_map.converters["signed_int"] = SignedIntConverter

    flask_app.register_blueprint(coupons.bp)
    flask_app.register_blueprint(business_api.bp)
    flask_app.register_blueprint(account_api.bp)
    flask_app.register_blueprint(admin_api.bp)
    flask_app.register_blueprint(feedback_api.bp)
    flask_app.register_blueprint(privacy_api.bp)
    flask_app.register_blueprint(pharmacies_api.bp)

    @flask_app.before_request
    def check_csrf_header():
        if (
            request.endpoint is not None
            and request.path.startswith("/api/")
            and request.method not in ("GET", "HEAD", "OPTIONS")
            and request.headers.get("X-Onersene-Request") != "1"
        ):
            raise ApiError(403, "İstek doğrulanamadı")

    csp_policy = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://unpkg.com https://accounts.google.com/gsi/client; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://unpkg.com https://accounts.google.com/gsi/style; "
        "frame-src 'self' https://accounts.google.com/gsi/; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "img-src 'self' data: blob: https:; "
        "connect-src 'self' https://tiles.openfreemap.org https:; "
        "worker-src 'self' blob:; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )

    @flask_app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(self)")
        if response.mimetype == "text/html":
            response.headers.setdefault("Content-Security-Policy", csp_policy)
        return response

    @flask_app.errorhandler(ApiError)
    def handle_api_error(error):
        return json_response(error.body, error.status)

    @flask_app.errorhandler(404)
    def handle_not_found(_error):
        if request.method in ("POST", "PUT", "DELETE"):
            return json_response(
                {"message": "Bu özellik için gerçek backend gerekli"},
                405,
                headers={"Allow": "GET"},
            )
        if request.path.startswith("/api/"):
            return json_response({"message": "Bu API demo sunucusunda bulunmuyor"}, 404)
        return json_response({"message": "Dosya bulunamadı"}, 404)

    @flask_app.errorhandler(405)
    def handle_method_not_allowed(_error):
        return json_response(
            {"message": "Bu özellik için gerçek backend gerekli"},
            405,
            headers={"Allow": "GET"},
        )

    @flask_app.errorhandler(Exception)
    def handle_unexpected_error(error):
        if isinstance(error, HTTPException):
            return json_response({"message": error.description}, error.code)
        traceback.print_exc()
        return json_response({"message": "Beklenmeyen bir sunucu hatası oluştu"}, 500)

    # ---------- public discovery & demo API ----------

    @flask_app.get("/api/health")
    def health_check():
        return json_response({"status": "ok"})

    @flask_app.get("/api/discovery-snapshot")
    def discovery_snapshot():
        items = catalog.all_businesses()
        return json_response({
            "categories": CATEGORIES,
            "businesses": items,
            "amenities": [{"key": k, "label": v} for k, v in catalog.AMENITIES.items()],
            "openStatuses": {str(b["id"]): hours.open_status(b) for b in items},
            "campaigns": business_api.public_campaigns(),
        })

    @flask_app.get("/api/categories")
    def list_categories():
        return json_response(CATEGORIES)

    @flask_app.get("/api/businesses")
    @flask_app.get("/api/businesses/search")
    def list_or_search_businesses():
        businesses = catalog.all_businesses()
        try:
            category_id = positive_integer(request.args.getlist("categoryId"), "categoryId")
            page = positive_integer(request.args.getlist("page"), "page", 1)
            size = positive_integer(request.args.getlist("pageSize"), "pageSize", 12)
        except ValueError as error:
            field = str(error)
            return json_response(
                {"message": f"{field} parametresi pozitif bir tam sayı olmalıdır.", "field": field},
                400,
            )
        if category_id is not None:
            category_id = str(category_id)
            if category_id not in {str(category["id"]) for category in CATEGORIES}:
                return json_response({"message": "Kategori bulunamadı"}, 404)
        term = search_text((request.args.get("q") or request.args.get("search") or "").strip())
        open_only = request.args.get("open") == "1"
        size = min(100, size)
        items = [b for b in businesses if matches_business(b, category_id, term)]
        if open_only:
            items = [b for b in items if hours.open_status(b)["isOpen"] is True]
        if request.path.endswith("/search"):
            total = len(items)
            start = (page - 1) * size
            return json_response({"items": items[start:start + size], "total": total})
        return json_response(items)

    @flask_app.get("/api/businesses/open-status")
    def businesses_open_status():
        businesses = catalog.all_businesses()
        return json_response({str(b["id"]): hours.open_status(b) for b in businesses})

    @flask_app.get("/api/businesses/<int:business_id>")
    def get_business_detail(business_id):
        businesses = catalog.all_businesses()
        business = next((b for b in businesses if b["id"] == business_id), None)
        if not business:
            return json_response({"message": "İşletme bulunamadı"}, 404)
        return json_response(business)

    @flask_app.get("/api/locations/cities")
    def list_cities():
        return json_response(CITIES)

    @flask_app.get("/api/locations/cities/1/districts")
    def list_districts():
        return json_response([
            {"id": 1, "name": "Çankaya"},
            {"id": 2, "name": "Yenimahalle"},
            {"id": 3, "name": "Keçiören"},
        ])

    @flask_app.get("/api/locations/districts/1/neighborhoods")
    def list_neighborhoods():
        return json_response([{"id": 1, "name": "Çarşı"}])

    @flask_app.get("/api/locations/cities/1/tax-offices")
    def list_tax_offices():
        return json_response([{"id": 1, "name": "Maltepe Vergi Dairesi"}])

    @flask_app.get("/api/visits/frequent")
    def frequent_visits():
        return json_response([])

    @flask_app.get("/api/yeri/status")
    def yeri_status():
        return json_response({"status": "unavailable", "errorCode": "DEMO_ONLY"})

    # ---------- uploaded business photos ----------

    @flask_app.get("/uploads/<path:filename>")
    def serve_upload(filename):
        match = UPLOAD_PATH.fullmatch(filename)
        if not match:
            return json_response({"message": "Dosya bulunamadı"}, 404)
        file_path = storage.uploads_dir() / match[1]
        if not file_path.is_file():
            return json_response({"message": "Dosya bulunamadı"}, 404)
        response = Response(file_path.read_bytes(), status=200, mimetype=UPLOAD_TYPES[file_path.suffix])
        response.headers["Cache-Control"] = "public, max-age=86400"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    # ---------- static public files & SPA fallback ----------

    @flask_app.get("/")
    @flask_app.get("/<path:subpath>")
    def serve_frontend(subpath=""):
        path = "/" + subpath if subpath else "/"
        if path.startswith("/api/"):
            return json_response({"message": "Bu API demo sunucusunda bulunmuyor"}, 404)
        if path == "/favicon.ico":
            file_path = ROOT / "favicon.svg"
            content_type = "image/svg+xml; charset=utf-8"
        elif path in PUBLIC_FILES:
            file_path = ROOT / path.lstrip("/")
            content_type = PUBLIC_FILES[path]
        elif path in SPA_ROUTES:
            file_path = ROOT / "index.html"
            content_type = "text/html; charset=utf-8"
        else:
            return json_response({"message": "Dosya bulunamadı"}, 404)
        try:
            body = file_path.read_bytes()
        except FileNotFoundError:
            return json_response({"message": "Dosya bulunamadı"}, 404)
        response = Response(body, status=200)
        response.headers["Content-Type"] = content_type
        return response

    return flask_app


app = create_app()


def make_server(host="127.0.0.1", port=PORT, application=None):
    """Create a threaded WSGI server for local runs and HTTP integration tests."""
    return _make_wsgi_server(
        host,
        port,
        application or app,
        threaded=True,
        request_handler=PrivacyRequestHandler,
    )


if __name__ == "__main__":
    import sys

    if len(sys.argv) == 3 and sys.argv[1] == "--make-admin":
        admin_api.make_admin(sys.argv[2])
        print(f"Yönetici yetkisi verildi: {sys.argv[2]}", flush=True)
        sys.exit(0)
    server = make_server("127.0.0.1", PORT, app)
    print(f"Önersene yerel demo: http://127.0.0.1:{PORT}", flush=True)
    server.serve_forever()
