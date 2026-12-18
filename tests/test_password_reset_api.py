"""Tests for password reset request, token lifecycle, session revocation and rate limits."""

import hashlib
import os
import sqlite3
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

import mailer
from test_auth_api import AccountApiCase, PASSWORD, SIGNUP

NEW_PASSWORD = "YeniSifre456"


class PasswordResetApiTests(AccountApiCase):
    def request_reset(self, email):
        sent = []

        def fake_send(to_address, reset_url):
            sent.append((to_address, reset_url))
            return True

        with patch.object(mailer, "send_password_reset", side_effect=fake_send):
            status, body, headers = self.request("POST", "/api/auth/forgot-password", {"email": email})
        return status, body, headers, sent

    def extract_token(self, reset_url):
        parsed = urlparse(reset_url)
        self.assertEqual(parsed.path, "/reset-password")
        return parse_qs(parsed.query)["token"][0]

    def test_full_password_reset_flow_and_session_revocation(self):
        user, first_cookie = self.signup()
        _, _, login_headers = self.request("POST", "/api/auth/login", SIGNUP)
        second_cookie = login_headers["Set-Cookie"].split(";", 1)[0]

        status, body, _, sent = self.request_reset(SIGNUP["email"])
        self.assertEqual(status, 200)
        self.assertIn("message", body)
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][0], "demo@example.test")
        token = self.extract_token(sent[0][1])

        # Raw token is never stored in SQLite; only its SHA-256 hash is stored.
        with sqlite3.connect(self.db_path) as db:
            token_hash, used_at = db.execute(
                "SELECT token_hash, used_at FROM password_reset_tokens"
            ).fetchone()
        self.assertEqual(token_hash, hashlib.sha256(token.encode("ascii")).hexdigest())
        self.assertIsNone(used_at)
        self.assertNotIn(token, self.db_path.read_bytes().decode("latin-1"))

        # Reset password succeeds and revokes ALL active sessions.
        status, reset_body, reset_headers = self.request(
            "POST", "/api/auth/reset-password", {"token": token, "password": NEW_PASSWORD}
        )
        self.assertEqual(status, 200)
        self.assertIn("message", reset_body)
        self.assertIn("Max-Age=0", reset_headers["Set-Cookie"])

        self.assertEqual(self.request("GET", "/api/auth/me", cookie=first_cookie)[0], 401)
        self.assertEqual(self.request("GET", "/api/auth/me", cookie=second_cookie)[0], 401)

        # Old password no longer works; new password works.
        self.assertEqual(self.request("POST", "/api/auth/login", SIGNUP)[0], 401)
        status, logged_in, _ = self.request(
            "POST", "/api/auth/login", {"email": SIGNUP["email"], "password": NEW_PASSWORD}
        )
        self.assertEqual((status, logged_in), (200, user))

        # Reusing the same token is rejected.
        reuse_status, reuse_body, _ = self.request(
            "POST", "/api/auth/reset-password", {"token": token, "password": "BaskaSifre789"}
        )
        self.assertEqual(reuse_status, 400)
        self.assertEqual(reuse_body["field"], "token")

    def test_expired_token_is_rejected(self):
        self.signup()
        _, _, _, sent = self.request_reset(SIGNUP["email"])
        token = self.extract_token(sent[0][1])

        with sqlite3.connect(self.db_path) as db:
            db.execute("UPDATE password_reset_tokens SET expires_at = '2000-01-01T00:00:00.000000+00:00'")

        status, body, _ = self.request(
            "POST", "/api/auth/reset-password", {"token": token, "password": NEW_PASSWORD}
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["field"], "token")
        # Original password still works.
        self.assertEqual(self.request("POST", "/api/auth/login", SIGNUP)[0], 200)

    def test_unknown_email_returns_identical_response_without_sending_mail(self):
        self.signup()
        known_status, known_body, _, known_sent = self.request_reset(SIGNUP["email"])
        unknown_status, unknown_body, _, unknown_sent = self.request_reset("nobody@example.test")

        self.assertEqual(known_status, 200)
        self.assertEqual(unknown_status, 200)
        self.assertEqual(known_body, unknown_body)
        self.assertEqual(len(known_sent), 1)
        self.assertEqual(len(unknown_sent), 0)

    def test_validation_csrf_and_rate_limits(self):
        self.signup()
        self.assertEqual(
            self.request("POST", "/api/auth/forgot-password", {"email": SIGNUP["email"]}, csrf=False)[0],
            403,
        )
        self.assertEqual(
            self.request("POST", "/api/auth/reset-password", {"token": "x", "password": NEW_PASSWORD}, csrf=False)[0],
            403,
        )
        status, body, _ = self.request("POST", "/api/auth/forgot-password", {"email": "not-an-email"})
        self.assertEqual((status, body["field"]), (400, "email"))

        # Invalid token & weak password are rejected.
        self.assertEqual(
            self.request("POST", "/api/auth/reset-password", {"token": "short", "password": NEW_PASSWORD})[0],
            400,
        )
        _, _, _, sent = self.request_reset(SIGNUP["email"])
        token = self.extract_token(sent[0][1])
        weak_status, weak_body, _ = self.request(
            "POST", "/api/auth/reset-password", {"token": token, "password": "weak"}
        )
        self.assertEqual((weak_status, weak_body["field"]), (400, "password"))

        # Exceeding forgot-password rate limit returns 429.
        for _ in range(4):
            self.request_reset(SIGNUP["email"])
        limited_status, _, _, _ = self.request_reset(SIGNUP["email"])
        self.assertEqual(limited_status, 429)

    def test_base_url_env_is_used_in_reset_link(self):
        self.signup()
        with patch.dict(os.environ, {"ONERSENE_BASE_URL": "https://onersene.example.com/"}):
            _, _, _, sent = self.request_reset(SIGNUP["email"])
        self.assertTrue(sent[0][1].startswith("https://onersene.example.com/reset-password?token="))
