import sqlite3

from test_auth_api import AccountApiCase


class InsightsApiTests(AccountApiCase):
    path = "/api/me/insights"

    def rate(self, cookie, business, reasons, value=1):
        self.assertEqual(self.request("POST", "/api/feedback", {
            "businessId": business, "value": value, "reasons": reasons,
        }, cookie=cookie)[0], 201)

    def insights(self, cookie):
        status, data, _ = self.request("GET", self.path, cookie=cookie)
        self.assertEqual(status, 200)
        return data

    def test_minimum_threshold_and_latest_feedback_per_business(self):
        _, cookie = self.signup()
        self.rate(cookie, 1, ["quiet"])
        self.assertEqual(self.insights(cookie)["likes"], [])
        self.rate(cookie, 1, ["quiet"])
        self.assertEqual(self.insights(cookie)["likes"], [])
        self.rate(cookie, 2, ["quiet"])
        self.assertEqual(self.insights(cookie)["likes"], [{"code": "quiet", "label": "Sessizdi", "count": 2}])
        self.rate(cookie, 1, ["crowded"], -1)
        self.rate(cookie, 3, ["crowded"], -1)
        data = self.insights(cookie)
        self.assertEqual(data["likes"], [])
        self.assertEqual(data["dislikes"], [{"code": "crowded", "label": "Kalabalıktı", "count": 2}])
        self.assertEqual(data["totals"]["feedback"], 5)

    def test_reason_order_tie_and_top_five(self):
        _, cookie = self.signup()
        self.rate(cookie, 1, ["quiet", "fast_service", "good_price", "view", "work_friendly"])
        self.rate(cookie, 2, ["quiet", "fast_service", "good_price", "tasty", "work_friendly"])
        self.rate(cookie, 3, ["quiet", "view", "tasty"])
        likes = self.insights(cookie)["likes"]
        self.assertEqual([(row["code"], row["count"]) for row in likes],
                         [("quiet", 3), ("fast_service", 2), ("good_price", 2), ("tasty", 2), ("view", 2)])

    def test_favorite_categories_preferences_and_missing_business(self):
        user, cookie = self.signup()
        for business in (1, 2, 4):
            self.request("PUT", f"/api/me/saved/{business}", {"status": "favorite"}, cookie=cookie)
        self.request("PUT", "/api/me/saved/3", {"status": "want"}, cookie=cookie)
        self.request("PUT", "/api/me/preferences", {"budget": "mid", "diet": ["vegan"]}, cookie=cookie)
        with sqlite3.connect(self.db_path) as db:
            db.execute("INSERT INTO saved_places VALUES (?,999,'favorite','','2000-01-01')", (user["id"],))
        data = self.insights(cookie)
        self.assertEqual(data["favoriteCategories"], [
            {"categoryId": 2, "name": "Kafe", "count": 2},
            {"categoryId": 1, "name": "Restoran", "count": 1},
        ])
        self.assertEqual(data["preferences"], {"budget": "mid", "ambience": None, "diet": ["vegan"]})
        self.assertEqual(data["totals"]["saved"], 5)

    def test_forget_keeps_feedback_and_preserves_other_users(self):
        _, cookie = self.signup()
        _, other = self.signup("other@example.test")
        for current in (cookie, other):
            for business in (1, 2):
                self.rate(current, business, ["quiet", "view"])
        path = self.path + "/reasons/quiet"
        self.assertEqual(self.request("DELETE", path, cookie=cookie)[0], 204)
        self.assertEqual([row["code"] for row in self.insights(cookie)["likes"]], ["view"])
        self.assertEqual(self.insights(cookie)["totals"]["feedback"], 2)
        self.assertEqual([row["code"] for row in self.insights(other)["likes"]], ["quiet", "view"])
        self.assertEqual(self.request("DELETE", self.path + "/reasons/invalid", cookie=cookie)[0], 400)

    def test_reset_requires_true_and_preserves_unrelated_data(self):
        _, cookie = self.signup()
        _, other = self.signup("other@example.test")
        self.request("PUT", "/api/me/preferences", {"budget": "low"}, cookie=cookie)
        self.request("PUT", "/api/me/saved/1", {"status": "want"}, cookie=cookie)
        self.request("PUT", "/api/me/hidden/2", cookie=cookie)
        for current in (cookie, other):
            _, visit, _ = self.request("POST", "/api/visits", {"businessId": 1, "source": "directions"}, cookie=current)
            self.request("POST", f"/api/me/feedback-prompts/{visit['id']}/dismiss", cookie=current)
            self.rate(current, 1, ["quiet"])
        path = "/api/me/feedback"
        for data in (None, {}, {"confirm": False}, {"confirm": 1}):
            status, body, _ = self.request("DELETE", path, data, cookie=cookie)
            self.assertEqual((status, body["field"]), (400, "confirm"))
        self.assertEqual(self.request("DELETE", path, {"confirm": True}, cookie=cookie)[0], 204)
        self.assertEqual(self.insights(cookie)["totals"], {"saved": 1, "visits": 0, "feedback": 0})
        self.assertEqual(self.insights(other)["totals"], {"saved": 0, "visits": 1, "feedback": 1})
        self.assertEqual(self.request("GET", "/api/me/preferences", cookie=cookie)[1]["budget"], "low")
        self.assertEqual(self.request("GET", "/api/me/hidden", cookie=cookie)[1][0]["businessId"], 2)
        with sqlite3.connect(self.db_path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM dismissed_prompts").fetchone(), (1,))

    def test_guest_and_csrf(self):
        paths = (("GET", self.path), ("DELETE", self.path + "/reasons/quiet"), ("DELETE", "/api/me/feedback"))
        for method, path in paths:
            self.assertEqual(self.request(method, path)[0], 401)
        _, cookie = self.signup()
        for method, path in paths[1:]:
            self.assertEqual(self.request(method, path, {"confirm": True}, cookie=cookie, csrf=False)[0], 403)
