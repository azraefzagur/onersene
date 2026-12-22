"""Tests for menu item availability / sold-out toggle."""

from pathlib import Path

from test_business_api import BusinessApiCase

ROOT = Path(__file__).resolve().parent.parent


class MenuAvailabilityTests(BusinessApiCase):
    def test_menu_item_defaults_available_and_can_toggle_sold_out(self):
        owner = self.register("menu@example.com", role="business")
        business = self.create_business(owner, name="Fırın Kafe", categoryId=2)

        _, item = self.call(
            "POST",
            "/api/my/menu",
            {"section": "Tatlılar", "name": "San Sebastian", "description": "Taze günlük", "price": 180},
            client=owner,
            expect=201,
        )
        self.assertTrue(item["isAvailable"])

        _, sold_out = self.call(
            "PUT",
            f"/api/my/menu/{item['id']}",
            {**item, "isAvailable": False},
            client=owner,
            expect=200,
        )
        self.assertFalse(sold_out["isAvailable"])

        extras = self.get(f"/api/businesses/{business['id']}/extras")
        self.assertEqual(len(extras["menu"]), 1)
        self.assertFalse(extras["menu"][0]["isAvailable"])

        _, available = self.call(
            "PUT",
            f"/api/my/menu/{item['id']}",
            {**sold_out, "isAvailable": True},
            client=owner,
            expect=200,
        )
        self.assertTrue(available["isAvailable"])

    def test_menu_ui_has_sold_out_toggle_and_visitor_badge(self):
        source = (ROOT / "business.js").read_text(encoding="utf-8")
        css = (ROOT / "style.css").read_text(encoding="utf-8")
        self.assertIn("data-toggle-menu", source)
        self.assertIn("os-menu-item-sold-out", source)
        self.assertIn("os-sold-out-badge", source)
        self.assertIn('name="isAvailable"', source)
        self.assertIn(".os-menu-item-sold-out", css)
        self.assertIn(".os-sold-out-badge", css)
