import json
import unittest
from pathlib import Path


class DemoDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "data" / "demo.json"
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
        cls.categories = data["categories"]
        cls.businesses = data["businesses"]

    def assert_positive_unique_ids(self, records):
        ids = [record["id"] for record in records]
        for record_id in ids:
            self.assertIs(type(record_id), int)
            self.assertGreater(record_id, 0)
        self.assertEqual(len(ids), len(set(ids)), "Duplicate IDs found")

    def test_category_ids_are_positive_and_unique(self):
        self.assert_positive_unique_ids(self.categories)

    def test_business_ids_are_positive_and_unique(self):
        self.assert_positive_unique_ids(self.businesses)

    def test_business_category_references(self):
        categories = {item["id"]: item["name"] for item in self.categories}
        for business in self.businesses:
            with self.subTest(business_id=business["id"]):
                category_id = business["categoryId"]
                self.assertIs(type(category_id), int)
                self.assertIn(category_id, categories)
                self.assertEqual(business["categoryName"], categories[category_id])

    def assert_required_text(self, record, fields):
        for field in fields:
            self.assertIn(field, record)
            self.assertIsInstance(record[field], str)
            self.assertTrue(record[field].strip(), f"Empty field: {field}")

    def test_category_required_fields(self):
        for category in self.categories:
            with self.subTest(category_id=category["id"]):
                self.assert_required_text(category, ("name", "mapIcon", "image"))

    def test_business_required_fields(self):
        for business in self.businesses:
            with self.subTest(business_id=business["id"]):
                self.assert_required_text(
                    business, ("name", "categoryName", "address", "description")
                )
                for field in ("categoryId", "latitude", "longitude", "rating"):
                    self.assertIn(field, business)
                    self.assertIn(type(business[field]), (int, float))

    def test_coordinate_ranges(self):
        for business in self.businesses:
            with self.subTest(business_id=business["id"]):
                for field, lower, upper in (
                    ("latitude", -90, 90), ("longitude", -180, 180)
                ):
                    value = business[field]
                    self.assertIn(type(value), (int, float))
                    self.assertTrue(lower <= value <= upper, f"Invalid {field}: {value}")

    def test_rating_range(self):
        for business in self.businesses:
            with self.subTest(business_id=business["id"]):
                rating = business["rating"]
                self.assertIn(type(rating), (int, float))
                self.assertTrue(0 <= rating <= 5)

    def test_every_category_has_a_business(self):
        used_ids = {business["categoryId"] for business in self.businesses}
        for category in self.categories:
            with self.subTest(category_id=category["id"]):
                self.assertIn(category["id"], used_ids)

    def test_existing_business_ids_are_preserved(self):
        business_ids = {business["id"] for business in self.businesses}
        self.assertTrue(set(range(1, 14)).issubset(business_ids))


if __name__ == "__main__":
    unittest.main()
