"""Tests for /api/businesses/open-status and ?open=1 filtering (#49)."""

import json
import threading
import unittest
from datetime import datetime
from unittest.mock import patch
from urllib.request import urlopen

import hours
from server import make_server


class OpenNowFilterApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def get_json(self, path):
        with urlopen(self.base + path, timeout=5) as response:
            return json.load(response)

    def test_open_now_filter_at_2330_returns_only_late_night_cafes(self):
        late_night = datetime(2026, 12, 14, 23, 30, tzinfo=hours.istanbul_tz())
        with patch("hours.now_istanbul", return_value=late_night):
            statuses = self.get_json("/api/businesses/open-status")
            self.assertEqual(statuses["1"]["state"], "closed")  # Mavi Kafe closes at 23:00
            self.assertEqual(statuses["5"]["state"], "open")    # Teras Kahve open until 01:00

            open_cafes = self.get_json("/api/businesses?categoryId=2&open=1")
            ids = [item["id"] for item in open_cafes]
            self.assertIn(5, ids)
            self.assertNotIn(1, ids)
            self.assertNotIn(7, ids)


if __name__ == "__main__":
    unittest.main()
