import hashlib
import json
import os
import sqlite3
import tempfile
import threading
import unittest
from http.cookies import SimpleCookie
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from auth import reset_rate_limits
from server import Handler

PASSWORD = "Workshop123"
SIGNUP = {"email": " DEMO@example.test ", "password": PASSWORD, "displayName": " Ada "}


class AccountApiCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.base = f"http://127.0.0.1:{server.server_port}"
        cls.addClassCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(server.shutdown)

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db_path = Path(directory.name) / "test.sqlite3"
        environment = patch.dict(os.environ, {
            "ONERSENE_DB": str(self.db_path), "ONERSENE_SECURE_COOKIE": "0",
        })
        environment.start()
        self.addCleanup(environment.stop)
        reset_rate_limits()
        self.addCleanup(reset_rate_limits)

    def request(self, method, path, body=None, *, cookie=None, csrf=True, content_type="application/json"):
        headers = {}
        if csrf:
            headers["X-Onersene-Request"] = "1"
        if cookie:
            headers["Cookie"] = cookie
        if content_type:
            headers["Content-Type"] = content_type
        data = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else None
        request = Request(self.base + path, data=data, headers=headers, method=method)
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            raw = response.read()
            if raw:
                self.assertEqual(response.headers["Content-Type"], "application/json; charset=utf-8")
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
            self.assertIsNone(response.headers.get("Access-Control-Allow-Origin"))
            return response.status, json.loads(raw) if raw else None, response.headers

    def signup(self, email=SIGNUP["email"]):
        status, body, headers = self.request("POST", "/api/auth/register", {**SIGNUP, "email": email})
        self.assertEqual(status, 201)
        return body, headers["Set-Cookie"].split(";", 1)[0]


class AuthApiTests(AccountApiCase):
    def test_register_hashes_password_and_token(self):
        status, user, headers = self.request("POST", "/api/auth/register", SIGNUP)
        self.assertEqual(status, 201)
        self.assertEqual(user, {"id": 1, "email": "demo@example.test", "displayName": "Ada"})
        cookie = SimpleCookie(headers["Set-Cookie"])["onersene_session"]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertEqual(cookie["path"], "/")
        self.assertEqual(cookie["max-age"], "2592000")
        self.assertFalse(cookie["secure"])
        with sqlite3.connect(self.db_path) as db:
            password_hash, = db.execute("SELECT password_hash FROM users").fetchone()
            token_hash, = db.execute("SELECT token_hash FROM sessions").fetchone()
        self.assertRegex(password_hash, r"^scrypt\$16384\$8\$1\$[a-f0-9]{32}\$[a-f0-9]{128}$")
        self.assertEqual(token_hash, hashlib.sha256(cookie.value.encode()).hexdigest())
        self.assertNotIn(PASSWORD, self.db_path.read_bytes().decode("latin-1"))
        self.assertNotIn(cookie.value, json.dumps(user))
        self.assertNotIn(password_hash, json.dumps(user))

    def test_duplicate_and_login(self):
        expected, _ = self.signup()
        status, body, _ = self.request("POST", "/api/auth/register", {**SIGNUP, "email": "DEMO@EXAMPLE.TEST"})
        self.assertEqual((status, body["field"]), (409, "email"))
        with patch.dict(os.environ, {"ONERSENE_SECURE_COOKIE": "1"}):
            status, body, headers = self.request("POST", "/api/auth/login", SIGNUP)
        self.assertEqual((status, body), (200, expected))
        self.assertTrue(SimpleCookie(headers["Set-Cookie"])["onersene_session"]["secure"])

    def test_wrong_credentials_and_login_rate_limit(self):
        self.signup()
        incorrect = {"message": "E-posta veya şifre hatalı"}
        for _ in range(5):
            self.assertEqual(self.request("POST", "/api/auth/login", {**SIGNUP, "password": "Invalid987"})[:2], (401, incorrect))
        self.assertEqual(self.request("POST", "/api/auth/login", SIGNUP)[0], 429)
        self.assertEqual(self.request("POST", "/api/auth/login", {**SIGNUP, "email": "missing@example.test"})[:2], (401, incorrect))

    def test_registration_rate_limit(self):
        for _ in range(10):
            self.assertEqual(self.request("POST", "/api/auth/register", {})[0], 400)
        self.assertEqual(self.request("POST", "/api/auth/register", SIGNUP)[0], 429)

    def test_session_lookup_expiry_and_logout(self):
        no_session = (401, {"message": "Oturum açılmadı"})
        self.assertEqual(self.request("GET", "/api/auth/me")[:2], no_session)
        self.assertFalse(self.db_path.exists())
        user, cookie = self.signup()
        self.assertEqual(self.request("GET", "/api/auth/me", cookie=cookie)[:2], (200, user))
        self.assertEqual(self.request("GET", "/api/auth/me/anything", cookie=cookie)[:2], no_session)
        with sqlite3.connect(self.db_path) as db:
            db.execute("UPDATE sessions SET expires_at = '2000-01-01T00:00:00.000000+00:00'")
        self.assertEqual(self.request("GET", "/api/auth/me", cookie=cookie)[:2], no_session)
        _, _, headers = self.request("POST", "/api/auth/login", SIGNUP)
        live_cookie = headers["Set-Cookie"].split(";", 1)[0]
        status, body, headers = self.request("POST", "/api/auth/logout", cookie=live_cookie)
        self.assertEqual((status, body), (204, None))
        self.assertIn("Max-Age=0", headers["Set-Cookie"])
        self.assertEqual(self.request("GET", "/api/auth/me", cookie=live_cookie)[:2], no_session)
        self.assertEqual(self.request("POST", "/api/auth/logout")[0], 204)

    def test_request_validation(self):
        path = "/api/auth/register"
        self.assertEqual(self.request("POST", path, SIGNUP, csrf=False)[0], 403)
        self.assertEqual(self.request("POST", path, SIGNUP, content_type="text/plain")[0], 415)
        self.assertEqual(self.request("POST", path, b"x" * 65537)[0], 413)
        self.assertEqual(self.request("POST", path, b"{")[0], 400)
        for field, value in (("email", "invalid"), ("password", "lettersOnly"), ("displayName", " ")):
            with self.subTest(field=field):
                status, body, _ = self.request("POST", path, {**SIGNUP, field: value})
                self.assertEqual((status, body["field"]), (400, field))
