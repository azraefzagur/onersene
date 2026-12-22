"""Tests for side-by-side 2-place comparison API and Categories UI."""

from pathlib import Path

from test_business_api import BusinessApiCase

ROOT = Path(__file__).resolve().parent.parent


class PlaceComparisonTests(BusinessApiCase):
    def test_compare_api_returns_two_places_with_price_hours_amenities_and_campaigns(self):
        data = self.get("/api/businesses/compare?ids=1,2")
        self.assertEqual(len(data["items"]), 2)
        first, second = data["items"]
        self.assertEqual(first["id"], 1)
        self.assertEqual(second["id"], 2)
        for item in (first, second):
            self.assertIn("priceLabel", item)
            self.assertIn("openStatus", item)
            self.assertIn("openingHoursSummary", item)
            self.assertIn("amenities", item)
            self.assertIn("campaigns", item)
        self.assertIsInstance(data["amenityMatrix"], list)

    def test_compare_api_validates_id_count_uniqueness_and_existence(self):
        self.call("GET", "/api/businesses/compare?ids=1", expect=400)
        self.call("GET", "/api/businesses/compare?ids=1,1", expect=400)
        self.call("GET", "/api/businesses/compare?ids=1,999999", expect=404)

    def test_categories_ui_includes_compare_toggle_tray_and_table_modal(self):
        discovery = (ROOT / "discovery.js").read_text(encoding="utf-8")
        css = (ROOT / "style.css").read_text(encoding="utf-8")
        self.assertIn("data-compare-toggle", discovery)
        self.assertIn("data-compare-bar", discovery)
        self.assertIn("data-compare-dialog", discovery)
        self.assertIn("/api/businesses/compare?ids=", discovery)
        self.assertIn(".compare-table", css)
        self.assertIn(".compare-tray", css)
