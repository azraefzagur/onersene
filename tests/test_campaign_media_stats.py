"""Tests for campaign image uploads and per-campaign view/recommendation statistics (#21)."""

import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, build_opener

import storage
from test_business_api import BusinessApiCase
from test_business_photos import MIN_JPEG, MIN_PNG


class CampaignMediaAndStatsTests(BusinessApiCase):
    def upload_image(self, client, campaign_id, data, content_type="image/jpeg", expect=None):
        req = Request(f"{self.base}/api/my/campaigns/{campaign_id}/image", data=data, method="POST")
        req.add_header("Content-Type", content_type)
        req.add_header("X-Onersene-Request", "1")
        try:
            with (client or build_opener()).open(req, timeout=10) as response:
                status, raw = response.status, response.read()
        except HTTPError as error:
            status, raw = error.code, error.read()
            error.close()
        payload = json.loads(raw) if raw else None
        if expect is not None:
            self.assertEqual(status, expect, payload)
        return status, payload

    def test_campaign_image_upload_visible_to_visitors_and_deletable(self):
        owner = self.register("kampanya@example.com", role="business")
        business = self.create_business(owner, name="Görselli Kafe", categoryId=2)
        _, campaign = self.call(
            "POST",
            "/api/my/campaigns",
            {"title": "Kahvede %25", "discountText": "%25", "description": "Sabah saatleri"},
            client=owner,
            expect=201,
        )
        self.assertIsNone(campaign["imageUrl"])

        # Reject invalid type & corrupt bytes.
        self.upload_image(owner, campaign["id"], b"GIF89a", "image/gif", expect=415)
        self.upload_image(owner, campaign["id"], b"corrupt", "image/jpeg", expect=400)

        # Upload valid JPEG -> visible on /api/campaigns and /api/businesses/<id>/extras.
        _, updated = self.upload_image(owner, campaign["id"], MIN_JPEG, "image/jpeg", expect=200)
        self.assertTrue(updated["imageUrl"].startswith("/uploads/"))
        img_file = storage.uploads_dir() / Path(updated["imageUrl"]).name
        self.assertTrue(img_file.is_file())

        public_camp = next(c for c in self.get("/api/campaigns") if c["id"] == campaign["id"])
        self.assertEqual(public_camp["imageUrl"], updated["imageUrl"])
        extras = self.get(f"/api/businesses/{business['id']}/extras")
        self.assertEqual(extras["campaigns"][0]["imageUrl"], updated["imageUrl"])

        # Replace with PNG removes old JPEG from disk.
        _, replaced = self.upload_image(owner, campaign["id"], MIN_PNG, "image/png", expect=200)
        self.assertFalse(img_file.exists())
        new_file = storage.uploads_dir() / Path(replaced["imageUrl"]).name
        self.assertTrue(new_file.is_file())

        # Delete image cleans disk and clears imageUrl.
        self.call("DELETE", f"/api/my/campaigns/{campaign['id']}/image", client=owner, expect=204)
        self.assertFalse(new_file.exists())
        after = self.get("/api/my/campaigns", owner)[0]
        self.assertIsNone(after["imageUrl"])

    def test_campaign_stats_count_visitors_and_recommendations_not_owner(self):
        owner = self.register("istatistik@example.com", role="business")
        visitor = self.register("ziyaretci@example.com", role="user")
        business = self.create_business(
            owner, name="Kampanyalı Kafe", categoryId=2, latitude=39.921, longitude=32.8403
        )
        _, campaign = self.call(
            "POST",
            "/api/my/campaigns",
            {"title": "Öğrenci %30", "discountText": "%30"},
            client=owner,
            expect=201,
        )

        # Owner's own view must NOT be counted.
        self.get(f"/api/businesses/{business['id']}/extras", owner)
        # Visitor view & guest view ARE counted.
        self.get(f"/api/businesses/{business['id']}/extras", visitor)
        self.get(f"/api/businesses/{business['id']}/extras")
        # track=0 is NOT counted.
        self.get(f"/api/businesses/{business['id']}/extras?track=0")

        # AI recommendation counts campaign recommendation when recommended.
        self.call(
            "POST",
            "/api/ai/recommend",
            {"message": "kampanyalı kafe", "latitude": 39.921, "longitude": 32.8403},
            expect=200,
        )

        campaigns = self.get("/api/my/campaigns", owner)
        stats = campaigns[0]["stats"]
        self.assertEqual(stats["views"], {"last7": 2, "total": 2})
        self.assertGreaterEqual(stats["recommended"]["total"], 1)
        self.assertEqual(stats["recommended"]["last7"], stats["recommended"]["total"])

    def test_campaign_create_form_includes_preview_image_picker(self):
        source = (Path(__file__).resolve().parent.parent / "business.js").read_text(encoding="utf-8")
        self.assertIn("data-campaign-form-image", source)
        self.assertIn("data-campaign-preview", source)
        self.assertIn("data-clear-campaign-form-image", source)
        self.assertIn("uploadCampaignImageFile(targetId, selectedFile)", source)
        self.assertIn("URL.createObjectURL(file)", source)
