"""Local HTTP regression tests. Only Google's identity response is simulated."""
from unittest.mock import patch
from test_auth_api import AccountApiCase


class GoogleSessionTests(AccountApiCase):
    def test_google_session_with_json_cookie(self):
        for role in ("user", "business"):
            claims = {"sub": role, "email": role + "@example.com", "name": "Test"}
            with patch("google_auth.verify_token", return_value=claims):
                for expected in (201, 200):
                    status, user, headers = self.request("POST", "/api/auth/google",
                                                         {"role": role, "credential": "fixture"})
                    self.assertEqual(status, expected)
                    self.assertEqual(user["role"], role)
                    session = headers["Set-Cookie"].split(";", 1)[0]
                    state = 'g_state={"i_l":0,"i_ll":1}'
                    for cookies in (state + "; " + session, session + "; " + state):
                        for path in ("/api/me/saved", "/api/me/hidden", "/api/auth/me"):
                            with self.subTest(role=role, path=path, status=status):
                                result, body, _ = self.request("GET", path, cookie=cookies)
                                self.assertEqual(result, 200)
                                if path == "/api/auth/me":
                                    self.assertEqual(body["id"], user["id"])

    def test_reject_duplicate_and_invalid_sessions(self):
        _, session = self.signup()
        for cookie in (session + "; " + session, "other_" + session, session + "!", 'g_state={"i_l":0}'):
            self.assertEqual(self.request("GET", "/api/auth/me", cookie=cookie)[0], 401)
