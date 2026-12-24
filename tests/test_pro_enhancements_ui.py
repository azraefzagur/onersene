"""UI contract tests for Issue #150 discount preview, admin tools, and discovery UX."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent


class ProEnhancementsUITests(unittest.TestCase):
    def _read(self, name):
        return (ROOT / name).read_text(encoding="utf-8")

    def test_business_js_budget_discount_and_preview_hooks(self):
        src = self._read("business.js")
        for token in (
            "data-campaign-discount-preview",
            "describeBudgetDiscount",
            "trip32-savings",
            "catalog-budget-summary",
        ):
            self.assertIn(token, src)

    def test_admin_js_system_backup_and_csv_export(self):
        src = self._read("admin.js")
        for token in (
            "data-admin-backup",
            "data-admin-export-csv",
            "exportActionsCsv",
            "/api/admin/system",
            "/api/admin/backup",
        ):
            self.assertIn(token, src)

    def test_search_shortcut_without_random_picker(self):
        src = self._read("discovery.js")
        self.assertIn('aria-keyshortcuts="/"', src)
        self.assertNotIn("data-surprise-place", src)
        self.assertNotIn("pickSurprisePlace", src)

    def test_style_css_defines_new_editorial_components(self):
        css = self._read("style.css")
        for token in (
            ".catalog-budget-summary",
            ".admin-system-grid",
        ):
            self.assertIn(token, css)


if __name__ == "__main__":
    unittest.main()
