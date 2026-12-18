"""Regression tests for the discovery demo's existing HTTP contract."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import date
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from server import Handler


ROOT = Path(__file__).resolve().parents[1]
DEMO = json.loads((ROOT / "data" / "demo.json").read_text(encoding="utf-8"))
BUSINESSES = DEMO["businesses"]
BUSINESS_BY_ID = {business["id"]: business for business in BUSINESSES}
UNKNOWN_API = {"message": "Bu API demo sunucusunda bulunmuyor"}
NO_SESSION = {"message": "Oturum açılmadı"}

GET_API_CASES = (
    ("/api/categories", 200, DEMO["categories"]),
    ("/api/businesses", 200, BUSINESSES),
    ("/api/businesses?categoryId=2&q=teras", 200, [BUSINESS_BY_ID[5]]),
    ("/api/businesses?categoryId=1&q=kafe", 200, []),
    ("/api/businesses?q=maltepe", 200, [BUSINESS_BY_ID[i] for i in (5, 6, 10, 11, 14, 17, 20, 23, 26, 29, 32, 35, 38, 41, 44, 47, 50, 53)]),
    ("/api/businesses/search", 200, {"items": BUSINESSES[:12], "total": len(BUSINESSES)}),
    ("/api/businesses/search?q=market&page=2&pageSize=2", 200,
     {"items": [BUSINESS_BY_ID[10], BUSINESS_BY_ID[26]], "total": 9}),
    ("/api/businesses/1", 200, BUSINESS_BY_ID[1]),
    ("/api/businesses/999", 404, {"message": "İşletme bulunamadı"}),
    ("/api/businesses?categoryId=999", 404, {"message": "Kategori bulunamadı"}),
    ("/api/businesses?categoryId=abc", 400, {
        "message": "categoryId parametresi pozitif bir tam sayı olmalıdır.",
        "field": "categoryId",
    }),
    ("/api/businesses/search?page=0", 400, {
        "message": "page parametresi pozitif bir tam sayı olmalıdır.",
        "field": "page",
    }),
    ("/api/businesses/search?pageSize=-1", 400, {
        "message": "pageSize parametresi pozitif bir tam sayı olmalıdır.",
        "field": "pageSize",
    }),
    ("/api/locations/cities", 200, DEMO["cities"]),
    ("/api/locations/cities/1/districts", 200, [
        {"id": 1, "name": "Çankaya"},
        {"id": 2, "name": "Yenimahalle"},
        {"id": 3, "name": "Keçiören"},
    ]),
    ("/api/locations/districts/1/neighborhoods", 200, [{"id": 1, "name": "Çarşı"}]),
    ("/api/locations/cities/1/tax-offices", 200, [{"id": 1, "name": "Maltepe Vergi Dairesi"}]),
    ("/api/visits/frequent", 200, []),
    ("/api/yeri/status", 200, {"status": "unavailable", "errorCode": "DEMO_ONLY"}),
    ("/api/auth/me", 401, NO_SESSION),
    ("/api/auth/me/anything", 401, NO_SESSION),
    ("/api/unknown", 404, UNKNOWN_API),
    ("/api/businesses/not-an-id", 404, UNKNOWN_API),
    ("/api/locations/cities/999/districts", 404, UNKNOWN_API),
)

# Public GET routes added with business accounts; they must not create files either.
BUSINESS_GET_PATHS = ("/api/campaigns", "/api/config", "/api/amenities", "/api/businesses/1/extras")

PUBLIC_FILES = {
    "/discovery.js": "application/javascript; charset=utf-8",
    "/discovery-map.js": "application/javascript; charset=utf-8",
    "/style.css": "text/css; charset=utf-8",
    "/index.html": "text/html; charset=utf-8",
    "/brand-logo-light.png": "image/png",
    "/brand-logo-dark.png": "image/png",
    "/saved-store.js": "application/javascript; charset=utf-8",
    "/account.js": "application/javascript; charset=utf-8",
    "/feedback.js": "application/javascript; charset=utf-8",
    "/business.js": "application/javascript; charset=utf-8",
    "/app.css": "text/css; charset=utf-8",
    "/icons.js": "application/javascript; charset=utf-8",
    "/ui.css": "text/css; charset=utf-8",
}

SPA_ROUTES = (
    "/", "/auth", "/categories", "/campaigns", "/business-detail", "/profile",
    "/profile.html", "/ai-chat", "/business-profile", "/business-campaigns", "/menu", "/privacy",
    "/panel", "/panel/edit", "/panel/campaigns", "/panel/menu",
)


class ExistingContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        database_dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(database_dir.cleanup)
        database_env = patch.dict(
            os.environ, {"ONERSENE_DB": str(Path(database_dir.name) / "onersene.db")}
        )
        database_env.start()
        cls.addClassCleanup(database_env.stop)

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.addClassCleanup(cls.server.server_close)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.server.shutdown)

    def request(self, path, method="GET"):
        request = Request(self.base + path, method=method)
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return response.status, response.headers, response.read()

    def assert_json_response(self, path, status, payload, method="GET"):
        actual_status, headers, body = self.request(path, method)
        self.assertEqual(actual_status, status)
        self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(json.loads(body), payload)
        return headers

    def test_get_api_contract(self):
        for path, status, payload in GET_API_CASES:
            with self.subTest(path=path):
                self.assert_json_response(path, status, payload)

    def test_campaigns_lists_active_demo_campaigns(self):
        status, _, body = self.request("/api/campaigns")
        self.assertEqual(status, 200)
        campaigns = json.loads(body)
        today = date.today().isoformat()
        self.assertEqual(len(campaigns), len(DEMO["campaigns"]))
        for campaign in campaigns:
            with self.subTest(campaign=campaign["title"]):
                business = BUSINESS_BY_ID[campaign["businessId"]]
                self.assertEqual(campaign["business"]["name"], business["name"])
                self.assertLessEqual(campaign["startsOn"], today)
                self.assertGreaterEqual(campaign["endsOn"], today)

    def test_unsupported_write_methods(self):
        for method in ("POST", "PUT", "DELETE"):
            for path in ("/api/businesses", "/api/unknown", "/"):
                with self.subTest(method=method, path=path):
                    headers = self.assert_json_response(
                        path, 405, {"message": "Bu özellik için gerçek backend gerekli"}, method
                    )
                    self.assertEqual(headers["Allow"], "GET")

    def test_public_files(self):
        for path, content_type in PUBLIC_FILES.items():
            with self.subTest(path=path):
                status, headers, body = self.request(path)
                self.assertEqual(status, 200)
                self.assertEqual(headers["Content-Type"], content_type)
                self.assertEqual(body, (ROOT / path.lstrip("/")).read_bytes())

    def test_spa_routes_serve_index(self):
        index = (ROOT / "index.html").read_bytes()
        for path in (*SPA_ROUTES, "/business-detail?id=1"):
            with self.subTest(path=path):
                status, headers, body = self.request(path)
                self.assertEqual(status, 200)
                self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
                self.assertEqual(body, index)

    def test_unknown_static_path(self):
        self.assert_json_response("/unknown-static-file.txt", 404, {"message": "Dosya bulunamadı"})

    def test_removed_legacy_files_are_not_served(self):
        for path in ("/app.js", "/i18n.js"):
            with self.subTest(path=path):
                self.assert_json_response(path, 404, {"message": "Dosya bulunamadı"})

    def test_import_and_get_requests_create_no_files(self):
        # Run a fresh import and use the default database path inside an isolated project.
        probe = """
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

def paths():
    return set(Path.cwd().rglob("*"))

def check_no_new_paths(phase):
    created = paths() - before
    if created:
        raise AssertionError(f"{phase} created: {sorted(map(str, created))}")

before = paths()
from server import Handler

check_no_new_paths("server import")
with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        for path in sys.argv[1:]:
            try:
                response = urlopen(f"http://127.0.0.1:{server.server_port}{path}", timeout=5)
            except HTTPError as error:
                response = error
            with response:
                response.read()
            check_no_new_paths(f"GET {path}")
    finally:
        server.shutdown()
        thread.join()
check_no_new_paths("server shutdown")
"""
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "project"
            shutil.copytree(
                ROOT, project,
                ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", "var"),
            )
            env = os.environ.copy()
            env.pop("ONERSENE_DB", None)
            result = subprocess.run(
                [sys.executable, "-B", "-c", probe, *(path for path, _, _ in GET_API_CASES), *BUSINESS_GET_PATHS],
                cwd=project, env=env, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
