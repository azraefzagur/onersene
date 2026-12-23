"""End-to-end browser tests for core Önersene user and business owner flows."""

import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    sync_playwright = None
    expect = None

import admin_api
from auth import reset_rate_limits
from server import make_server

ANKARA_COORDS = {"latitude": 39.9208, "longitude": 32.8401}


@unittest.skipUnless(sync_playwright is not None, "Playwright kurulu değil (pip install playwright && playwright install chromium)")
class BrowserE2EFlowTests(unittest.TestCase):
    """Covers home/map, categories filters, auth, saving, rule-based AI, and business panel."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.db_path = Path(self.tmp.name) / "e2e.sqlite3"
        env = patch.dict(
            os.environ,
            {
                "ONERSENE_DB": str(self.db_path),
                "ONERSENE_SECURE_COOKIE": "0",
                "ONERSENE_AI": "off",
            },
        )
        env.start()
        self.addCleanup(env.stop)
        reset_rate_limits()
        self.addCleanup(reset_rate_limits)

        self.server = make_server("127.0.0.1", 0)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)

        self.pw = sync_playwright().start()
        self.addCleanup(self.pw.stop)
        self.browser = self.pw.chromium.launch(headless=True)
        self.addCleanup(self.browser.close)

    def new_page(self, viewport=None):
        context = self.browser.new_context(
            viewport=viewport or {"width": 1280, "height": 800},
            geolocation=ANKARA_COORDS,
            permissions=["geolocation"],
        )
        self.addCleanup(context.close)
        page = context.new_page()
        page.set_default_timeout(15000)
        return page

    def test_home_map_and_rule_based_ai_recommendation(self):
        page = self.new_page()
        page.goto(self.base + "/", wait_until="domcontentloaded")
        expect(page.locator("#os-chat-input")).to_be_visible()
        expect(page.locator("#discovery-map")).to_be_visible()

        page.fill("#os-chat-input", "sessiz çalışma kafesi")
        page.press("#os-chat-input", "Enter")
        expect(page.locator(".os-rec-card").first).to_be_visible(timeout=15000)
        self.assertGreaterEqual(page.locator(".os-rec-card").count(), 1)

    def test_categories_filters_and_search(self):
        page = self.new_page()
        page.goto(self.base + "/categories", wait_until="domcontentloaded")
        expect(page.locator(".discovery-card").first).to_be_visible()
        initial_count = page.locator(".discovery-card").count()
        self.assertGreater(initial_count, 3)

        search_input = page.locator("#discovery-search input").first
        search_input.fill("market")
        search_input.press("Enter")
        page.wait_for_timeout(500)
        filtered_count = page.locator(".discovery-card").count()
        self.assertGreaterEqual(filtered_count, 1)
        self.assertLess(filtered_count, initial_count)

    def test_auth_login_and_save_business(self):
        page = self.new_page()
        page.goto(self.base + "/auth?mode=register", wait_until="domcontentloaded")
        page.fill("#account-displayName", "E2E Kullanıcı")
        page.fill("#account-email", "e2e-user@example.test")
        page.fill("#account-password", "GucluSifre123")
        page.locator(".account-auth-form button[type='submit']").click()

        skip = page.locator("[data-account-skip]")
        skip.wait_for(state="visible", timeout=10000)
        skip.click()
        expect(page).to_have_url(f"{self.base}/profile", timeout=10000)

        page.goto(self.base + "/categories", wait_until="domcontentloaded")
        first_save = page.locator("[data-save-id]").first
        expect(first_save).to_be_visible()
        business_id = first_save.get_attribute("data-save-id")
        self.assertTrue(business_id)
        # The button updates optimistically. Wait for persistence before navigation.
        with page.expect_response(
            lambda response: response.request.method == "PUT"
            and response.url == f"{self.base}/api/me/saved/{business_id}",
            timeout=10000,
        ) as saved:
            first_save.click()
        self.assertEqual(saved.value.status, 200)
        expect(first_save).to_have_attribute("aria-pressed", "true")

        page.goto(self.base + "/profile", wait_until="domcontentloaded")
        expect(page.locator(f'[data-account-remove="{business_id}"]')).to_be_visible(timeout=10000)

    def test_business_owner_panel_flow(self):
        page = self.new_page()
        page.goto(self.base + "/auth?mode=register&role=business", wait_until="domcontentloaded")
        page.fill("#account-displayName", "E2E İşletme Sahibi")
        page.fill("#account-email", "e2e-owner@example.test")
        page.fill("#account-password", "IsletmeSifre123")
        page.locator(".account-auth-form button[type='submit']").click()

        expect(page).to_have_url(f"{self.base}/panel", timeout=15000)
        expect(page.locator("[data-business-form='business']")).to_be_visible()
        page.fill("input[name='name']", "Test E2E Kafe")
        page.select_option("select[name='categoryId']", "2")
        page.fill("input[name='address']", "Maltepe, Çankaya, Ankara")
        page.fill("input[name='latitude']", "39.9210")
        page.fill("input[name='longitude']", "32.8405")
        page.locator("[data-business-form='business'] button[type='submit']").click()

        expect(page.locator("h1")).to_contain_text("Test E2E Kafe", timeout=15000)

    def test_admin_panel_access_and_tabs(self):
        page = self.new_page()
        page.goto(self.base + "/auth?mode=register", wait_until="domcontentloaded")
        page.fill("#account-displayName", "E2E Yönetici")
        page.fill("#account-email", "e2e-admin@example.test")
        page.fill("#account-password", "AdminSifre123")
        page.locator(".account-auth-form button[type='submit']").click()

        skip = page.locator("[data-account-skip]")
        skip.wait_for(state="visible", timeout=10000)
        skip.click()
        expect(page).to_have_url(f"{self.base}/profile", timeout=10000)

        admin_api.make_admin("e2e-admin@example.test")
        page.goto(self.base + "/admin", wait_until="domcontentloaded")
        expect(page.locator("[data-admin-root] h1")).to_contain_text("Yönetici Paneli", timeout=10000)
        expect(page.locator(".os-stat").first).to_be_visible(timeout=10000)

        for tab in ("applications", "businesses", "campaigns", "users", "actions"):
            page.locator(f"[data-admin-tab='{tab}']").click()
            expect(page.locator(f"[data-admin-tab='{tab}']")).to_have_attribute("aria-pressed", "true")
            expect(page.locator("[data-admin-error]")).to_have_text("")

    def test_business_detail_and_campaigns_pages(self):
        page = self.new_page()
        page.goto(self.base + "/campaigns", wait_until="domcontentloaded")
        expect(page.locator("h1")).to_be_visible()

        page.goto(self.base + "/business-detail?id=1", wait_until="domcontentloaded")
        expect(page.locator("h1")).to_be_visible()
        expect(page.locator("[data-save-id='1']")).to_be_visible()
        directions = page.locator("[data-visit-directions='1']")
        expect(directions).to_be_visible()
        self.assertIn("google.com/maps", directions.get_attribute("href") or "")

    def test_mobile_viewport_no_horizontal_overflow(self):
        page = self.new_page(viewport={"width": 390, "height": 844})
        for path in ("/", "/categories", "/campaigns", "/business-detail?id=1"):
            page.goto(self.base + path, wait_until="domcontentloaded")
            page.wait_for_timeout(400)
            overflow = page.evaluate(
                "() => document.documentElement.scrollWidth - window.innerWidth"
            )
            self.assertLessEqual(
                overflow,
                2,
                f"Mobil yatay taşma tespit edildi ({path}): {overflow}px",
            )


if __name__ == "__main__":
    unittest.main()
