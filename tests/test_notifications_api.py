"""Tests for the in-app notification bell API and UI (#Notifications)."""

from datetime import timedelta
import os
from pathlib import Path
from unittest.mock import patch

import admin_api
import campaign_reminders
from test_business_api import BusinessApiCase

ROOT = Path(__file__).resolve().parent.parent


class InAppNotificationsTests(BusinessApiCase):
    def test_owner_receives_approval_review_and_coupon_notifications_and_can_mark_read(self):
        with patch.dict(os.environ, {"ONERSENE_AUTO_APPROVE": "0"}):
            admin_client = self.register("admin-notif@example.com", role="user")
            admin_api.make_admin("admin-notif@example.com")
            owner = self.register("owner-notif@example.com", role="business")
            customer = self.register("customer-notif@example.com", role="user")

            biz = self.create_business(owner, name="Bildirim Kafe", categoryId=2, phone="0312 555 00 11")
            self.call("POST", "/api/my/business/submit", {"note": "Kontrol"}, client=owner, expect=200)
            self.call("POST", f"/api/admin/businesses/{biz['id']}/approve", {}, client=admin_client, expect=200)

        # Customer leaves a review
        self.call(
            "PUT",
            f"/api/businesses/{biz['id']}/reviews/me",
            {"rating": 5, "comment": "Harika espresso!"},
            client=customer,
            expect=201,
        )

        # Owner creates a campaign and customer redeems + owner verifies & uses coupon
        _, camp = self.call(
            "POST",
            "/api/my/campaigns",
            {"title": "Sabah Kahvesi %20", "discountText": "%20"},
            client=owner,
            expect=201,
        )
        _, ticket = self.call("POST", f"/api/campaigns/{camp['id']}/redeem", {}, client=customer, expect=200)
        self.call("POST", "/api/my/redemptions/verify", {"code": ticket["code"]}, client=owner, expect=200)
        status = self.get(f"/api/me/coupons/{ticket['id']}", customer)
        self.call("POST", f"/api/me/coupons/{ticket['id']}", {"challenge": status["challenge"]}, client=customer, expect=200)
        self.call("POST", f"/api/my/redemptions/{ticket['code']}/use", {}, client=owner, expect=200)

        notifs = self.get("/api/me/notifications", owner)
        titles = [item["title"] for item in notifs["items"]]
        self.assertIn("Başvurun onaylandı", titles)
        self.assertIn("Yeni yorum geldi", titles)
        self.assertIn("Kupon kullanıldı", titles)
        self.assertEqual(notifs["unreadCount"], 3)

        # Mark a single notification read
        first_key = notifs["items"][0]["key"]
        _, after_one = self.call("POST", "/api/me/notifications/read", {"keys": [first_key]}, client=owner, expect=200)
        self.assertEqual(after_one["unreadCount"], 2)

        # Mark all remaining read
        _, after_all = self.call("POST", "/api/me/notifications/read", {}, client=owner, expect=200)
        self.assertEqual(after_all["unreadCount"], 0)

    def test_user_receives_expiring_tomorrow_coupon_notification(self):
        owner = self.register("owner-exp@example.com", role="business")
        user = self.register("user-exp@example.com", role="user")
        self.create_business(owner, name="Fırsat Fırın", categoryId=2)

        today = campaign_reminders.today_tr()
        tomorrow = (today + timedelta(days=1)).isoformat()
        _, camp = self.call(
            "POST",
            "/api/my/campaigns",
            {"title": "Kruvasan 1+1", "discountText": "1+1", "startsOn": today.isoformat(), "endsOn": tomorrow},
            client=owner,
            expect=201,
        )
        self.call("PUT", f"/api/me/saved-campaigns/{camp['id']}", None, client=user, expect=204)

        notifs = self.get("/api/me/notifications", user)
        self.assertEqual(notifs["unreadCount"], 1)
        self.assertEqual(notifs["items"][0]["title"], "Kaydettiğin kupon yarın bitiyor")
        self.assertIn("Kruvasan 1+1", notifs["items"][0]["body"])

    def test_topbar_renders_notification_bell_contract(self):
        discovery = (ROOT / "discovery.js").read_text(encoding="utf-8")
        account = (ROOT / "account.js").read_text(encoding="utf-8")
        css = (ROOT / "style.css").read_text(encoding="utf-8")
        self.assertIn("data-notif-slot", discovery)
        self.assertIn("data-notif-toggle", account)
        self.assertIn("data-notif-badge", account)
        self.assertIn("data-notif-popover", account)
        self.assertIn(".notif-popover", css)
