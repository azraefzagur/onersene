"""HTTP security headers and Docker hardening tests for Issue #85."""

from pathlib import Path
import unittest

import server

ROOT = Path(__file__).resolve().parent.parent


class SecurityHardeningTests(unittest.TestCase):
    def setUp(self):
        self.client = server.create_app().test_client()

    def test_html_response_includes_security_headers_and_csp(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(res.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(res.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        self.assertIn("geolocation=(self)", res.headers.get("Permissions-Policy", ""))
        csp = res.headers.get("Content-Security-Policy", "")
        self.assertIn("default-src 'self'", csp)
        self.assertIn("frame-ancestors 'none'", csp)

    def test_google_login_resources_allowed_by_csp(self):
        policy = self.client.get("/").headers["Content-Security-Policy"]
        rules = {name: values for name, *values in
                 (part.split() for part in policy.split(";") if part.strip())}
        base = "https://accounts.google.com/gsi/"
        for directive, path in (("script-src", "client"), ("style-src", "style"), ("frame-src", "")):
            self.assertIn(base + path, rules[directive])
            self.assertNotIn("*", rules[directive])
            self.assertNotIn("https:", rules[directive])
        self.assertEqual(rules["frame-ancestors"], ["'none'"])

    def test_api_response_includes_security_headers(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(res.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(res.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")

    def test_dockerfile_uses_non_root_user_and_healthcheck(self):
        dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("USER appuser", dockerfile)
        self.assertIn("HEALTHCHECK", dockerfile)
        self.assertIn("/api/health", dockerfile)


if __name__ == "__main__":
    unittest.main()
