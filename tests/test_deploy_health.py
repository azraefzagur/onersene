"""Tests for production WSGI entry point and /api/health endpoint (#34)."""

import json
import unittest

import wsgi


class ProductionDeployTests(unittest.TestCase):
    def test_health_endpoint_returns_ok_json(self):
        client = wsgi.app.test_client()
        response = client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "application/json; charset=utf-8")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(json.loads(response.data), {"status": "ok"})


if __name__ == "__main__":
    unittest.main()
