"""Tests for server-side address geocoding (/api/my/geocode)."""

import json
from unittest.mock import patch
from urllib.error import URLError

import business_api
import geocoder
from test_business_api import BusinessApiCase

ISTANBUL_SAMPLES = {
    "Moda Caddesi, Kadıköy, İstanbul": (40.9854, 29.0268, "Moda Caddesi, Kadıköy, İstanbul, Türkiye"),
    "Barbaros Bulvarı, Beşiktaş, İstanbul": (41.0462, 29.0073, "Barbaros Bulvarı, Beşiktaş, İstanbul, Türkiye"),
    "İstiklal Caddesi, Beyoğlu, İstanbul": (41.0337, 28.9778, "İstiklal Caddesi, Beyoğlu, İstanbul, Türkiye"),
    "Bağdat Caddesi, Kadıköy, İstanbul": (40.9636, 29.0767, "Bağdat Caddesi, Kadıköy, İstanbul, Türkiye"),
    "Üsküdar Meydanı, Üsküdar, İstanbul": (41.0265, 29.0153, "Üsküdar Meydanı, Üsküdar, İstanbul, Türkiye"),
}


class GeocodeApiTests(BusinessApiCase):
    def setUp(self):
        super().setUp()
        geocoder.clear_cache()
        business_api.geocode_requests.clear()

    def test_five_istanbul_addresses_and_cache(self):
        owner = self.register("geo@example.com", role="business")
        calls = []

        def fake_fetch(url, user_agent):
            calls.append((url, user_agent))
            self.assertIn("Onersene", user_agent)
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(url).query)["q"][0]
            lat, lon, display = ISTANBUL_SAMPLES[q]
            return json.dumps([{"lat": str(lat), "lon": str(lon), "display_name": display}]).encode("utf-8")

        with patch.object(geocoder, "_fetch", side_effect=fake_fetch), \
             patch.object(geocoder, "MIN_INTERVAL_SECONDS", 0):
            from urllib.parse import quote
            for address, (lat, lon, display) in ISTANBUL_SAMPLES.items():
                data = self.get(f"/api/my/geocode?q={quote(address)}", owner)
                self.assertAlmostEqual(data["latitude"], lat, places=4)
                self.assertAlmostEqual(data["longitude"], lon, places=4)
                self.assertEqual(data["displayName"], display)
            self.assertEqual(len(calls), 5)
            # Second call for same address uses cache without extra upstream fetch.
            first_addr = next(iter(ISTANBUL_SAMPLES))
            self.get(f"/api/my/geocode?q={quote(first_addr)}", owner)
            self.assertEqual(len(calls), 5)

    def test_auth_validation_not_found_service_error_and_rate_limit(self):
        owner = self.register("geo2@example.com", role="business")
        regular = self.register("user@example.com", role="user")

        # Auth checks
        self.call("GET", "/api/my/geocode?q=Kad%C4%B1k%C3%B6y", expect=401)
        self.call("GET", "/api/my/geocode?q=Kad%C4%B1k%C3%B6y", client=regular, expect=403)

        # Validation
        self.call("GET", "/api/my/geocode?q=ab", client=owner, expect=400)
        self.call("GET", "/api/my/geocode?q=" + ("a" * 201), client=owner, expect=400)

        with patch.object(geocoder, "MIN_INTERVAL_SECONDS", 0):
            # Not found returns 404 with fallback guidance
            with patch.object(geocoder, "_fetch", return_value=b"[]"):
                _, body = self.call("GET", "/api/my/geocode?q=olmayan%20yer%20999", client=owner, expect=404)
                self.assertIn("Haritaya tıklayarak", body["message"])

            # Upstream failure returns 503 with clear message
            with patch.object(geocoder, "_fetch", side_effect=URLError("offline")):
                _, body = self.call("GET", "/api/my/geocode?q=Taksim%20Meydani", client=owner, expect=503)
                self.assertIn("Haritaya tıklayarak", body["message"])

            # Rate limit returns 429
            business_api.geocode_requests.clear()
            with patch.object(business_api.geocode_requests, "count", 1), \
                 patch.object(geocoder, "_fetch", return_value=b'[{"lat":"41.0","lon":"29.0","display_name":"Test"}]'):
                self.call("GET", "/api/my/geocode?q=Be%C5%9Fikta%C5%9F", client=owner, expect=200)
                self.call("GET", "/api/my/geocode?q=%C3%9Csk%C3%BCdar", client=owner, expect=429)
