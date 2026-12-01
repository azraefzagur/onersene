import json
import sqlite3

from test_auth_api import PASSWORD, SIGNUP, without_scrypt
from test_lists_api import ListApiCase


class PrivacyApiTests(ListApiCase):
    def named_user(self, email, name):
        status, user, headers = self.request("POST", "/api/auth/register", {
            **SIGNUP, "email": email, "displayName": name,
        })
        self.assertEqual(status, 201)
        return user, headers["Set-Cookie"].split(";", 1)[0]

    def seed(self):
        user, cookie = self.named_user("self@example.test", "Veri sahibi")
        other, other_cookie = self.named_user("private@example.test", "Saklı Ad")
        owned = self.create_list(cookie, "İlk liste")
        joined = self.create_list(other_cookie, "İkinci liste")
        tokens = []
        for path, owner_cookie, editor_cookie in ((owned, cookie, other_cookie), (joined, other_cookie, cookie)):
            self.assertEqual(self.request("PUT", path, {"isCollaborative": True}, cookie=owner_cookie)[0], 200)
            detail = self.request("GET", path, cookie=owner_cookie)[1]
            tokens.extend([detail["viewToken"], detail["editToken"]])
            invite = f"/api/shared/{detail['editToken']}/join"
            self.assertEqual(self.request("POST", invite, cookie=editor_cookie)[0], 200)

        self.add_item(cookie, owned, 1, "Kendi notum")
        self.add_item(other_cookie, owned, 2, "Başka üyenin gizli notu")
        self.add_item(cookie, joined, 3, "Benim ortak katkım")
        for path, item, voter in ((owned, 1, other_cookie), (joined, 3, cookie), (joined, 3, other_cookie)):
            self.assertEqual(self.request("POST", f"{path}/items/{item}/vote", cookie=voter)[0], 201)

        self.request("PUT", "/api/me/preferences", {"budget": "mid"}, cookie=cookie)
        self.request("PUT", "/api/me/saved/1", {"status": "favorite"}, cookie=cookie)
        self.request("PUT", "/api/me/saved/3", {"status": "want"}, cookie=other_cookie)
        _, visit, _ = self.request("POST", "/api/visits", {"businessId": 1, "source": "directions"}, cookie=cookie)
        self.request("POST", f"/api/me/feedback-prompts/{visit['id']}/dismiss", cookie=cookie)
        self.request("POST", "/api/feedback", {"businessId": 1, "value": 1, "reasons": ["quiet"]}, cookie=cookie)
        self.request("PUT", "/api/me/hidden/2", cookie=cookie)
        return user, cookie, other, other_cookie, owned, joined, tokens

    def test_complete_export_excludes_other_authors_identity_notes_and_secrets(self):
        user, cookie, _, other_cookie, owned, _, tokens = self.seed()
        with sqlite3.connect(self.db_path) as db:
            password_hash, = db.execute("SELECT password_hash FROM users WHERE id = ?", (user["id"],)).fetchone()
            session_hashes = [row[0] for row in db.execute("SELECT token_hash FROM sessions")]
            values = [(user["id"], 1, "manual", f"2000-01-01T00:{minute:02d}:00+00:00")
                      for minute in range(60)]
            db.executemany("INSERT INTO visits (user_id,business_id,source,created_at) VALUES (?,?,?,?)", values * 2)
        status, doc, headers = self.request("GET", "/api/me/export", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Disposition"], 'attachment; filename="onersene-verilerim.json"')
        self.assertEqual({key: doc["account"][key] for key in user}, user)
        self.assertTrue(doc["account"]["createdAt"])
        self.assertTrue(doc["exportedAt"])
        self.assertEqual(doc["preferences"]["budget"], "mid")
        self.assertEqual(doc["saved"][0]["status"], "favorite")
        owned_list, = doc["ownedLists"]
        self.assertEqual(owned_list["id"], int(owned.rsplit("/", 1)[1]))
        self.assertEqual(owned_list["items"][0]["note"], "Kendi notum")
        self.assertEqual(set(owned_list["items"][1]), {"businessId", "business", "available"})
        self.assertEqual(doc["memberships"], [{"name": "İkinci liste", "role": "editor"}])
        self.assertEqual(doc["itemsAddedToOtherLists"][0]["note"], "Benim ortak katkım")
        self.assertEqual([vote["businessId"] for vote in doc["votes"]], [3])
        self.assertEqual(len(doc["visits"]), 121)
        self.assertEqual(doc["feedback"][0]["reasons"], ["quiet"])
        self.assertEqual(doc["hidden"][0]["businessId"], 2)
        self.assertIn(doc["dismissedPrompts"][0], {visit["id"] for visit in doc["visits"]})
        serialized = json.dumps(doc, ensure_ascii=False)
        for value in ["Saklı Ad", "private@example.test", "Başka üyenin gizli notu", "password_hash",
                      "token_hash", "viewToken", "editToken", "sessions", password_hash,
                      cookie.split("=", 1)[1], other_cookie.split("=", 1)[1], *tokens, *session_hashes]:
            self.assertNotIn(value, serialized)

    def test_delete_cascades_preserves_other_account_and_anonymizes_contribution(self):
        user, cookie, other, other_cookie, owned, joined, _ = self.seed()
        _, _, headers = self.request("POST", "/api/auth/login", {**SIGNUP, "email": user["email"]})
        second_cookie = headers["Set-Cookie"].split(";", 1)[0]
        status, _, headers = self.request("DELETE", "/api/me", {"password": PASSWORD}, cookie=cookie)
        self.assertEqual(status, 204)
        self.assertIn("Max-Age=0", headers["Set-Cookie"])
        for old_cookie in (cookie, second_cookie):
            self.assertEqual(self.request("GET", "/api/auth/me", cookie=old_cookie)[0], 401)
        self.assertEqual(self.request("GET", owned, cookie=other_cookie)[0], 404)
        self.assertEqual(self.request("GET", "/api/auth/me", cookie=other_cookie)[1], other)
        self.assertEqual(self.request("GET", "/api/me/saved", cookie=other_cookie)[1][0]["businessId"], 3)
        survivor, = self.request("GET", joined, cookie=other_cookie)[1]["items"]
        self.assertEqual((survivor["businessId"], survivor["addedByName"], survivor["votes"]), (3, None, 1))
        with sqlite3.connect(self.db_path) as db:
            remaining = db.execute("SELECT id FROM users").fetchall()
            self.assertEqual(remaining, [(other["id"],)])
            for table, column in (
                ("sessions", "user_id"), ("saved_places", "user_id"), ("user_preferences", "user_id"),
                ("lists", "owner_id"), ("list_members", "user_id"), ("list_votes", "user_id"),
                ("visits", "user_id"), ("place_feedback", "user_id"), ("hidden_businesses", "user_id"),
                ("dismissed_prompts", "user_id"), ("list_items", "added_by"),
            ):
                with self.subTest(table=table):
                    self.assertIsNone(db.execute(f"SELECT 1 FROM {table} WHERE {column} = ?", (user["id"],)).fetchone())
            self.assertEqual(db.execute("SELECT added_by FROM list_items").fetchall(), [(None,)])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM feedback_reasons").fetchone(), (0,))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_delete_uses_the_login_rate_limit(self):
        _, cookie = self.signup()
        wrong = {"password": "Wrong1234"}
        for _ in range(4):
            self.assertEqual(self.request("DELETE", "/api/me", wrong, cookie=cookie)[:2],
                             (403, {"message": "Şifre doğrulanamadı", "field": "password"}))
        self.assertEqual(self.request("POST", "/api/auth/login", {**SIGNUP, **wrong})[0], 401)
        self.assertEqual(self.request("DELETE", "/api/me", {"password": PASSWORD}, cookie=cookie)[0], 429)
        self.assertEqual(self.request("GET", "/api/auth/me", cookie=cookie)[0], 200)

    def test_access_and_unsupported_scrypt_account(self):
        self.assertEqual(self.request("GET", "/api/me/export")[0], 401)
        self.assertEqual(self.request("DELETE", "/api/me", {"password": PASSWORD})[0], 401)
        _, cookie = self.signup()
        self.assertEqual(self.request("DELETE", "/api/me", {"password": PASSWORD}, cookie=cookie, csrf=False)[0], 403)
        with sqlite3.connect(self.db_path) as db:
            db.execute("UPDATE users SET password_hash = 'scrypt$16384$8$1$00$00'")
        with without_scrypt():
            self.assertEqual(self.request("DELETE", "/api/me", {"password": PASSWORD}, cookie=cookie)[0], 503)
        self.assertEqual(self.request("GET", "/api/auth/me", cookie=cookie)[0], 200)

    def test_login_removes_only_own_expired_sessions(self):
        first, _ = self.signup()
        second, _ = self.signup("other@example.test")
        with sqlite3.connect(self.db_path) as db:
            db.executemany("INSERT INTO sessions (user_id, token_hash, created_at, expires_at) VALUES (?, ?, ?, ?)",
                           [(first["id"], "expired-first", "2000", "2000"),
                            (second["id"], "expired-second", "2000", "2000")])
        self.assertEqual(self.request("POST", "/api/auth/login", SIGNUP)[0], 200)
        with sqlite3.connect(self.db_path) as db:
            rows = db.execute("SELECT token_hash FROM sessions WHERE expires_at = '2000'").fetchall()
        self.assertEqual(rows, [("expired-second",)])
