import os
import sqlite3
from datetime import timedelta
from unittest.mock import patch

from storage import MIGRATIONS, timestamp, utc_now
from test_lists_api import ListApiCase


class FeedbackApiTests(ListApiCase):
    def setUp(self):
        super().setUp()
        environment = patch.dict(os.environ, {"ONERSENE_FEEDBACK_DELAY_MINUTES": "0"})
        environment.start()
        self.addCleanup(environment.stop)

    def visit(self, cookie, place=1, source="directions"):
        return self.request("POST", "/api/visits", {"businessId": place, "source": source}, cookie=cookie)[:2]

    def rate(self, cookie, **fields):
        return self.request("POST", "/api/feedback", {"businessId": 1, "value": 1, **fields}, cookie=cookie)[:2]

    def test_visit_deduplication_windows_and_history(self):
        _, cookie = self.signup()
        status, visit = self.visit(cookie)
        self.assertEqual(status, 201)
        self.assertEqual(self.visit(cookie), (200, visit))
        manual = self.visit(cookie, source="manual")
        self.assertEqual(manual[0], 201)
        self.assertEqual(self.visit(cookie, source="manual"), (200, manual[1]))
        with sqlite3.connect(self.db_path) as db:
            db.execute("UPDATE visits SET created_at = ? WHERE id = ?",
                       (timestamp(utc_now() - timedelta(minutes=11)), visit["id"]))
        self.assertEqual(self.visit(cookie)[0], 201)
        history = self.request("GET", "/api/me/visits", cookie=cookie)[1]
        self.assertEqual(len(history), 3)
        self.assertEqual(history[0]["businessName"], "Mavi Kafe")

    def test_prompt_filters_delay_oldest_dismissed_rated_hidden_and_missing(self):
        user, cookie = self.signup()
        with patch.dict(os.environ, {"ONERSENE_FEEDBACK_DELAY_MINUTES": "60"}):
            status, fresh = self.visit(cookie)
            self.assertEqual(status, 201)
            self.assertEqual(self.request("GET", "/api/me/feedback-prompts", cookie=cookie)[1], [])
        self.request("PUT", "/api/me/hidden/2", cookie=cookie)
        self.visit(cookie, 2)
        self.visit(cookie, 3, "manual")
        with sqlite3.connect(self.db_path) as db:
            for place, days in ((999, 2), (4, 8), (5, 1)):
                db.execute("INSERT INTO visits (user_id,business_id,source,created_at) VALUES (?,?,'directions',?)",
                           (user["id"], place, timestamp(utc_now() - timedelta(days=days))))
        url = "/api/me/feedback-prompts"
        oldest = self.request("GET", url, cookie=cookie)[1][0]
        self.assertEqual(oldest["businessId"], 5)
        self.assertEqual(self.request("POST", f"{url}/{oldest['id']}/dismiss", cookie=cookie)[0], 204)
        self.assertEqual(self.request("GET", url, cookie=cookie)[1][0]["id"], fresh["id"])
        self.assertEqual(self.rate(cookie, visitId=fresh["id"])[0], 201)
        self.assertEqual(self.request("GET", url, cookie=cookie)[1], [])

    def test_feedback_validation_dedup_and_user_scope(self):
        _, cookie = self.signup()
        _, other = self.signup("other@example.test")
        visit = self.visit(cookie)[1]["id"]
        for reasons in (["crowded"], ["unknown"], ["quiet","fast_service","good_price","view","work_friendly","tasty"]):
            status, body = self.rate(cookie, reasons=reasons)
            self.assertEqual((status, body["field"]), (400, "reasons"))
        self.assertEqual(self.rate(other, visitId=visit)[0], 404)
        self.assertEqual(self.rate(cookie, visitId=visit, businessId=2)[0], 404)
        status, rated = self.rate(cookie, visitId=visit, reasons=["quiet", "quiet"])
        self.assertEqual((status, rated["reasons"]), (201, ["quiet"]))
        self.assertEqual(self.rate(cookie, visitId=visit)[0], 409)
        path = f"/api/me/feedback/{rated['id']}"
        self.assertEqual(self.request("DELETE", path, cookie=other)[0], 404)
        self.assertEqual(self.request("GET", "/api/me/feedback", cookie=cookie)[1], [rated])
        self.assertEqual(self.request("DELETE", path, cookie=cookie)[0], 204)

    def test_hidden_is_private_and_does_not_change_public_discovery(self):
        _, cookie = self.signup()
        _, other = self.signup("other@example.test")
        path = "/api/me/hidden"
        businesses = self.request("GET", "/api/businesses")[1]
        status, hidden, _ = self.request("PUT", path + "/1", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertTrue(hidden["available"])
        self.assertEqual(self.request("GET", path, cookie=cookie)[1], [hidden])
        self.assertEqual(self.request("GET", path, cookie=other)[1], [])
        self.assertEqual(self.request("GET", "/api/businesses")[1], businesses)
        self.assertEqual(self.request("DELETE", path + "/1", cookie=cookie)[0], 204)
        self.assertEqual(self.request("GET", path, cookie=cookie)[1], [])

    def test_history_import_remaps_ids_and_retry_is_idempotent(self):
        _, cookie = self.signup()
        created = timestamp(utc_now() - timedelta(hours=2))
        body = {
            "saved": {},
            "visits": [{"id": "loc-a", "businessId": 1, "source": "directions", "createdAt": created},
                       {"id": "loc-b", "businessId": 2, "source": "directions", "createdAt": created}],
            "feedback": [{"businessId": 1, "visitId": "loc-a", "value": 1, "reasons": ["quiet"], "createdAt": created}],
            "hidden": [{"businessId": 3, "createdAt": created}],
            "dismissedPrompts": ["loc-b"],
        }
        path = "/api/me/import"
        self.assertEqual(self.request("POST", path, body, cookie=cookie)[1], {
            "imported": 0, "skipped": 0, "importedVisits": 2, "importedFeedback": 1,
            "importedHidden": 1, "importedDismissedPrompts": 1,
        })
        self.assertTrue(all(value == 0 for value in self.request("POST", path, body, cookie=cookie)[1].values()))
        visits = self.request("GET", "/api/me/visits", cookie=cookie)[1]
        rated = self.request("GET", "/api/me/feedback", cookie=cookie)[1]
        self.assertEqual(rated[0]["visitId"], next(item["id"] for item in visits if item["businessId"] == 1))
        self.assertEqual(self.request("GET", "/api/me/feedback-prompts", cookie=cookie)[1], [])

    def test_recent_manual_and_directions_visits_affect_list_suggestions(self):
        _, cookie = self.signup()
        path = self.create_list(cookie)
        for place in (1, 2):
            self.add_item(cookie, path, place)
        self.visit(cookie, 1, "manual")
        self.assertEqual(self.request("GET", path + "/suggest", cookie=cookie)[1]["business"]["id"], 2)
        self.visit(cookie, 2)
        self.assertIsNone(self.request("GET", path + "/suggest", cookie=cookie)[1]["business"])
        with sqlite3.connect(self.db_path) as db:
            db.execute("UPDATE visits SET created_at = '2000-01-01T00:00:00+00:00' WHERE business_id = 1")
        self.assertEqual(self.request("GET", path + "/suggest", cookie=cookie)[1]["business"]["id"], 1)

    def test_access_controls_and_migration_three_upgrade(self):
        for method, path in (("GET", "/api/me/visits"), ("GET", "/api/me/feedback-prompts"),
                             ("GET", "/api/me/feedback"), ("GET", "/api/me/hidden"),
                             ("POST", "/api/visits"), ("POST", "/api/feedback"),
                             ("POST", "/api/me/feedback-prompts/1/dismiss"), ("PUT", "/api/me/hidden/1"),
                             ("DELETE", "/api/me/hidden/1"), ("DELETE", "/api/me/feedback/1")):
            self.assertEqual(self.request(method, path)[0], 401)
            if method != "GET":
                self.assertEqual(self.request(method, path, csrf=False)[0], 403)
        self.assertFalse(self.db_path.exists())
        with sqlite3.connect(self.db_path) as db:
            db.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
            for number, statements in MIGRATIONS[:3]:
                for statement in statements:
                    db.execute(statement)
                db.execute("INSERT INTO schema_version VALUES (?)", (number,))
            before = dict(db.execute("SELECT name, sql FROM sqlite_master"))
        _, cookie = self.signup()
        self.assertEqual(self.visit(cookie)[0], 201)
        with sqlite3.connect(self.db_path) as db:
            after = dict(db.execute("SELECT name, sql FROM sqlite_master"))
            self.assertEqual({name: after[name] for name in before}, before)
            self.assertEqual(db.execute("SELECT MAX(version) FROM schema_version").fetchone(), (MIGRATIONS[-1][0],))
