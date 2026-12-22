"""Tests for reflecting hidden places and place feedback in AI recommendations (#44)."""

import recommend
from test_business_api import BusinessApiCase


class HistoryRecommendationTests(BusinessApiCase):
    def ask(self, message, client=None, **location):
        return self.call("POST", "/api/ai/recommend", {"message": message, **location},
                         client=client, expect=200)[1]

    def test_hidden_business_is_completely_excluded_including_from_gemini(self):
        user = self.register("gizle@example.com")
        # Market 10 (Durak Market) is normally #1 near (39.9209, 32.8402).
        before = self.ask("market", client=user, latitude=39.9209, longitude=32.8402)
        self.assertEqual(before["recommendations"][0]["business"]["id"], 10)

        self.call("PUT", "/api/me/hidden/10", client=user, expect=200)
        after = self.ask("market", client=user, latitude=39.9209, longitude=32.8402)
        ids = [r["business"]["id"] for r in after["recommendations"]]
        self.assertNotIn(10, ids)
        self.assertTrue(ids)

        # Guest still sees business 10 unchanged.
        guest = self.ask("market", latitude=39.9209, longitude=32.8402)
        self.assertEqual(guest["recommendations"][0]["business"]["id"], 10)

        # Hide all demo markets -> empty recommendations with graceful intro.
        market_category = next(c["id"] for c in self.get("/api/categories") if c["name"] == "Market")
        for market in self.get(f"/api/businesses?categoryId={market_category}"):
            if market["id"] != 10:
                self.call("PUT", f"/api/me/hidden/{market['id']}", client=user, expect=200)
        empty = self.ask("market", client=user, latitude=39.9209, longitude=32.8402)
        self.assertEqual(empty["recommendations"], [])
        self.assertIn("bulamadım", empty["intro"])

    def test_dislike_downranks_but_keeps_candidate_and_non_taste_reasons_do_not_penalize(self):
        user = self.register("dislike@example.com")
        loc = {"latitude": 39.9281, "longitude": 32.8555}  # right at Mavi Kafe (id=1)
        before_ids = [r["business"]["id"] for r in self.ask("kafe", client=user, **loc)["recommendations"]]
        self.assertEqual(before_ids[0], 1)

        # 👎 with non-taste reason 'closed' does NOT penalize taste ranking.
        self.call("POST", "/api/feedback", {"businessId": 1, "value": -1, "reasons": ["closed"]},
                  client=user, expect=201)
        closed_ids = [r["business"]["id"] for r in self.ask("kafe", client=user, **loc)["recommendations"]]
        self.assertEqual(closed_ids[0], 1)

        # 👎 with taste reason 'crowded' noticeably downranks Mavi Kafe without removing it.
        self.call("POST", "/api/feedback", {"businessId": 1, "value": -1, "reasons": ["crowded"]},
                  client=user, expect=201)
        after_ids = [r["business"]["id"] for r in self.ask("kafe", client=user, **loc)["recommendations"]]
        self.assertIn(1, after_ids)
        self.assertGreater(after_ids.index(1), 0)

        # Reset all history restores original ranking.
        self.call("DELETE", "/api/me/feedback", {"confirm": True}, client=user, expect=204)
        restored_ids = [r["business"]["id"] for r in self.ask("kafe", client=user, **loc)["recommendations"]]
        self.assertEqual(restored_ids, before_ids)

    def test_positive_reasons_boost_similar_places_and_forget_reason_clears_effect(self):
        # Create two restaurants at identical coordinates: one with sea_view, one without.
        owner_plain = self.register("plain@example.com", role="business")
        owner_view = self.register("view@example.com", role="business")
        plain = self.create_business(owner_plain, name="Sade Restoran", categoryId=1,
                                     latitude=39.850, longitude=32.750, amenities=["card"])
        scenic = self.create_business(owner_view, name="Manzaralı Restoran", categoryId=1,
                                      latitude=39.850, longitude=32.750, amenities=["card", "sea_view"])

        user = self.register("positive@example.com")
        loc = {"latitude": 39.850, "longitude": 32.750}

        # Before feedback: tie broken by id -> plain before scenic.
        before = self.ask("restoran", client=user, **loc)
        self.assertLess(
            [r["business"]["id"] for r in before["recommendations"]].index(plain["id"]),
            [r["business"]["id"] for r in before["recommendations"]].index(scenic["id"]),
        )

        # User likes Teras Kafe (id=5) with reason 'view'.
        self.call("POST", "/api/feedback", {"businessId": 5, "value": 1, "reasons": ["view"]},
                  client=user, expect=201)
        liked = self.ask("restoran", client=user, **loc)
        self.assertEqual(liked["recommendations"][0]["business"]["id"], scenic["id"])
        self.assertIn("manzaralı", liked["recommendations"][0]["reason"].lower())

        # "Bunu unut" removes 'view' reason -> scenic no longer boosted above plain.
        self.call("DELETE", "/api/me/insights/reasons/view", client=user, expect=204)
        forgotten = self.ask("restoran", client=user, **loc)
        self.assertEqual(forgotten["recommendations"][0]["business"]["id"], plain["id"])

    def test_expensive_reason_penalizes_high_price_places(self):
        owner_high = self.register("pahali@example.com", role="business")
        owner_low = self.register("uygun@example.com", role="business")
        high = self.create_business(owner_high, name="Pahalı Restoran", categoryId=1,
                                    latitude=39.850, longitude=32.750, amenities=["card"])
        self.call("POST", "/api/my/menu", {"section": "Ana", "name": "Biftek", "price": 600},
                  client=owner_high, expect=201)
        low = self.create_business(owner_low, name="Uygun Restoran", categoryId=1,
                                   latitude=39.850, longitude=32.750, amenities=["card"])
        self.call("POST", "/api/my/menu", {"section": "Ana", "name": "Pilav", "price": 100},
                  client=owner_low, expect=201)

        user = self.register("fiyat@example.com")
        self.call("POST", "/api/feedback", {"businessId": 7, "value": -1, "reasons": ["expensive"]},
                  client=user, expect=201)
        res = self.ask("restoran", client=user, latitude=39.850, longitude=32.750)
        ids = [r["business"]["id"] for r in res["recommendations"]]
        self.assertEqual(ids[0], low["id"])
        self.assertLess(ids.index(low["id"]), ids.index(high["id"]))

        # Verify testable ranking weight constants are exposed.
        self.assertGreater(recommend.DISLIKE_PENALTY, 0)
        self.assertGreater(recommend.LIKE_BONUS, 0)
        self.assertGreater(recommend.REASON_SIMILARITY_BONUS, 0)
        self.assertGreater(recommend.EXPENSIVE_PRICE_PENALTY, 0)
