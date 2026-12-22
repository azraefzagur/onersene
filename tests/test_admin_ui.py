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

    def test_profile_shows_admin_nav_link_for_admins(self):
        source = (ROOT / "account.js").read_text(encoding="utf-8")
        self.assertIn('href="/admin"', source)
        self.assertIn("data-admin-nav-link", source)
        self.assertIn('user?.role !== "admin"', source)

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
