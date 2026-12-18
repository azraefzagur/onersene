from test_business_api import BusinessApiCase
from storage import connect


class SavedCampaignTests(BusinessApiCase):
    path = "/api/me/saved-campaigns"

    def test_private_and_idempotent(self):
        first = self.register("a@example.com")
        second = self.register("b@example.com")
        cid = self.get("/api/campaigns")[0]["id"]
        item = f"{self.path}/{cid}"
        for method, url in (("GET", self.path), ("PUT", item), ("DELETE", item)):
            self.call(method, url, expect=401)
        self.call("PUT", item, client=first, csrf=False, expect=403)
        self.call("PUT", item, {"userId": 9}, client=first, expect=400)
        for _ in range(2):
            self.call("PUT", item, client=first, expect=204)
        self.assertEqual(self.get(self.path + "?userId=1", second), [])
        self.call("DELETE", item, client=second, expect=204)
        self.assertEqual([c["id"] for c in self.get(self.path, first)], [cid])
        self.assertEqual(self.get("/api/me/export", first)["savedCampaigns"][0]["campaignId"], cid)
        self.call("DELETE", item, client=first, expect=204)
        self.assertEqual(self.get(self.path, first), [])
        self.call("PUT", self.path + "/987654321", client=first, expect=404)

    def test_dashboard_counts_distinct_current_saves(self):
        owner = self.register("owner@example.com", role="business")
        place = self.create_business(owner)
        path = "/api/me/saved/" + str(place["id"])
        reader = self.register("reader@example.com")
        for status in ("want", "favorite"):
            self.call("PUT", path, {"status": status}, client=reader, expect=200)
        self.assertEqual(self.get("/api/my/dashboard", owner)["savedCount"], 1)
        self.call("DELETE", path, client=reader, expect=204)
        self.assertEqual(self.get("/api/my/dashboard", owner)["savedCount"], 0)

    def test_expired_and_deleted(self):
        owner = self.register("owner@example.com", role="business")
        self.create_business(owner)
        user = self.register("reader@example.com")
        _, row = self.call("POST", "/api/my/campaigns", {"title": "Bir kahve"}, client=owner, expect=201)
        cid = row["id"]
        item = f"{self.path}/{cid}"
        self.call("PUT", item, client=user, expect=204)
        self.assertEqual(self.get(self.path, user)[0]["title"], "Bir kahve")
        with connect() as db:
            db.execute("UPDATE campaigns SET starts_on='2020-01-01', ends_on='2020-01-02' WHERE id=?", (cid,))
        self.assertEqual(self.get(self.path, user), [])
        self.call("PUT", item, client=user, expect=404)
        self.call("DELETE", f"/api/my/campaigns/{cid}", client=owner, expect=204)
        self.assertEqual(self.get("/api/me/export", user)["savedCampaigns"], [])
