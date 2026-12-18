"""Tests for category-scoped amenity filtering (/api/amenities?categoryId=...)."""

import catalog
from test_business_api import BusinessApiCase


class CategoryAmenitiesTests(BusinessApiCase):
    def test_amenities_narrow_by_category(self):
        all_amenities = self.get("/api/amenities")
        self.assertEqual(len(all_amenities), len(catalog.AMENITIES))

        # Pharmacy category (id=8): should not include irrelevant cafe/restaurant amenities like wifi or sea_view.
        pharmacy_keys = {item["key"] for item in self.get("/api/amenities?categoryId=8")}
        expected_pharmacy = set()
        for biz in catalog.DEMO_BUSINESSES:
            if biz["categoryId"] == 8:
                expected_pharmacy.update(biz.get("amenities") or [])
        self.assertEqual(pharmacy_keys, expected_pharmacy)
        self.assertNotIn("wifi", pharmacy_keys)
        self.assertNotIn("sea_view", pharmacy_keys)

        # Cafe category (id=2): includes cafe amenities such as wifi and quiet.
        cafe_keys = {item["key"] for item in self.get("/api/amenities?categoryId=2")}
        self.assertIn("wifi", cafe_keys)
        self.assertIn("quiet", cafe_keys)

        # Invalid categoryId validation.
        self.call("GET", "/api/amenities?categoryId=abc", expect=400)
        self.call("GET", "/api/amenities?categoryId=0", expect=400)
        self.call("GET", "/api/amenities?categoryId=999", expect=404)

    def test_owner_business_amenities_included_for_category(self):
        owner = self.register("eczane@example.com", role="business")
        self.create_business(owner, name="Yeni Eczane", categoryId=8, amenities=["accessible", "kids"])
        pharmacy_keys = {item["key"] for item in self.get("/api/amenities?categoryId=8")}
        self.assertIn("kids", pharmacy_keys)
