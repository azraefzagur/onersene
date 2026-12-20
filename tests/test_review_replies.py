"""Tests for business owner review replies (Issue #93)."""

import gc
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import admin_api
import auth
import server


class OwnerReviewReplyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(gc.collect)
        self.db_path = Path(self.tmp.name) / "replies.sqlite3"
        env = patch.dict(
            os.environ,
            {"ONERSENE_DB": str(self.db_path), "ONERSENE_SECURE_COOKIE": "0"},
        )
        env.start()
        self.addCleanup(env.stop)
        auth.reset_rate_limits()
        self.addCleanup(auth.reset_rate_limits)
        self.app = server.create_app()

    def _headers(self):
        return {"X-Onersene-Request": "1"}

    def _register(self, client, email, role="user", name="Test"):
        res = client.post(
            "/api/auth/register",
            json={"displayName": name, "email": email, "password": "Password123", "role": role},
            headers=self._headers(),
        )
        self.assertEqual(res.status_code, 201, res.get_json())
        return res.get_json()

    def test_owner_reply_lifecycle_and_permissions(self):
        owner_client = self.app.test_client()
        other_owner_client = self.app.test_client()
        user_client = self.app.test_client()

        self._register(owner_client, "owner1@example.test", role="business", name="Sahip 1")
        self._register(other_owner_client, "owner2@example.test", role="business", name="Sahip 2")
        self._register(user_client, "customer@example.test", role="user", name="Müşteri")

        biz_payload = {
            "name": "Yanıtlı Kafe",
            "categoryId": 2,
            "address": "Maltepe, Çankaya, Ankara",
            "latitude": 39.921,
            "longitude": 32.841,
            "description": "Güzel kahve",
        }
        biz = owner_client.post("/api/my/business", json=biz_payload, headers=self._headers())
        self.assertEqual(biz.status_code, 201)
        biz_id = biz.get_json()["business"]["id"]

        # Approve business so public customers can review it
        admin_client = self.app.test_client()
        self._register(admin_client, "admin@example.test", role="user", name="Admin")
        admin_api.make_admin("admin@example.test")
        owner_client.post("/api/my/business/submit", json={}, headers=self._headers())
        approve_res = admin_client.post(f"/api/admin/businesses/{biz_id}/approve", json={}, headers=self._headers())
        self.assertEqual(approve_res.status_code, 200)

        other_biz = other_owner_client.post(
            "/api/my/business",
            json={**biz_payload, "name": "Diğer Kafe"},
            headers=self._headers(),
        )
        self.assertEqual(other_biz.status_code, 201)

        # Customer writes a review
        rev = user_client.put(
            f"/api/businesses/{biz_id}/reviews/me",
            json={"rating": 5, "comment": "Kahveler harikaydı!"},
            headers=self._headers(),
        )
        self.assertIn(rev.status_code, (200, 201))
        review_id = rev.get_json()["review"]["id"]

        # Regular user cannot reply
        res = user_client.put(
            f"/api/my/reviews/{review_id}/reply",
            json={"reply": "Yetkisiz"},
            headers=self._headers(),
        )
        self.assertEqual(res.status_code, 403)

        # Another business owner gets 404
        res = other_owner_client.put(
            f"/api/my/reviews/{review_id}/reply",
            json={"reply": "Yanlış işletme"},
            headers=self._headers(),
        )
        self.assertEqual(res.status_code, 404)

        # Validation: empty or >500 chars -> 400
        res = owner_client.put(
            f"/api/my/reviews/{review_id}/reply",
            json={"reply": "   "},
            headers=self._headers(),
        )
        self.assertEqual(res.status_code, 400)
        res = owner_client.put(
            f"/api/my/reviews/{review_id}/reply",
            json={"reply": "x" * 501},
            headers=self._headers(),
        )
        self.assertEqual(res.status_code, 400)

        # Owner posts reply
        res = owner_client.put(
            f"/api/my/reviews/{review_id}/reply",
            json={"reply": "Çok teşekkür ederiz, yine bekleriz!"},
            headers=self._headers(),
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["ownerReply"], "Çok teşekkür ederiz, yine bekleriz!")
        self.assertTrue(data["ownerRepliedAt"])

        # Public reviews endpoint includes ownerReply
        pub = user_client.get(f"/api/businesses/{biz_id}/reviews").get_json()
        self.assertEqual(pub["items"][0]["ownerReply"], "Çok teşekkür ederiz, yine bekleriz!")

        # Owner deletes reply
        del_res = owner_client.delete(
            f"/api/my/reviews/{review_id}/reply",
            headers=self._headers(),
        )
        self.assertEqual(del_res.status_code, 204)
        pub_after = user_client.get(f"/api/businesses/{biz_id}/reviews").get_json()
        self.assertIsNone(pub_after["items"][0]["ownerReply"])


if __name__ == "__main__":
    unittest.main()
