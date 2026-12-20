"""Verification UI contract tests for Issue #83."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent


class VerificationUITests(unittest.TestCase):
    def test_business_panel_has_verification_banner_and_submit(self):
        source = (ROOT / "business.js").read_text(encoding="utf-8")
        self.assertIn("data-submit-verification", source)
        self.assertIn("/api/my/business/submit", source)
        self.assertIn("data-verification-status", source)
        for label in ("Taslak", "Onay bekliyor", "Onaylandı", "Reddedildi", "statusNote"):
            self.assertIn(label, source)

    def test_discovery_renders_verified_badge(self):
        source = (ROOT / "discovery.js").read_text(encoding="utf-8")
        self.assertIn("function verifiedBadge", source)
        self.assertIn("os-verified-badge", source)
        self.assertIn("Doğrulanmış işletme", source)
        self.assertIn("verifiedBadge(business, true)", source)
        self.assertIn("verifiedBadge(business)", source)


if __name__ == "__main__":
    unittest.main()
