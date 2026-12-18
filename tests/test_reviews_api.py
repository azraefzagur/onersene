"""Tests for user business ratings and reviews."""

import os
from pathlib import Path
from unittest.mock import patch

import business_api
from test_business_api import BusinessApiCase


class BusinessReviewTests(BusinessApiCase):
    def setUp(self):
        super().setUp()
        business_api.review_requests.clear()

    def test_review_updates_average_detail_listing_dashboard_and_recommender(self):
        owner_a = self.register("sahip_a@example.com", role="business")
        owner_b = self.register("sahip_b@example.com", role="business")
        # Create two identical markets at the exact same location with no campaigns.
        biz_a = self.create_business(owner_a, name="Market Alfa", categoryId=7,
                                     latitude=39.921, longitude=32.8403, amenities=["card"])
        biz_b = self.create_business(owner_b, name="Market Beta", categoryId=7,
                                     latitude=39.921, longitude=32.8403, amenities=["card"])

        user1 = self.register("u1@example.com")
        user2 = self.register("u2@example.com")

        # User 1 gives Market Beta 5 stars, Market Alfa 1 star.
        status, res = self.call("PUT", f"/api/businesses/{biz_b['id']}/reviews/me",
                                {"rating": 5, "comment": "Çok taze ürünler!"}, client=user1, expect=201)
        self.assertEqual((res["average"], res["count"]), (5.0, 1))
        self.call("PUT", f"/api/businesses/{biz_a['id']}/reviews/me",
                  {"rating": 1, "comment": "Kasa çok yavaştı."}, client=user1, expect=201)

        # Listing and detail immediately reflect computed ratings.
        self.assertEqual(self.get(f"/api/businesses/{biz_b['id']}")["rating"], 5.0)
        self.assertEqual(self.get(f"/api/businesses/{biz_a['id']}")["rating"], 1.0)
        listed = {b["id"]: b for b in self.get("/api/businesses")}
        self.assertEqual(listed[biz_b["id"]]["rating"], 5.0)
        self.assertEqual(listed[biz_a["id"]]["rating"], 1.0)

        # Recommender uses real ratings so Beta ranks above Alfa.
        rec = self.call("POST", "/api/ai/recommend",
                        {"message": "market", "latitude": 39.921, "longitude": 32.8403}, expect=200)[1]
        ids = [r["business"]["id"] for r in rec["recommendations"]]
        self.assertIn(biz_b["id"], ids)
        if biz_a["id"] in ids:
            self.assertLess(ids.index(biz_b["id"]), ids.index(biz_a["id"]))

        # Second user rates Beta 3 -> average becomes 4.0 (count 2).
        _, res2 = self.call("POST", f"/api/businesses/{biz_b['id']}/reviews",
                            {"rating": 3, "comment": "İdare eder"}, client=user2, expect=201)
        self.assertEqual((res2["average"], res2["count"]), (4.0, 2))

        # First user updates own review to 4 -> count remains 2, average becomes 3.5.
        _, updated = self.call("PUT", f"/api/businesses/{biz_b['id']}/reviews/me",
                               {"rating": 4, "comment": "Güncellendi"}, client=user1, expect=200)
        self.assertEqual((updated["average"], updated["count"]), (3.5, 2))
        self.assertEqual(updated["review"]["comment"], "Güncellendi")

        # Dashboard shows summary and recent reviews.
        dash = self.get("/api/my/dashboard", owner_b)
        self.assertEqual(dash["reviewSummary"], {"average": 3.5, "count": 2})
        self.assertEqual(len(dash["recentReviews"]), 2)
        self.assertEqual(dash["business"]["rating"], 3.5)

        # Delete own review -> reverts to user2's rating (3.0, count 1).
        self.call("DELETE", f"/api/businesses/{biz_b['id']}/reviews/me", client=user1, expect=204)
        reviews = self.get(f"/api/businesses/{biz_b['id']}/reviews", user1)
        self.assertEqual((reviews["average"], reviews["count"]), (3.0, 1))
        self.assertIsNone(reviews["mine"])

    def test_owner_and_guest_cannot_rate(self):
        owner = self.register("owner@example.com", role="business")
        business = self.create_business(owner)

        # Guest rejected (401)
        self.call("PUT", f"/api/businesses/{business['id']}/reviews/me", {"rating": 5}, expect=401)
        self.call("POST", f"/api/businesses/{business['id']}/reviews", {"rating": 5}, expect=401)

        # Owner rating own business rejected (403)
        self.call("PUT", f"/api/businesses/{business['id']}/reviews/me", {"rating": 5}, client=owner, expect=403)
        reviews = self.get(f"/api/businesses/{business['id']}/reviews", owner)
        self.assertTrue(reviews["isOwner"])
        self.assertFalse(reviews["canReview"])

        # Missing CSRF header rejected (403)
        user = self.register("user@example.com")
        self.call("PUT", f"/api/businesses/{business['id']}/reviews/me",
                  {"rating": 4}, client=user, csrf=False, expect=403)

    def test_validation_rate_limit_and_no_db_creation_on_get(self):
        # Public GET on demo business reviews must not create DB.
        data = self.get("/api/businesses/1/reviews")
        self.assertEqual(data["count"], 0)
        self.assertFalse(Path(os.environ["ONERSENE_DB"]).exists())

        user = self.register("val@example.com")
        self.call("PUT", "/api/businesses/999/reviews/me", {"rating": 5}, client=user, expect=404)
        for bad in ({"rating": 0}, {"rating": 6}, {"rating": 3.5}, {"rating": True}, {"rating": "5"},
                    {"rating": 5, "comment": "x" * 501}):
            self.call("PUT", "/api/businesses/1/reviews/me", bad, client=user, expect=400)

        with patch.object(business_api.review_requests, "count", 2):
            self.call("PUT", "/api/businesses/1/reviews/me", {"rating": 5}, client=user, expect=201)
            self.call("PUT", "/api/businesses/2/reviews/me", {"rating": 4}, client=user, expect=201)
            self.call("PUT", "/api/businesses/3/reviews/me", {"rating": 3}, client=user, expect=429)
