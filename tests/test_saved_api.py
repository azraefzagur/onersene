import sqlite3
from concurrent.futures import ThreadPoolExecutor

from storage import MIGRATIONS
from test_auth_api import AccountApiCase, SIGNUP


class SavedApiTests(AccountApiCase):
    def test_saved_crud_preserves_note_and_validates_business(self):
        _, cookie = self.signup()
        item = "/api/me/saved/1"
        listing = "/api/me/saved"
        self.assertEqual(self.request("GET", listing, cookie=cookie)[:2], (200, []))
        status, saved, _ = self.request("PUT", item, {"status": "want", "note": "Pencere kenarı"}, cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(
            {key: saved[key] for key in ("businessId", "status", "note", "available")},
            {"businessId": 1, "status": "want", "note": "Pencere kenarı", "available": True},
        )
        self.assertTrue(saved["updatedAt"].endswith("+00:00"))
        _, updated, _ = self.request("PUT", item, {"status": "favorite"}, cookie=cookie)
        self.assertEqual(updated["note"], saved["note"])
        self.assertEqual(updated["status"], "favorite")
        self.assertEqual(self.request("GET", listing, cookie=cookie)[:2], (200, [updated]))
        for _ in range(2):
            self.assertEqual(self.request("DELETE", item, cookie=cookie)[:2], (204, None))
        for verb, body in (("PUT", {"status": "want"}), ("DELETE", None)):
            self.assertEqual(
                self.request(verb, "/api/me/saved/999", body, cookie=cookie)[:2],
                (404, {"message": "İşletme bulunamadı"}),
            )
        for field, data in (("status", {"status": []}), ("note", {"status": "want", "note": "a" * 501})):
            status, error, _ = self.request("PUT", item, data, cookie=cookie)
            self.assertEqual((status, error["field"]), (400, field))

    def test_missing_business_remains_in_saved_list(self):
        user, cookie = self.signup()
        with sqlite3.connect(self.db_path) as db:
            db.execute("INSERT INTO saved_places VALUES (?, 999, 'visited', 'not', '2000-01-01T00:00:00+00:00')", (user["id"],))
        status, records, _ = self.request("GET", "/api/me/saved", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(records[0]["businessId"], 999)
        self.assertFalse(records[0]["available"])
        self.assertEqual(self.request("GET", "/api/me/saved", cookie=cookie)[1], records)

    def test_import_compares_utc_and_skips_invalid_entries(self):
        _, cookie = self.signup()
        self.request("PUT", "/api/me/saved/1", {"status": "want", "note": "sunucu"}, cookie=cookie)
        self.request("PUT", "/api/me/saved/2", {"status": "want", "note": "eski"}, cookie=cookie)
        path = "/api/me/import"
        records = {
            "1": {"status": "favorite", "note": "ezilmemeli", "updatedAt": "2000-01-01T00:00:00Z"},
            "2": {"status": "visited", "note": "yeni", "updatedAt": "2090-01-01T03:00:00+03:00"},
            "3": {"status": "invalid", "note": "", "updatedAt": "2090-01-01T00:00:00Z"},
            "4": {"status": "want", "note": "", "updatedAt": "invalid"},
            "999": {"status": "want", "note": "", "updatedAt": "2090-01-01T00:00:00Z"},
        }
        self.assertEqual(self.request("POST", path, {"saved": records}, cookie=cookie)[:2], (200, {"imported": 1, "skipped": 4}))
        records["2"]["updatedAt"] = "2090-01-01T00:00:00Z"
        records["2"]["note"] = "aynı zamanda eski kayıt kalır"
        self.assertEqual(self.request("POST", path, {"saved": records}, cookie=cookie)[:2], (200, {"imported": 0, "skipped": 5}))
        saved = self.request("GET", "/api/me/saved", cookie=cookie)[1]
        self.assertEqual([(item["status"], item["note"]) for item in saved], [("want", "sunucu"), ("visited", "yeni")])
        self.assertEqual(saved[1]["updatedAt"], "2090-01-01T00:00:00.000000+00:00")

    def test_import_limit(self):
        _, cookie = self.signup()
        records = {str(index): None for index in range(500)}
        path = "/api/me/import"
        self.assertEqual(self.request("POST", path, {"saved": records}, cookie=cookie)[:2], (200, {"imported": 0, "skipped": 500}))
        status, error, _ = self.request("POST", path, {"saved": {**records, "500": None}}, cookie=cookie)
        self.assertEqual((status, error["field"]), (400, "saved"))

    def test_preferences_support_partial_updates_and_validation(self):
        _, cookie = self.signup()
        path = "/api/me/preferences"
        self.assertEqual(self.request("GET", path, cookie=cookie)[:2], (200, {"budget": None, "ambience": None, "diet": []}))
        self.request("PUT", path, {"budget": "mid", "diet": ["vegan"]}, cookie=cookie)
        expected = {"budget": "mid", "ambience": "quiet", "diet": ["vegan"]}
        self.assertEqual(self.request("PUT", path, {"ambience": "quiet"}, cookie=cookie)[:2], (200, expected))
        for field, value in (("budget", "free"), ("ambience", []), ("diet", ["invalid"])):
            status, error, _ = self.request("PUT", path, {field: value}, cookie=cookie)
            self.assertEqual((status, error["field"]), (400, field))
        self.assertEqual(self.request("GET", path, cookie=cookie)[:2], (200, expected))

    def test_private_data_is_scoped_to_session(self):
        for method, path, body in (
            ("GET", "/api/me/saved", None), ("PUT", "/api/me/saved/1", {"status": "want"}),
            ("DELETE", "/api/me/saved/1", None), ("POST", "/api/me/import", {"saved": {}}),
            ("GET", "/api/me/preferences", None), ("PUT", "/api/me/preferences", {}),
        ):
            self.assertEqual(self.request(method, path, body)[:2], (401, {"message": "Oturum açılmadı"}))
        self.assertFalse(self.db_path.exists())
        _, first = self.signup()
        _, second = self.signup("other@example.test")
        self.request("PUT", "/api/me/saved/1", {"status": "want"}, cookie=first)
        self.request("PUT", "/api/me/preferences", {"budget": "high"}, cookie=first)
        self.assertEqual(self.request("GET", "/api/me/saved", cookie=second)[1], [])
        self.assertIsNone(self.request("GET", "/api/me/preferences", cookie=second)[1]["budget"])
        self.assertEqual(self.request("DELETE", "/api/me/saved/1", cookie=second)[0], 204)
        self.assertEqual(len(self.request("GET", "/api/me/saved", cookie=first)[1]), 1)
        self.assertEqual(self.request("DELETE", "/api/me/saved/1", cookie=first, csrf=False)[0], 403)

    def test_first_requests_share_one_migration(self):
        def register(index):
            body = {**SIGNUP, "email": f"first{index}@example.test"}
            return self.request("POST", "/api/auth/register", body)[0]

        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(list(pool.map(register, range(4))), [201] * 4)
        with sqlite3.connect(self.db_path) as db:
            self.assertEqual(
                db.execute("SELECT version FROM schema_version ORDER BY version").fetchall(),
                [(version,) for version, _ in MIGRATIONS],
            )
