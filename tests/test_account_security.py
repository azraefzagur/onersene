"""Tests for profile name/password updates, Google-only account deletion, and suspended Google login check (Issue #104)."""

import gc
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import admin_api
import auth
import server

ROOT = Path(__file__).resolve().parent.parent


class AccountSecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(gc.collect)
        self.db_path = Path(self.tmp.name) / "account_security.sqlite3"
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

    def test_update_profile_display_name_and_validation(self):
        client = self.app.test_client()
        self.assertEqual(
            client.patch("/api/me/profile", json={"displayName": "Yeni Ad"}, headers=self._headers()).status_code,
            401,
        )

        reg = client.post(
            "/api/auth/register",
            json={"displayName": "İlk Ad", "email": "profil@example.test", "password": "Password123"},
            headers=self._headers(),
        )
        self.assertEqual(reg.status_code, 201)

        # Missing CSRF header
        self.assertEqual(client.patch("/api/me/profile", json={"displayName": "Yeni Ad"}).status_code, 403)

        for invalid in ("", "   ", "A" * 51, "Ad\x00Soyad"):
            res = client.patch("/api/me/profile", json={"displayName": invalid}, headers=self._headers())
            self.assertEqual(res.status_code, 400)
            self.assertEqual(res.get_json().get("field"), "displayName")

        ok_res = client.patch("/api/me/profile", json={"displayName": "  Anıl Güngör  "}, headers=self._headers())
        self.assertEqual(ok_res.status_code, 200)
        self.assertEqual(ok_res.get_json()["displayName"], "Anıl Güngör")
        self.assertEqual(client.get("/api/auth/me").get_json()["displayName"], "Anıl Güngör")

        put_res = client.put("/api/me/profile", json={"displayName": "Anıl G."}, headers=self._headers())
        self.assertEqual(put_res.status_code, 200)
        self.assertEqual(client.get("/api/auth/me").get_json()["displayName"], "Anıl G.")

    def test_change_password_verifies_current_revokes_other_sessions_and_rate_limits(self):
        c1 = self.app.test_client()
        c2 = self.app.test_client()

        c1.post(
            "/api/auth/register",
            json={"displayName": "Şifre Test", "email": "sifre@example.test", "password": "OldPassword123"},
            headers=self._headers(),
        )
        c2.post(
            "/api/auth/login",
            json={"email": "sifre@example.test", "password": "OldPassword123"},
            headers=self._headers(),
        )

        info = c1.get("/api/auth/sessions").get_json()
        self.assertEqual(info["activeSessions"], 2)
        self.assertTrue(info["hasPassword"])
        self.assertFalse(info["googleLinked"])

        # Weak new password rejected with field=newPassword
        weak = c1.put(
            "/api/me/password",
            json={"currentPassword": "OldPassword123", "newPassword": "short"},
            headers=self._headers(),
        )
        self.assertEqual(weak.status_code, 400)
        self.assertEqual(weak.get_json().get("field"), "newPassword")

        # Wrong current password rejected with 403 and does not revoke c2
        wrong = c1.put(
            "/api/me/password",
            json={"currentPassword": "WrongPassword1", "newPassword": "NewPassword456"},
            headers=self._headers(),
        )
        self.assertEqual(wrong.status_code, 403)
        self.assertEqual(wrong.get_json().get("field"), "currentPassword")
        self.assertEqual(c2.get("/api/auth/me").status_code, 200)

        # Valid password update revokes c2 while keeping c1 active
        updated = c1.put(
            "/api/me/password",
            json={"currentPassword": "OldPassword123", "newPassword": "NewPassword456"},
            headers=self._headers(),
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.get_json()["revokedOtherSessions"], 1)
        self.assertEqual(c1.get("/api/auth/me").status_code, 200)
        self.assertEqual(c2.get("/api/auth/me").status_code, 401)

        # Old password no longer works; new password succeeds
        c3 = self.app.test_client()
        self.assertEqual(
            c3.post(
                "/api/auth/login",
                json={"email": "sifre@example.test", "password": "OldPassword123"},
                headers=self._headers(),
            ).status_code,
            401,
        )
        self.assertEqual(
            c3.post(
                "/api/auth/login",
                json={"email": "sifre@example.test", "password": "NewPassword456"},
                headers=self._headers(),
            ).status_code,
            200,
        )

        # Repeated wrong currentPassword attempts hit 429 rate limit
        auth.reset_rate_limits()
        for _ in range(5):
            res = c1.put(
                "/api/me/password",
                json={"currentPassword": "WrongPassword1", "newPassword": "AnotherPassword789"},
                headers=self._headers(),
            )
            self.assertEqual(res.status_code, 403)
        limited = c1.put(
            "/api/me/password",
            json={"currentPassword": "NewPassword456", "newPassword": "AnotherPassword789"},
            headers=self._headers(),
        )
        self.assertEqual(limited.status_code, 429)

    def test_google_only_account_can_delete_with_email_confirmation_or_set_password(self):
        # 1) Passwordless Google account deletion via confirmEmail
        g_client = self.app.test_client()
        claims1 = {"sub": "google-sub-1", "email": "google1@example.test", "name": "Google Bir"}
        with patch("google_auth.verify_token", return_value=claims1):
            res = g_client.post(
                "/api/auth/google",
                json={"credential": "fake-token-1", "role": "user"},
                headers=self._headers(),
            )
        self.assertEqual(res.status_code, 201)

        sec = g_client.get("/api/auth/sessions").get_json()
        self.assertFalse(sec["hasPassword"])
        self.assertTrue(sec["googleLinked"])

        # Wrong or missing confirmEmail rejected with 403 field=confirmEmail
        bad_del = g_client.delete("/api/me", json={"confirmEmail": "wrong@example.test"}, headers=self._headers())
        self.assertEqual(bad_del.status_code, 403)
        self.assertEqual(bad_del.get_json().get("field"), "confirmEmail")
        self.assertEqual(g_client.get("/api/auth/me").status_code, 200)

        # Matching confirmEmail deletes account and clears session
        ok_del = g_client.delete("/api/me", json={"confirmEmail": "  GOOGLE1@example.test "}, headers=self._headers())
        self.assertEqual(ok_del.status_code, 204)
        self.assertEqual(g_client.get("/api/auth/me").status_code, 401)

        # 2) Google account sets initial password -> requires password for deletion afterwards
        g2 = self.app.test_client()
        claims2 = {"sub": "google-sub-2", "email": "google2@example.test", "name": "Google İki"}
        with patch("google_auth.verify_token", return_value=claims2):
            self.assertEqual(
                g2.post("/api/auth/google", json={"credential": "fake-token-2", "role": "user"}, headers=self._headers()).status_code,
                201,
            )

        set_pw = g2.put("/api/me/password", json={"newPassword": "GoogleSetPassword1"}, headers=self._headers())
        self.assertEqual(set_pw.status_code, 200)
        self.assertTrue(g2.get("/api/auth/sessions").get_json()["hasPassword"])

        # Email confirmation alone is no longer accepted once a password exists
        email_only = g2.delete("/api/me", json={"confirmEmail": "google2@example.test"}, headers=self._headers())
        self.assertEqual(email_only.status_code, 403)
        self.assertEqual(email_only.get_json().get("field"), "password")

        # Password login AND password-confirmed deletion both succeed
        login_check = self.app.test_client()
        self.assertEqual(
            login_check.post(
                "/api/auth/login",
                json={"email": "google2@example.test", "password": "GoogleSetPassword1"},
                headers=self._headers(),
            ).status_code,
            200,
        )
        self.assertEqual(
            g2.delete("/api/me", json={"password": "GoogleSetPassword1"}, headers=self._headers()).status_code,
            204,
        )

    def test_suspended_user_is_blocked_on_google_login_and_account_linking(self):
        admin_client = self.app.test_client()
        admin_client.post(
            "/api/auth/register",
            json={"displayName": "Yönetici", "email": "admin@example.test", "password": "AdminPassword1"},
            headers=self._headers(),
        )
        admin_api.make_admin("admin@example.test")

        # Case A: Suspended Google-native user cannot create a session via /api/auth/google
        g_user = self.app.test_client()
        claims_a = {"sub": "sub-suspended-a", "email": "suspended-a@example.test", "name": "Askı A"}
        with patch("google_auth.verify_token", return_value=claims_a):
            reg_a = g_user.post(
                "/api/auth/google",
                json={"credential": "tok-a", "role": "user"},
                headers=self._headers(),
            )
        self.assertEqual(reg_a.status_code, 201)
        uid_a = reg_a.get_json()["id"]

        self.assertEqual(
            admin_client.post(
                f"/api/admin/users/{uid_a}/suspend",
                json={"reason": "Kural ihlali"},
                headers=self._headers(),
            ).status_code,
            200,
        )

        fresh = self.app.test_client()
        with patch("google_auth.verify_token", return_value=claims_a):
            blocked_a = fresh.post(
                "/api/auth/google",
                json={"credential": "tok-a", "role": "user"},
                headers=self._headers(),
            )
        self.assertEqual(blocked_a.status_code, 403)
        self.assertIsNone(blocked_a.headers.get("Set-Cookie"))

        # Case B: Suspended email-registered user cannot bypass suspension or link google_sub
        e_client = self.app.test_client()
        reg_b = e_client.post(
            "/api/auth/register",
            json={"displayName": "Askı B", "email": "suspended-b@example.test", "password": "UserPassword1"},
            headers=self._headers(),
        )
        uid_b = reg_b.get_json()["id"]
        self.assertEqual(
            admin_client.post(
                f"/api/admin/users/{uid_b}/suspend",
                json={"reason": "Spam hesap"},
                headers=self._headers(),
            ).status_code,
            200,
        )

        claims_b = {"sub": "sub-suspended-b", "email": "suspended-b@example.test", "name": "Askı B"}
        with patch("google_auth.verify_token", return_value=claims_b):
            blocked_b = fresh.post(
                "/api/auth/google",
                json={"credential": "tok-b", "role": "user"},
                headers=self._headers(),
            )
        self.assertEqual(blocked_b.status_code, 403)
        with sqlite3.connect(self.db_path) as db:
            google_sub, = db.execute("SELECT google_sub FROM user_accounts WHERE user_id = ?", (uid_b,)).fetchone()
            session_cnt, = db.execute("SELECT COUNT(*) FROM sessions WHERE user_id = ?", (uid_b,)).fetchone()
        self.assertIsNone(google_sub)
        self.assertEqual(session_cnt, 0)

        # Unsuspending restores Google login
        self.assertEqual(
            admin_client.post(f"/api/admin/users/{uid_a}/unsuspend", json={}, headers=self._headers()).status_code,
            200,
        )
        with patch("google_auth.verify_token", return_value=claims_a):
            restored = fresh.post(
                "/api/auth/google",
                json={"credential": "tok-a", "role": "user"},
                headers=self._headers(),
            )
        self.assertEqual(restored.status_code, 200)

    def test_profile_ui_wires_name_password_and_passwordless_delete_controls(self):
        store_src = (ROOT / "saved-store.js").read_text(encoding="utf-8")
        account_src = (ROOT / "account.js").read_text(encoding="utf-8")
        self.assertIn("updateProfile", store_src)
        self.assertIn("updatePassword", store_src)
        self.assertIn("data-profile-name-form", account_src)
        self.assertIn("data-profile-password-form", account_src)
        self.assertIn("confirmEmail", account_src)


if __name__ == "__main__":
    unittest.main()
