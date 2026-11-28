import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import urlopen

from server import Handler


class DemoApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def get_json(self, path):
        with urlopen(self.base + path) as response:
            return json.load(response)

    def test_category_and_text_filters_combine_and_clear(self):
        all_businesses = self.get_json("/api/businesses")
        self.assertEqual([item["id"] for item in all_businesses], list(range(1, 14)))
        for category in self.get_json("/api/categories"):
            self.assertTrue(
                self.get_json(f"/api/businesses?categoryId={category['id']}"),
                f"{category['name']} kategorisi boş olmamalı",
            )
        self.assertEqual(
            [item["id"] for item in self.get_json("/api/businesses?categoryId=2&q=sahil")],
            [5],
        )
        self.assertEqual(self.get_json("/api/businesses?categoryId=1&q=kafe"), [])
        self.assertEqual(
            [item["id"] for item in self.get_json("/api/businesses?q=besiktas")],
            [1, 6, 11],
        )
        self.assertEqual(
            [item["id"] for item in self.get_json("/api/businesses")],
            list(range(1, 14)),
        )

    def test_search_returns_filtered_items_and_total(self):
        result = self.get_json("/api/businesses/search?q=market&page=1&pageSize=12")
        self.assertEqual(result["total"], 3)
        self.assertEqual([item["id"] for item in result["items"]], [3, 9, 10])
        page_two = self.get_json("/api/businesses/search?q=market&page=2&pageSize=2")
        self.assertEqual(page_two["total"], 3)
        self.assertEqual([item["id"] for item in page_two["items"]], [10])

    def test_business_detail_and_missing_id(self):
        business = self.get_json("/api/businesses/1")
        self.assertEqual(business["name"], "Mavi Kafe")
        self.assertEqual(business["categoryId"], 2)
        with self.assertRaises(HTTPError) as error:
            urlopen(self.base + "/api/businesses/999")
        self.assertEqual(error.exception.code, 404)
        error.exception.close()


if __name__ == "__main__":
    unittest.main()
