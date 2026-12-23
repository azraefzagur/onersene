"""Tests for business menu item product image uploads, serving, deletion and access control."""

import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, build_opener

import storage
from test_business_api import BusinessApiCase
from test_business_photos import MIN_JPEG, MIN_PNG, MIN_WEBP


class MenuItemImageTests(BusinessApiCase):
    def upload_image(self, client, item_id, data, content_type="image/jpeg", csrf=True, expect=None):
        req = Request(f"{self.base}/api/my/menu/{item_id}/image", data=data, method="POST")
        req.add_header("Content-Type", content_type)
        if csrf:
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

    def test_menu_item_image_upload_replace_delete_and_cascade_cleanup(self):
        owner = self.register("menu@example.com", role="business")
        business = self.create_business(owner, name="Fotoğraflı Menü Kafe", categoryId=2)
        _, item = self.call(
            "POST",
            "/api/my/menu",
            {"section": "Kahveler", "name": "Latte", "description": "Taze sütlü", "price": 95},
            client=owner,
            expect=201,
        )
        self.assertIsNone(item["imageUrl"])

        # Reject invalid mime type and corrupt payload.
        self.upload_image(owner, item["id"], b"GIF89a", "image/gif", expect=415)
        self.upload_image(owner, item["id"], b"not-a-jpeg", "image/jpeg", expect=400)

        # Upload JPEG -> visible in /api/my/menu and public extras.
        _, updated = self.upload_image(owner, item["id"], MIN_JPEG, "image/jpeg", expect=200)
        self.assertRegex(updated["imageUrl"], r"^/uploads/[A-Za-z0-9_-]{24,64}\.jpg$")
        jpg_file = storage.uploads_dir() / Path(updated["imageUrl"]).name
        self.assertTrue(jpg_file.is_file())

        listed = self.get("/api/my/menu", owner)
        self.assertEqual(listed[0]["imageUrl"], updated["imageUrl"])
        extras = self.get(f"/api/businesses/{business['id']}/extras")
        self.assertEqual(extras["menu"][0]["imageUrl"], updated["imageUrl"])

        # Replace with PNG removes old JPEG from disk.
        _, replaced = self.upload_image(owner, item["id"], MIN_PNG, "image/png", expect=200)
        self.assertFalse(jpg_file.exists())
        png_file = storage.uploads_dir() / Path(replaced["imageUrl"]).name
        self.assertTrue(png_file.is_file())

        # Remove image only -> clears imageUrl and removes file.
        self.call("DELETE", f"/api/my/menu/{item['id']}/image", client=owner, expect=204)
        self.assertFalse(png_file.exists())
        self.assertIsNone(self.get("/api/my/menu", owner)[0]["imageUrl"])

        # Upload WebP then delete entire menu item -> file is also cleaned up.
        _, with_webp = self.upload_image(owner, item["id"], MIN_WEBP, "image/webp", expect=200)
        webp_file = storage.uploads_dir() / Path(with_webp["imageUrl"]).name
        self.assertTrue(webp_file.is_file())
        self.call("DELETE", f"/api/my/menu/{item['id']}", client=owner, expect=204)
        self.assertFalse(webp_file.exists())

    def test_menu_image_access_control(self):
        first = self.register("bir-menu@example.com", role="business")
        second = self.register("iki-menu@example.com", role="business")
        regular = self.register("user-menu@example.com", role="user")
        self.create_business(first, name="Birinci Kafe", categoryId=2)
        self.create_business(second, name="İkinci Kafe", categoryId=2)
        _, item = self.call(
            "POST",
            "/api/my/menu",
            {"section": "Tatlılar", "name": "San Sebastian", "price": 140},
            client=first,
            expect=201,
        )

        # Guest, regular user, missing CSRF and other business owner cannot upload/delete.
        self.upload_image(None, item["id"], MIN_JPEG, expect=401)
        self.upload_image(regular, item["id"], MIN_JPEG, expect=403)
        self.upload_image(first, item["id"], MIN_JPEG, csrf=False, expect=403)
        self.upload_image(second, item["id"], MIN_JPEG, expect=404)
        self.call("DELETE", f"/api/my/menu/{item['id']}/image", client=second, expect=404)
        self.call("DELETE", f"/api/my/menu/{item['id']}/image", client=regular, expect=403)

    def test_demo_menu_items_include_image_url_key(self):
        extras = self.get("/api/businesses/1/extras")
        for item in extras["menu"]:
            self.assertIn("imageUrl", item)
            self.assertIsNone(item["imageUrl"])
