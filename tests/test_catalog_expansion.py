import unittest
import catalog


class ExpandedCatalogTests(unittest.TestCase):
    def test_districts_and_categories(self):
        places = [p for p in catalog.DEMO_BUSINESSES if p["id"] >= 14]
        self.assertGreaterEqual(len(places), 40)
        self.assertEqual(len(set(b["name"] for b in places)), len(places))
        self.assertEqual(len({(b["latitude"], b["longitude"]) for b in places}), len(places))
        for district in ("Maltepe", "Bahçelievler", "Kızılay"):
            self.assertGreaterEqual(sum(p["address"].startswith(district) for p in places), 10)
        for p in places:
            self.assertTrue(set(p["amenities"]) <= catalog.AMENITIES.keys())
            self.assertTrue(39.90 < p["latitude"] < 39.95 and 32.80 < p["longitude"] < 32.88)
        offers = {c["businessId"] for c in catalog.demo_campaigns()}
        for cat in catalog.CATEGORIES:
            ids = {p["id"] for p in places if p["categoryId"] == cat["id"]}
            self.assertTrue(ids & offers, cat)
            self.assertTrue(ids - offers, cat)
