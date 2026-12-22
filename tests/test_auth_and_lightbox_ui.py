"""Contract tests for the refreshed /auth screen and /business-detail photo lightbox."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent


class AuthAndLightboxUITests(unittest.TestCase):
    def test_auth_screen_uses_editorial_card_and_preserves_form_hook(self):
        account = (ROOT / "account.js").read_text(encoding="utf-8")
        css = (ROOT / "style.css").read_text(encoding="utf-8")
        self.assertIn("account-auth-card", account)
        self.assertIn("account-auth-head", account)
        self.assertIn("account-auth-form", account)
        self.assertIn(".account-auth-card", css)

    def test_business_detail_gallery_supports_keyboard_lightbox(self):
        business = (ROOT / "business.js").read_text(encoding="utf-8")
        css = (ROOT / "style.css").read_text(encoding="utf-8")
        self.assertIn("function openPhotoLightbox(", business)
        self.assertIn("data-lightbox-index", business)
        self.assertIn("data-lightbox-prev", business)
        self.assertIn("data-lightbox-next", business)
        self.assertIn("Escape", business)
        self.assertIn("ArrowLeft", business)
        self.assertIn("ArrowRight", business)
        self.assertIn(".os-lightbox", css)


if __name__ == "__main__":
    unittest.main()
