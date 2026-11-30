"""Local discovery demo for the HTML/JavaScript frontend."""

import json
import os
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", "5050"))

DEMO_DATA = json.loads((ROOT / "data" / "demo.json").read_text(encoding="utf-8"))
CATEGORIES = DEMO_DATA["categories"]
BUSINESSES = DEMO_DATA["businesses"]
CITIES = DEMO_DATA["cities"]


def search_text(value):
    folded = unicodedata.normalize("NFKD", value.casefold().replace("ı", "i"))
    return "".join(char for char in folded if not unicodedata.combining(char))


class Handler(BaseHTTPRequestHandler):
    def send_json(self, status, value):
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        if path.startswith("/api/"):
            if path == "/api/categories":
                return self.send_json(200, CATEGORIES)
            if path in ("/api/businesses", "/api/businesses/search"):
                items = BUSINESSES
                category_id = query.get("categoryId", [None])[0]
                if category_id is not None:
                    items = [b for b in items if str(b["categoryId"]) == category_id]
                term = search_text((query.get("q") or query.get("search") or [""])[0].strip())
                if term:
                    items = [b for b in items if term in search_text(b["name"] + " " + b["categoryName"] + " " + b["address"])]
                if path.endswith("/search"):
                    total = len(items)
                    try:
                        page = max(1, int(query.get("page", [1])[0]))
                        size = min(100, max(1, int(query.get("pageSize", [12])[0])))
                    except ValueError:
                        return self.send_json(400, {"message": "Geçersiz sayfalama"})
                    start = (page - 1) * size
                    return self.send_json(200, {"items": items[start:start + size], "total": total})
                return self.send_json(200, items)
            if path.startswith("/api/businesses/") and path.rsplit("/", 1)[-1].isdigit():
                business_id = int(path.rsplit("/", 1)[-1])
                business = next((b for b in BUSINESSES if b["id"] == business_id), None)
                return self.send_json(200, business) if business else self.send_json(404, {"message": "İşletme bulunamadı"})
            if path == "/api/locations/cities":
                return self.send_json(200, CITIES)
            if path == "/api/locations/cities/1/districts":
                return self.send_json(200, [{"id": 1, "name": "Beşiktaş"}, {"id": 2, "name": "Beyoğlu"}, {"id": 3, "name": "Üsküdar"}])
            if path == "/api/locations/districts/1/neighborhoods":
                return self.send_json(200, [{"id": 1, "name": "Çarşı"}])
            if path == "/api/locations/cities/1/tax-offices":
                return self.send_json(200, [{"id": 1, "name": "Beşiktaş Vergi Dairesi"}])
            if path in ("/api/campaigns", "/api/visits/frequent"):
                return self.send_json(200, [])
            if path == "/api/yeri/status":
                return self.send_json(200, {"status": "unavailable", "errorCode": "DEMO_ONLY"})
            if path.startswith("/api/auth/me"):
                return self.send_json(401, {"message": "Oturum açılmadı"})
            return self.send_json(404, {"message": "Bu API demo sunucusunda bulunmuyor"})

        public_files = {"/app.js", "/discovery.js", "/discovery-map.js", "/i18n.js", "/style.css", "/index.html", "/brand-logo-light.png", "/brand-logo-dark.png"}
        spa_routes = {"/", "/auth", "/categories", "/campaigns", "/business-detail", "/profile", "/profile.html", "/ai-chat", "/business-profile", "/business-campaigns", "/menu"}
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

    def do_POST(self):
        self.send_json(501, {"message": "Bu özellik için gerçek backend gerekli"})

    do_PUT = do_POST
    do_DELETE = do_POST


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Önersene yerel demo: http://127.0.0.1:{PORT}", flush=True)
    server.serve_forever()
