from unittest.mock import patch
import admin_api
from test_auth_api import AccountApiCase, SIGNUP


class AdminLoginTab(AccountApiCase):
    def test_password(self):
        self.signup()
        body = dict(SIGNUP, adminLogin=True)
        status, _, headers = self.request("POST", "/api/auth/login", body)
        self.assertEqual(status, 403)
        self.assertNotIn("Set-Cookie", headers)
        admin_api.make_admin(SIGNUP["email"])
        status, user, headers = self.request("POST", "/api/auth/login", body)
        self.assertEqual((status, user["role"]), (200, "admin"))
        self.assertIn("Set-Cookie", headers)

    def test_google_existing_only(self):
        claims = dict(sub="tabtest", name="Test", email="tab@example.test")
        body = dict(credential="fixture", role="admin")
        with patch("google_auth.verify_token", return_value=claims):
            def login(role):
                return self.request("POST", "/api/auth/google", dict(body, role=role))
            self.assertEqual(login("admin")[0], 403)
            self.assertEqual(login("user")[0], 201)
            self.assertEqual(login("admin")[0], 403)
            admin_api.make_admin(claims["email"])
            status, user, _ = login("admin")
            self.assertEqual((status, user["role"]), (200, "admin"))

    def test_admin_only_session(self):
        from storage import connect
        user, existing = self.signup()
        admin_api.make_admin(user["email"])
        with connect() as db:
            db.execute("CREATE TABLE admin_only_users(user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE)")
            db.execute("INSERT INTO admin_only_users VALUES (?)", (user["id"],))
        for role in ("business", "user"):
            status, _, headers = self.request("POST", "/api/auth/login", dict(SIGNUP, role=role))
            self.assertEqual(status, 403)
            self.assertNotIn("Set-Cookie", headers)
        result, data, headers = self.request("POST", "/api/auth/login", dict(SIGNUP, adminLogin=True))
        self.assertEqual(result, 200)
        self.assertTrue(data["adminOnly"])
        for cookie in (existing, headers["Set-Cookie"].split(";")[0]):
            self.assertTrue(self.request("GET", "/api/auth/me", cookie=cookie)[1]["adminOnly"])
            self.assertEqual(self.request("GET", "/api/admin/summary", cookie=cookie)[0], 200)
            self.assertEqual(self.request("GET", "/api/me/saved", cookie=cookie)[0], 403)
        claims = dict(sub="existing", name="Test", email=user["email"])
        with connect() as db:
            db.execute("UPDATE user_accounts SET google_sub='existing' WHERE user_id=?", (user["id"],))
        with patch("google_auth.verify_token", return_value=claims):
            for role in ("business", "user", "admin"):
                status, info, _ = self.request("POST", "/api/auth/google", dict(credential="fixture",role=role))
                self.assertEqual(status, 200 if role == "admin" else 403)
                if role == "admin":
                    self.assertTrue(info["adminOnly"])
        self.signup("other@example.test")
