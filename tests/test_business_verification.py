"""Tests for business ownership verification workflow, visibility, duplicate detection and re-review (#47)."""

import os
from unittest.mock import patch

import admin_api
from test_business_api import BusinessApiCase


class BusinessVerificationTests(BusinessApiCase):
    def setUp(self):
        super().setUp()
        # Enforce real default verification flow (draft -> pending -> approved).
        enforce = patch.dict(os.environ, {"ONERSENE_AUTO_APPROVE": "0"})
        enforce.start()
        self.addCleanup(enforce.stop)

    def test_unapproved_business_is_hidden_until_approved_and_re_enters_review_on_rename(self):
        admin = self.register("verify-admin@example.com", role="user")
        admin_api.make_admin("verify-admin@example.com")
        owner = self.register("verify-owner@example.com", role="business")

        # 1. Create business -> starts as 'draft' and is NOT visible in public endpoints.
        business = self.create_business(
            owner,
            name="Doğrulama Kafe",
            categoryId=2,
            phone="0312 555 00 11",
            latitude=39.921,
            longitude=32.8403,
        )
        self.assertEqual(business["status"], "draft")
        self.assertFalse(business["verified"])

        # Owner can add campaign while in draft, but it stays hidden from visitors.
        _, campaign = self.call(
            "POST",
            "/api/my/campaigns",
            {"title": "Açılış %20", "discountText": "%20"},
            client=owner,
            expect=201,
        )
        self.assertFalse(any(b["id"] == business["id"] for b in self.get("/api/businesses")))
        self.assertFalse(any(c["id"] == campaign["id"] for c in self.get("/api/campaigns")))
        _, rec = self.call(
            "POST",
            "/api/ai/recommend",
            {"message": "doğrulama kafe", "latitude": 39.921, "longitude": 32.8403},
            expect=200,
        )
        self.assertFalse(any(r["business"]["id"] == business["id"] for r in rec["recommendations"]))

        # 2. Submit for verification -> 'pending', still hidden.
        _, submitted = self.call(
            "POST",
            "/api/my/business/submit",
            {"note": "İşletme sahibiyim, vergi levham mevcut."},
            client=owner,
            expect=200,
        )
        self.assertEqual(submitted["business"]["status"], "pending")
        self.assertFalse(any(b["id"] == business["id"] for b in self.get("/api/businesses")))

        # Non-admin cannot approve or reject.
        self.call("POST", f"/api/admin/businesses/{business['id']}/approve", {}, client=owner, expect=403)
        self.call("POST", f"/api/admin/businesses/{business['id']}/reject", {"reason": "x"}, client=owner, expect=403)

        # 3. Admin rejects with reason -> 'rejected', owner sees reason.
        self.call(
            "POST",
            f"/api/admin/businesses/{business['id']}/reject",
            {"reason": "Telefon doğrulanamadı"},
            client=admin,
            expect=200,
        )
        mine = self.get("/api/my/business", owner)["business"]
        self.assertEqual(mine["status"], "rejected")
        self.assertEqual(mine["statusNote"], "Telefon doğrulanamadı")

        # 4. Owner resubmits and admin approves -> immediately visible everywhere with verified=True!
        self.call("POST", "/api/my/business/submit", {"note": "Telefon güncellendi."}, client=owner, expect=200)
        self.call("POST", f"/api/admin/businesses/{business['id']}/approve", {}, client=admin, expect=200)

        public_biz = next((b for b in self.get("/api/businesses") if b["id"] == business["id"]), None)
        self.assertIsNotNone(public_biz)
        self.assertTrue(public_biz["verified"])
        self.assertTrue(any(c["id"] == campaign["id"] for c in self.get("/api/campaigns")))

        # 5. Changing identity field (name) reverts approved business back to 'pending' and hides it.
        _, renamed = self.call(
            "PUT",
            "/api/my/business",
            {
                "name": "Yeni İsimli Kafe",
                "categoryId": 2,
                "address": business["address"],
                "phone": "0312 555 00 11",
                "latitude": 39.921,
                "longitude": 32.8403,
            },
            client=owner,
            expect=200,
        )
        self.assertEqual(renamed["business"]["status"], "pending")
        self.assertFalse(any(b["id"] == business["id"] for b in self.get("/api/businesses")))

    def test_duplicate_nearby_name_flags_warning_for_admin(self):
        admin = self.register("dup-admin@example.com", role="user")
        admin_api.make_admin("dup-admin@example.com")
        owner = self.register("dup-owner@example.com", role="business")

        import catalog

        first = catalog.DEMO_BUSINESSES[0]
        self.create_business(
            owner,
            name=first["name"],
            categoryId=first["categoryId"],
            phone="0312 555 11 22",
            latitude=first["latitude"] + 0.0001,
            longitude=first["longitude"] + 0.0001,
        )
        self.call("POST", "/api/my/business/submit", {"note": "Ben de aynı işletmeyim"}, client=owner, expect=200)

        _, apps = self.call("GET", "/api/admin/applications", client=admin, expect=200)
        self.assertEqual(len(apps), 1)
        self.assertTrue(apps[0]["duplicateWarning"])
        self.assertIn(first["name"], apps[0]["duplicateMatches"])
