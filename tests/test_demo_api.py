import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import urlopen

from server import Handler, search_text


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
        self.assertEqual([item["id"] for item in all_businesses], list(range(1, 56)))
        for category in self.get_json("/api/categories"):
            self.assertTrue(
                self.get_json(f"/api/businesses?categoryId={category['id']}"),
                f"{category['name']} kategorisi boş olmamalı",
            )
        self.assertEqual(
            [item["id"] for item in self.get_json("/api/businesses?categoryId=2&q=teras")],
            [5],
        )
        self.assertEqual(self.get_json("/api/businesses?categoryId=1&q=kafe"), [])
        self.assertEqual(
            [item["id"] for item in self.get_json("/api/businesses?q=maltepe")],
            [5, 6, 10, 11, 14, 17, 20, 23, 26, 29, 32, 35, 38, 41, 44, 47, 50, 53],
        )
        self.assertEqual(
            [item["id"] for item in self.get_json("/api/businesses")],
            list(range(1, 56)),
        )

    def test_search_returns_filtered_items_and_total(self):
        result = self.get_json("/api/businesses/search?q=market&page=1&pageSize=12")
        self.assertEqual(result["total"], 9)
        self.assertEqual([item["id"] for item in result["items"]], [3, 9, 10, 26, 27, 28, 29, 30, 31])
        page_two = self.get_json("/api/businesses/search?q=market&page=2&pageSize=2")
        self.assertEqual(page_two["total"], 9)
        self.assertEqual([item["id"] for item in page_two["items"]], [10, 26])

    def test_business_detail_and_missing_id(self):
        business = self.get_json("/api/businesses/1")
        self.assertEqual(business["name"], "Mavi Kafe")
        self.assertEqual(business["categoryId"], 2)
        with self.assertRaises(HTTPError) as error:
            urlopen(self.base + "/api/businesses/999")
        self.assertEqual(error.exception.code, 404)
        error.exception.close()

    def test_invalid_filters_and_pagination_are_rejected(self):
        for path in (
            "/api/businesses?categoryId=abc",
            "/api/businesses/search?page=0",
            "/api/businesses/search?pageSize=-1",
        ):
            with self.subTest(path=path):
                with self.assertRaises(HTTPError) as error:
                    urlopen(self.base + path)
                self.assertEqual(error.exception.code, 400)
                error.exception.close()

        for path in (
            "/api/businesses?categoryId=",
            "/api/businesses?categoryId=1&categoryId=2",
            "/api/businesses/search?page=1.5",
            "/api/businesses/search?pageSize=0",
        ):
            with self.subTest(path=path):
                with self.assertRaises(HTTPError) as error:
                    urlopen(self.base + path)
                self.assertEqual(error.exception.code, 400)
                payload = json.load(error.exception)
                self.assertIn("message", payload)
                self.assertIn("field", payload)
                error.exception.close()

        with self.assertRaises(HTTPError) as error:
            urlopen(self.base + "/api/businesses?categoryId=999")
        self.assertEqual(error.exception.code, 404)
        error.exception.close()

    def test_unknown_api_routes_return_json_404(self):
        for path in ("/api/businesses/not-an-id", "/api/unknown"):
            with self.subTest(path=path):
                with self.assertRaises(HTTPError) as error:
                    urlopen(self.base + path)
                self.assertEqual(error.exception.code, 404)
                self.assertIn("message", json.load(error.exception))
                error.exception.close()

    def test_search_normalization_handles_turkish_i_and_accents(self):
        self.assertEqual(search_text("İSTANBUL"), "istanbul")
        self.assertEqual(search_text("IŞIK"), "isik")
        self.assertEqual(search_text("Çarşı"), "carsi")

    def test_discovery_map_module_is_served_before_discovery_script(self):
        with urlopen(self.base + "/discovery-map.js") as response:
            self.assertEqual(response.status, 200)
            self.assertIn("application/javascript", response.headers["Content-Type"])
            map_script = response.read().decode("utf-8")
        self.assertIn("window.DiscoveryMap", map_script)

        with urlopen(self.base + "/") as response:
            html = response.read().decode("utf-8")
        map_pos = html.find("discovery-map.js")
        discovery_pos = html.find("discovery.js")
        self.assertNotEqual(map_pos, -1)
        self.assertNotEqual(discovery_pos, -1)
        self.assertLess(map_pos, discovery_pos)


if __name__ == "__main__":
    unittest.main()
