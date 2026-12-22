"""Contract tests for the printable QR Menu card generator (#QR-Menu)."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent


class PrintableQrMenuTests(unittest.TestCase):
    def test_printable_qr_menu_uses_existing_qrcode_library_and_png_download(self):
        business_js = (ROOT / "business.js").read_text(encoding="utf-8")
        icons_js = (ROOT / "icons.js").read_text(encoding="utf-8")
        css = (ROOT / "style.css").read_text(encoding="utf-8")

        self.assertIn("qr:", icons_js)
        self.assertIn("function drawQrMenuCanvas(", business_js)
        self.assertIn("function openQrMenuModal(", business_js)
        self.assertIn("window.qrcode(0", business_js)
        self.assertIn('toDataURL("image/png")', business_js)
        self.assertIn("data-open-qr-menu", business_js)
        self.assertIn("data-download-qr-png", business_js)
        self.assertIn("data-detail-menu", business_js)
        self.assertIn("#menu", business_js)
        self.assertIn(".os-qr-dialog", css)
        self.assertIn(".os-qr-canvas", css)


if __name__ == "__main__":
    unittest.main()
