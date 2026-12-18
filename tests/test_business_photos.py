"""Tests for business owner photo uploads, validation, serving and access control."""

import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, build_opener

import business_api
import storage
from test_business_api import BusinessApiCase

MIN_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
MIN_PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
MIN_WEBP = b"RIFF\x1a\x00\x00\x00WEBPVP8 \x0e\x00\x00\x00\x30\x01\x00\x9d\x01\x2a\x01\x00\x01\x00"


class BusinessPhotoTests(BusinessApiCase):
    def upload(self, client, data, content_type="image/jpeg", query="", csrf=True, expect=None):
        request = Request(self.base + "/api/my/photos" + query, data=data, method="POST")
        request.add_header("Content-Type", content_type)
        if csrf:
            request.add_header("X-Onersene-Request", "1")
        try:
            with (client or build_opener()).open(request, timeout=10) as response:
                status, raw = response.status, response.read()
        except HTTPError as error:
            status, raw = error.code, error.read()
            error.close()
        payload = json.loads(raw) if raw else None
        if expect is not None:
            self.assertEqual(status, expect, payload)
        return status, payload

    def fetch_raw(self, path):
        request = Request(self.base + path, method="GET")
        try:
            with build_opener().open(request, timeout=10) as response:
                return response.status, response.headers, response.read()
        except HTTPError as error:
            status, headers, raw = error.code, error.headers, error.read()
            error.close()
            return status, headers, raw

    def test_owner_upload_visible_in_list_detail_and_recommendations(self):
        owner = self.register("foto@example.com", role="business")
        business = self.create_business(owner, latitude=39.921, longitude=32.8403)
        self.assertIsNone(business["coverPhoto"])

        _, cover = self.upload(owner, MIN_JPEG, "image/jpeg", "?cover=1", expect=201)
        self.assertTrue(cover["isCover"])
        self.assertRegex(cover["url"], r"^/uploads/[A-Za-z0-9_-]{24,64}\.jpg$")

        status, headers, raw = self.fetch_raw(cover["url"])
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "image/jpeg")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(raw, MIN_JPEG)

        # Visible in listing, detail, extras and recommendations.
        listed = next(b for b in self.get("/api/businesses") if b["id"] == business["id"])
        self.assertEqual(listed["coverPhoto"], cover["url"])
        self.assertEqual(self.get(f"/api/businesses/{business['id']}")["coverPhoto"], cover["url"])
        extras = self.get(f"/api/businesses/{business['id']}/extras")
        self.assertEqual([p["url"] for p in extras["photos"]], [cover["url"]])

        rec = self.call("POST", "/api/ai/recommend",
                        {"message": "market", "latitude": 39.9209, "longitude": 32.8402}, expect=200)[1]
        matched = next(r for r in rec["recommendations"] if r["business"]["id"] == business["id"])
        self.assertEqual(matched["business"]["coverPhoto"], cover["url"])

        # Add PNG and WebP extra photos, promote WebP to cover, replace cover, then delete.
        _, png = self.upload(owner, MIN_PNG, "image/png", expect=201)
        _, webp = self.upload(owner, MIN_WEBP, "image/webp", expect=201)
        self.assertFalse(png["isCover"])
        self.assertFalse(webp["isCover"])
        self.assertEqual(self.fetch_raw(png["url"])[1]["Content-Type"], "image/png")
        self.assertEqual(self.fetch_raw(webp["url"])[1]["Content-Type"], "image/webp")

        _, promoted = self.call("PUT", f"/api/my/photos/{webp['id']}", {"isCover": True}, client=owner, expect=200)
        self.assertTrue(promoted["isCover"])
        self.assertEqual(self.get(f"/api/businesses/{business['id']}")["coverPhoto"], webp["url"])

        old_file = storage.uploads_dir() / Path(webp["url"]).name
        self.assertTrue(old_file.is_file())
        _, replaced = self.upload(owner, MIN_JPEG, "image/jpeg", "?replaceCover=1", expect=201)
        self.assertTrue(replaced["isCover"])
        self.assertFalse(old_file.exists())
        self.assertEqual(self.get(f"/api/businesses/{business['id']}")["coverPhoto"], replaced["url"])

        # Deleting cover promotes remaining photo and deletes file from disk.
        replaced_file = storage.uploads_dir() / Path(replaced["url"]).name
        self.call("DELETE", f"/api/my/photos/{replaced['id']}", client=owner, expect=204)
        self.assertFalse(replaced_file.exists())
        remaining = self.get("/api/my/photos", owner)
        self.assertEqual(len(remaining), 2)
        self.assertTrue(remaining[0]["isCover"])

    def test_validation_rejects_invalid_type_corrupt_bytes_size_and_limit(self):
        owner = self.register("valid@example.com", role="business")
        self.create_business(owner)

        self.upload(owner, b"GIF89a...", "image/gif", expect=415)
        self.upload(owner, b"not-an-image", "image/jpeg", expect=400)
        self.upload(owner, MIN_PNG, "image/jpeg", expect=400)
        self.upload(owner, b"", "image/jpeg", expect=400)
        from unittest.mock import patch

        # Keep the request small to avoid a broken pipe on early rejection.
        self.assertEqual(business_api.MAX_PHOTO_BYTES, 2 * 1024 * 1024)
        with patch.object(business_api, "MAX_PHOTO_BYTES", len(MIN_JPEG)):
            self.upload(owner, MIN_JPEG + b"x", "image/jpeg", expect=413)

        for _ in range(business_api.MAX_PHOTOS_PER_BUSINESS):
            self.upload(owner, MIN_JPEG, "image/jpeg", expect=201)
        self.upload(owner, MIN_JPEG, "image/jpeg", expect=400)

        # Replacing cover still works when at max count.
        self.upload(owner, MIN_PNG, "image/png", "?replaceCover=1", expect=201)
        self.assertEqual(len(self.get("/api/my/photos", owner)), business_api.MAX_PHOTOS_PER_BUSINESS)

    def test_other_accounts_and_guests_cannot_upload_or_delete(self):
        first = self.register("bir@example.com", role="business")
        second = self.register("iki@example.com", role="business")
        regular = self.register("normal@example.com", role="user")
        self.create_business(first)
        self.create_business(second, name="Diğer Kafe", categoryId=2)

        _, photo = self.upload(first, MIN_JPEG, "image/jpeg", expect=201)

        # Guest, regular user and missing CSRF are rejected.
        self.upload(None, MIN_JPEG, "image/jpeg", expect=401)
        self.upload(regular, MIN_JPEG, "image/jpeg", expect=403)
        self.upload(first, MIN_JPEG, "image/jpeg", csrf=False, expect=403)
        self.call("DELETE", f"/api/my/photos/{photo['id']}", client=regular, expect=403)

        # Second owner cannot modify or delete first owner's photo.
        self.call("PUT", f"/api/my/photos/{photo['id']}", {"isCover": True}, client=second, expect=404)
        self.call("DELETE", f"/api/my/photos/{photo['id']}", client=second, expect=404)
        self.assertEqual(len(self.get("/api/my/photos", first)), 1)

    def test_missing_and_traversal_upload_paths_return_404_without_creating_files(self):
        for bad in ("/uploads/doesnotexist123456.jpg", "/uploads/../server.py", "/uploads/short.jpg"):
            status, _, _ = self.fetch_raw(bad)
            self.assertEqual(status, 404)
        self.assertFalse(storage.uploads_dir().exists())
        self.assertFalse(Path(os.environ["ONERSENE_DB"]).exists())
