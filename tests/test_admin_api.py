"""Tests for administrator role, content removal, user suspension, and audit logs (#48)."""

from datetime import date, timedelta
from unittest.mock import patch

import admin_api
from test_business_api import BusinessApiCase


class AdminPanelApiTests(BusinessApiCase):
    def make_admin_client(self, email="admin@example.com"):
        client = self.register(email, role="user")
        admin_api.make_admin(email)
        return client

    def test_non_admins_cannot_register_as_admin_or_access_admin_endpoints(self):
        # Registering directly with role="admin" is forbidden.
        self.call(
            "POST",
            "/api/auth/register",
            {"email": "fakeadmin@example.com", "password": "Password123", "displayName": "Fake", "role": "admin"},
            expect=400,
        )
        regular = self.register("user@example.com", role="user")
        owner = self.register("owner@example.com", role="business")

        for path in ("/api/admin/summary", "/api/admin/businesses", "/api/admin/campaigns", "/api/admin/users", "/api/admin/actions"):
            self.call("GET", path, expect=401)
            self.call("GET", path, client=regular, expect=403)
            self.call("GET", path, client=owner, expect=403)

    def test_summary_uses_campaign_calendar_when_server_is_a_day_behind(self):
        admin = self.make_admin_client()
        owner = self.register("night@example.com", role="business")
        self.create_business(owner)
        istanbul_day = date.today() + timedelta(days=1)
        with patch("catalog.campaign_day", return_value=istanbul_day):
            self.call("POST", "/api/my/campaigns", {"title": "Gece kampanyası"},
                      client=owner, expect=201)
            _, summary = self.call("GET", "/api/admin/summary", client=admin, expect=200)
            self.assertEqual(summary["liveCampaigns"], 1)

    def test_admin_can_remove_restore_campaigns_and_businesses_and_suspend_users(self):
        admin = self.make_admin_client()
        owner = self.register("isletme@example.com", role="business")
        regular = self.register("normal@example.com", role="user")

        business = self.create_business(owner, name="Deneme Kafe", categoryId=2)
        _, campaign = self.call(
            "POST",
            "/api/my/campaigns",
            {"title": "Şüpheli %95", "discountText": "%95"},
            client=owner,
            expect=201,
        )

        # Summary works and /api/admin/users never leaks password hashes.
        _, summary = self.call("GET", "/api/admin/summary", client=admin, expect=200)
        self.assertEqual(summary["totalUsers"], 3)
        self.assertEqual(summary["totalBusinesses"], 1)
        self.assertEqual(summary["liveCampaigns"], 1)

        _, users = self.call("GET", "/api/admin/users", client=admin, expect=200)
        for u in users:
            self.assertNotIn("password_hash", u)
            self.assertNotIn("passwordHash", u)

        # Remove campaign -> disappears from /api/campaigns, owner sees removalReason.
        self.call("POST", f"/api/admin/campaigns/{campaign['id']}/remove", {"reason": "Yanıltıcı indirim"}, client=admin, expect=200)
        self.assertFalse(any(c["id"] == campaign["id"] for c in self.get("/api/campaigns")))
        owner_camp = self.get("/api/my/campaigns", owner)[0]
        self.assertEqual(owner_camp["removalReason"], "Yanıltıcı indirim")

        # Restore campaign -> visible again.
        self.call("POST", f"/api/admin/campaigns/{campaign['id']}/restore", {}, client=admin, expect=200)
        self.assertTrue(any(c["id"] == campaign["id"] for c in self.get("/api/campaigns")))

        # Remove & restore business.
        self.call("POST", f"/api/admin/businesses/{business['id']}/remove", {"reason": "Sahte kayıt"}, client=admin, expect=200)
        self.assertFalse(any(b["id"] == business["id"] for b in self.get("/api/businesses")))
        self.call("POST", f"/api/admin/businesses/{business['id']}/restore", {}, client=admin, expect=200)
        self.assertTrue(any(b["id"] == business["id"] for b in self.get("/api/businesses")))

        # Suspend user -> existing session immediately invalid (401) & login blocked (403).
        reg_user = next(u for u in users if u["email"] == "normal@example.com")
        self.call("POST", f"/api/admin/users/{reg_user['id']}/suspend", {"reason": "Kötüye kullanım"}, client=admin, expect=200)
        self.call("GET", "/api/auth/me", client=regular, expect=401)
        self.call(
            "POST",
            "/api/auth/login",
            {"email": "normal@example.com", "password": "Gizli12345"},
            expect=403,
        )

        # Unsuspend restores login.
        self.call("POST", f"/api/admin/users/{reg_user['id']}/unsuspend", {}, client=admin, expect=200)
        self.call(
            "POST",
            "/api/auth/login",
            {"email": "normal@example.com", "password": "Gizli12345"},
            expect=200,
        )

        # Audit log records all 6 actions.
        _, actions = self.call("GET", "/api/admin/actions", client=admin, expect=200)
        action_names = [a["action"] for a in actions]
        for expected in (
            "remove_campaign", "restore_campaign",
            "remove_business", "restore_business",
            "suspend_user", "unsuspend_user",
        ):
            self.assertIn(expected, action_names)
