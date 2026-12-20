"""Tests for active session count and logout-all endpoints (Issue #95)."""

import gc
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import auth
import server


class SessionSecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(gc.collect)
        self.db_path = Path(self.tmp.name) / "sessions.sqlite3"
        env = patch.dict(
            os.environ,
            {"ONERSENE_DB": str(self.db_path), "ONERSENE_SECURE_COOKIE": "0"},
        )
        env.start()
        self.addCleanup(env.stop)
        auth.reset_rate_limits()
        self.addCleanup(auth.reset_rate_limits)
        self.app = server.create_app()

    def _headers(self):
        return {"X-Onersene-Request": "1"}

    def test_unauthenticated_session_endpoints_return_401(self):
        client = self.app.test_client()
        self.assertEqual(client.get("/api/auth/sessions").status_code, 401)
        self.assertEqual(
            client.post("/api/auth/logout-all", json={}, headers=self._headers()).status_code,
            401,
        )

    def test_active_session_count_and_logout_all(self):
        c1 = self.app.test_client()
        c2 = self.app.test_client()
        c3 = self.app.test_client()

        res = c1.post(
            "/api/auth/register",
            json={"displayName": "Multi User", "email": "multi@example.test", "password": "Password123"},
            headers=self._headers(),
        )
        self.assertEqual(res.status_code, 201)

        for client in (c2, c3):
            login_res = client.post(
                "/api/auth/login",
                json={"email": "multi@example.test", "password": "Password123"},
                headers=self._headers(),
            )
            self.assertEqual(login_res.status_code, 200)

        self.assertEqual(c1.get("/api/auth/sessions").get_json()["activeSessions"], 3)

        # Revoke other sessions while keeping c1
        keep_res = c1.post(
            "/api/auth/logout-all",
            json={"keepCurrent": True},
            headers=self._headers(),
        )
        self.assertEqual(keep_res.status_code, 200)
        self.assertEqual(keep_res.get_json()["revoked"], 2)
        self.assertEqual(keep_res.get_json()["activeSessions"], 1)
        self.assertEqual(c1.get("/api/auth/me").status_code, 200)
        self.assertEqual(c2.get("/api/auth/me").status_code, 401)
        self.assertEqual(c3.get("/api/auth/me").status_code, 401)

        # Revoke all including c1
        all_res = c1.post("/api/auth/logout-all", json={}, headers=self._headers())
        self.assertEqual(all_res.status_code, 200)
        self.assertEqual(all_res.get_json()["revoked"], 1)
        self.assertEqual(c1.get("/api/auth/me").status_code, 401)


if __name__ == "__main__":
    unittest.main()
