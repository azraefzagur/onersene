"""Admin panel UX contract tests for Issue #84."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent


class AdminUXTests(unittest.TestCase):
    def test_admin_panel_uses_modal_not_window_prompt_and_has_search(self):
        source = (ROOT / "admin.js").read_text(encoding="utf-8")
        self.assertNotIn("window.prompt", source)
        self.assertIn("data-admin-reason-dialog", source)
        self.assertIn("data-admin-search", source)
        self.assertIn("filterItems", source)

    def test_inline_admin_area(self):
        account = (ROOT / "account.js").read_text(encoding="utf-8")
        admin = (ROOT / "admin.js").read_text(encoding="utf-8")
        discovery = (ROOT / "discovery.js").read_text(encoding="utf-8")
        self.assertNotIn('href="/admin"', account)
        self.assertNotIn("data-admin-nav-link", account)
        self.assertNotIn("Örnek veriler", discovery)
        self.assertIn('location.pathname === "/admin"', discovery)
        self.assertIn("data-home-admin", discovery)
        self.assertIn("window.OnerseneAdmin.renderAdmin(host)", discovery)
        self.assertIn('store.currentUser()?.role !== "admin"', admin)
        self.assertNotIn("data-admin-login", admin)

    def test_admin_panel_has_application_preview_and_action_filters(self):
        source = (ROOT / "admin.js").read_text(encoding="utf-8")
        api_source = (ROOT / "admin_api.py").read_text(encoding="utf-8")
        self.assertIn("data-admin-preview-dialog", source)
        self.assertIn("data-admin-preview", source)
        self.assertIn("data-admin-action-filter", source)
        self.assertIn('"actions"', source)
        self.assertIn("cover_photo_for", api_source)


if __name__ == "__main__":
    unittest.main()
