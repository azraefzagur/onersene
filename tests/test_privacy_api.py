import json
import sqlite3

from test_auth_api import AccountApiCase, PASSWORD, SIGNUP, without_scrypt


class PrivacyApiTests(AccountApiCase):
    def named_user(self, email, name):
        status, user, headers = self.request("POST", "/api/auth/register", {
            **SIGNUP, "email": email, "displayName": name,
        })
        self.assertEqual(status, 201)
        return user, headers["Set-Cookie"].split(";", 1)[0]

    def seed(self):
        user, cookie = self.named_user("self@example.test", "Veri sahibi")
        other, other_cookie = self.named_user("private@example.test", "Saklı Ad")
        tokens = ["view-token-1", "edit-token-1", "view-token-2", "edit-token-2"]
        now = "2026-01-01T00:00:00+00:00"
        # Seed legacy list tables directly to ensure export and deletion still handle pre-existing data.
        db = sqlite3.connect(self.db_path)
        try:
            with db:
                owned_id = db.execute(
                    """INSERT INTO lists (owner_id, name, visibility, is_collaborative, view_token, edit_token, created_at, updated_at)
                       VALUES (?, 'İlk liste', 'private', 1, ?, ?, ?, ?)""",
                    (user["id"], tokens[0], tokens[1], now, now),
                ).lastrowid
                joined_id = db.execute(
                    """INSERT INTO lists (owner_id, name, visibility, is_collaborative, view_token, edit_token, created_at, updated_at)
                       VALUES (?, 'İkinci liste', 'private', 1, ?, ?, ?, ?)""",
                    (other["id"], tokens[2], tokens[3], now, now),
                ).lastrowid
                db.executemany(
                    "INSERT INTO list_members (list_id, user_id, role, joined_at) VALUES (?, ?, 'editor', ?)",
                    [(owned_id, other["id"], now), (joined_id, user["id"], now)],
                )
                db.executemany(
                    "INSERT INTO list_items (list_id, business_id, added_by, position, note, added_at) VALUES (?, ?, ?, ?, ?, ?)",
                    [
                        (owned_id, 1, user["id"], 0, "Kendi notum", now),
                        (owned_id, 2, other["id"], 1, "Başka üyenin gizli notu", now),
                        (joined_id, 3, user["id"], 0, "Benim ortak katkım", now),
                    ],
                )
                db.executemany(
                    "INSERT INTO list_votes (list_id, business_id, user_id, created_at) VALUES (?, ?, ?, ?)",
                    [(owned_id, 1, other["id"], now), (joined_id, 3, user["id"], now), (joined_id, 3, other["id"], now)],
                )
        finally:
            db.close()

        self.request("PUT", "/api/me/preferences", {"budget": "mid"}, cookie=cookie)
        self.request("PUT", "/api/me/saved/1", {"status": "favorite"}, cookie=cookie)
        self.request("PUT", "/api/me/saved/3", {"status": "want"}, cookie=other_cookie)
        _, visit, _ = self.request("POST", "/api/visits", {"businessId": 1, "source": "directions"}, cookie=cookie)
        self.request("POST", f"/api/me/feedback-prompts/{visit['id']}/dismiss", cookie=cookie)
        self.request("POST", "/api/feedback", {"businessId": 1, "value": 1, "reasons": ["quiet"]}, cookie=cookie)
        self.request("PUT", "/api/me/hidden/2", cookie=cookie)
        return user, cookie, other, other_cookie, owned_id, joined_id, tokens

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
        self.assertEqual(owned_list["id"], owned)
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
        self.assertEqual(self.request("GET", "/api/auth/me", cookie=other_cookie)[1], other)
        self.assertEqual(self.request("GET", "/api/me/saved", cookie=other_cookie)[1][0]["businessId"], 3)
        db = sqlite3.connect(self.db_path)
        try:
            self.assertIsNone(db.execute("SELECT 1 FROM lists WHERE id = ?", (owned,)).fetchone())
            survivor = db.execute("SELECT business_id, added_by FROM list_items WHERE list_id = ?", (joined,)).fetchall()
            self.assertEqual(survivor, [(3, None)])
            votes = db.execute("SELECT COUNT(*) FROM list_votes WHERE list_id = ?", (joined,)).fetchone()
            self.assertEqual(votes, (1,))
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
        finally:
            db.close()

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
