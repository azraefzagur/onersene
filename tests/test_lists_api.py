import io
import sqlite3
from contextlib import redirect_stderr

from storage import MIGRATIONS
from test_auth_api import AccountApiCase


class ListApiCase(AccountApiCase):
    def create_list(self, cookie, name="Gezi", visibility="private"):
        status, body, _ = self.request("POST", "/api/lists", {
            "name": name, "visibility": visibility,
        }, cookie=cookie)
        self.assertEqual(status, 201)
        return f"/api/lists/{body['id']}"

    def add_item(self, cookie, path, business_id, note=""):
        response = self.request("POST", path + "/items", {"businessId": business_id, "note": note}, cookie=cookie)
        self.assertEqual(response[0], 201)
        return response[1]


class ListsApiTests(ListApiCase):
    def test_list_crud_and_validation(self):
        _, owner = self.signup()
        path = self.create_list(owner, "  Hafta sonu  ")
        for field, payload in (("name", {"name": " "}), ("visibility", {"visibility": "public"})):
            status, body, _ = self.request("PUT", path, payload, cookie=owner)
            self.assertEqual((status, body["field"]), (400, field))
        status, body, _ = self.request("GET", path, cookie=owner)
        self.assertEqual((status, body["name"], body["role"], body["items"]), (200, "Hafta sonu", "owner", []))
        self.assertEqual(self.request("PUT", path, {"name": "Yeni"}, cookie=owner)[1]["name"], "Yeni")
        self.assertEqual(self.request("GET", "/api/lists", cookie=owner)[1][0]["name"], "Yeni")
        self.assertEqual(self.request("DELETE", path, cookie=owner)[0], 204)
        self.assertEqual(self.request("GET", path, cookie=owner)[0], 404)

    def test_item_mutations_and_order(self):
        _, owner = self.signup()
        path = self.create_list(owner)
        for business_id in (1, 2, 3):
            self.add_item(owner, path, business_id)
        for business_id, code in ((1, 409), (999, 404)):
            self.assertEqual(self.request("POST", path + "/items", {"businessId": business_id}, cookie=owner)[0], code)
        for field, data in (("position", {"position": -1}), ("note", {"note": "a" * 501})):
            status, body, _ = self.request("PUT", path + "/items/1", data, cookie=owner)
            self.assertEqual((status, body["field"]), (400, field))
        self.assertEqual(self.request("PUT", path + "/items/3", {"position": 0, "note": "Not"}, cookie=owner)[1]["note"], "Not")
        def positions():
            return [(item["businessId"], item["position"]) for item in self.request("GET", path, cookie=owner)[1]["items"]]
        self.assertEqual(positions(), [(3, 0), (1, 1), (2, 2)])
        self.assertEqual(self.request("DELETE", path + "/items/1", cookie=owner)[0], 204)
        self.assertEqual(positions(), [(3, 0), (2, 1)])

    def test_limits(self):
        user, owner = self.signup()
        path = self.create_list(owner)
        with sqlite3.connect(self.db_path) as db:
            db.executemany(
                """INSERT INTO lists (owner_id, name, visibility, view_token, edit_token, created_at, updated_at)
                   VALUES (?, 'Limit', 'private', ?, ?, 'now', 'now')""",
                ((user["id"], f"view-{index}", f"edit-{index}") for index in range(49)),
            )
            db.executemany(
                "INSERT INTO list_items VALUES (1, ?, ?, ?, '', 'now')",
                ((1000 + index, user["id"], index) for index in range(200)),
            )
        self.assertEqual(self.request("POST", "/api/lists", {"name": "Limit", "visibility": "private"}, cookie=owner)[0], 409)
        self.assertEqual(self.request("POST", path + "/items", {"businessId": 1}, cookie=owner)[0], 409)
        first = self.request("GET", path, cookie=owner)[1]["items"][0]
        self.assertFalse(first["available"])
        self.assertIsNone(first["business"])

    def test_owner_only_csrf_and_guest_access(self):
        _, owner = self.signup()
        _, stranger = self.signup("stranger@example.test")
        path = self.create_list(owner)
        self.add_item(owner, path, 1)
        self.assertEqual(self.request("GET", "/api/lists", cookie=stranger)[1], [])
        for method, suffix, data in (
            ("GET", "", None), ("PUT", "", {"name": "X"}), ("DELETE", "", None),
            ("GET", "/suggest", None), ("POST", "/items", {"businessId": 2}),
            ("PUT", "/items/1", {"position": 0}), ("DELETE", "/items/1", None),
            ("POST", "/share/rotate", None),
        ):
            with self.subTest(method=method, suffix=suffix):
                self.assertEqual(self.request(method, path + suffix, data, cookie=stranger)[0], 404)
                self.assertEqual(self.request(method, path + suffix, data)[0], 401)
        self.assertEqual(self.request("DELETE", path, cookie=owner, csrf=False)[0], 403)

    def test_shared_visibility_public_fields_and_rotation(self):
        self.assertEqual(self.request("GET", "/api/shared/invalid")[0], 404)
        self.assertFalse(self.db_path.exists())
        _, owner = self.signup()
        path = self.create_list(owner)
        self.add_item(owner, path, 1)
        detail = self.request("GET", path, cookie=owner)[1]
        shared = "/api/shared/" + detail["viewToken"]
        self.assertEqual(self.request("GET", shared)[0], 404)
        self.request("PUT", path, {"visibility": "link"}, cookie=owner)
        status, body, _ = self.request("GET", shared)
        self.assertEqual(status, 200)
        self.assertEqual(set(body), {"name", "ownerName", "items"})
        self.assertEqual((body["ownerName"], body["items"][0]["businessId"]), ("Ada", 1))
        self.assertNotIn("email", str(body))
        self.assertNotIn(detail["viewToken"], str(body))
        self.assertEqual(self.request("GET", "/api/shared/" + detail["editToken"])[0], 404)
        tokens = self.request("POST", path + "/share/rotate", cookie=owner)[1]
        self.assertNotEqual(tokens["editToken"], detail["editToken"])
        self.assertEqual(self.request("GET", shared)[0], 404)
        self.assertEqual(self.request("GET", "/api/shared/" + tokens["viewToken"])[0], 200)

    def test_suggestion_branches_recent_places_and_exclusions(self):
        _, owner = self.signup()
        path = self.create_list(owner)
        self.add_item(owner, path, 2)
        self.add_item(owner, path, 1)
        suggestion = path + "/suggest"
        log = io.StringIO()
        with redirect_stderr(log):
            status, nearest, _ = self.request("GET", suggestion + "?lat=41.0351&lng=28.9842", cookie=owner)
        self.assertEqual((status, nearest["business"]["id"]), (200, 2))
        self.assertEqual(nearest["reason"], "Listende sana en yakın yer (0 m)")
        self.assertNotIn("41.0351", log.getvalue())
        top = self.request("GET", suggestion + "?lat=nan&lng=200", cookie=owner)[1]
        self.assertEqual((top["business"]["id"], top["reason"]), (1, "Listendeki en yüksek puanlı yer"))
        self.assertEqual(self.request("GET", suggestion + "?exclude=1", cookie=owner)[1]["business"]["id"], 2)
        self.request("PUT", "/api/me/saved/1", {"status": "visited"}, cookie=owner)
        self.assertEqual(self.request("GET", suggestion, cookie=owner)[1]["business"]["id"], 2)
        self.assertIsNone(self.request("GET", suggestion + "?exclude=2", cookie=owner)[1]["business"])
        with sqlite3.connect(self.db_path) as db:
            db.execute("UPDATE saved_places SET updated_at = '2000-01-01T00:00:00+00:00'")
        self.assertEqual(self.request("GET", suggestion, cookie=owner)[1]["business"]["id"], 1)

    def test_existing_first_migration_database_upgrades(self):
        with sqlite3.connect(self.db_path) as db:
            db.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
            for statement in MIGRATIONS[0][1]:
                db.execute(statement)
            db.execute("INSERT INTO schema_version VALUES (1)")
            db.execute("INSERT INTO users VALUES (1, 'initial@example.test', 'hash', 'İlk', 'now')")
            before = db.execute("SELECT name, sql FROM sqlite_master ORDER BY name").fetchall()
        _, owner = self.signup()
        self.create_list(owner)
        with sqlite3.connect(self.db_path) as db:
            tables = dict(db.execute("SELECT name, sql FROM sqlite_master"))
            self.assertEqual([(name, tables[name]) for name, _ in before], before)
            self.assertEqual(db.execute("SELECT display_name FROM users WHERE id = 1").fetchone(), ("İlk",))
            self.assertIsNotNone(db.execute("SELECT 1 FROM schema_version WHERE version = 2").fetchone())
