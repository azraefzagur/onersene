"""Favicon, PWA manifest, and cache-busting tests for Issue #86."""

import json
from pathlib import Path
import unittest

import server

ROOT = Path(__file__).resolve().parent.parent


class PwaAssetsTests(unittest.TestCase):
    def setUp(self):
        self.client = server.create_app().test_client()

    def test_favicon_and_manifest_are_served(self):
        for path, expected_type in (
            ("/favicon.svg", "image/svg+xml"),
            ("/favicon.ico", "image/svg+xml"),
            ("/manifest.json", "application/manifest+json"),
        ):
            res = self.client.get(path)
            self.assertEqual(res.status_code, 200, path)
            self.assertIn(expected_type, res.headers.get("Content-Type", ""))

        manifest = json.loads(self.client.get("/manifest.json").data.decode("utf-8"))
        self.assertEqual(manifest["name"], "Önersene")
        self.assertEqual(manifest["display"], "standalone")
        self.assertTrue(manifest["icons"])

    def test_index_html_links_favicon_manifest_and_versioned_scripts(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="/favicon.svg"', html)
        self.assertIn('href="/manifest.json"', html)
        self.assertIn('name="description"', html)
        self.assertIn('/qrcode.js?v=ui_12', html)
        self.assertIn('/coupons.js?v=ui_12', html)


if __name__ == "__main__":
    unittest.main()
