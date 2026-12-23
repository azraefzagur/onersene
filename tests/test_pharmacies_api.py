"""Tests for Ankara daily on-duty pharmacies API, parser, and SPA integration."""

from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.error import URLError

import pharmacies_api
import server

ROOT = Path(__file__).resolve().parent.parent

SAMPLE_AEO_HTML = """
<div class="petition-list">
  <div class="inline-box" data-name="TURUNÇ" data-district="Çankaya">
    <div class="left"><div class="text">
      <h4>TURUNÇ ECZANESİ</h4>
      <p>Mareşal Fevzi Çakmak Cad. No:6/B Beşevler / Çankaya / Ankara
      <br>Beşevler Metrosu Çıkışı <span>03122151737</span></p>
    </div></div>
    <div class="right">
      <a href="https://www.google.com/maps/search/?api=1&query=39.931963,32.829401">Yol Tarifi Alın</a>
      <a href="tel:03122151737">Hemen Arayın</a>
    </div>
  </div>
  <div class="inline-box" data-name="1071" data-district="Çankaya">
    <div class="left"><div class="text">
      <h4>1071 ECZANESİ</h4>
      <p>Kızılırmak Mah. 1443. Cad. No:25 Çukurambar / Çankaya / ANKARA
      <br>Koru Hastanesi yakını <span>03122862186</span></p>
    </div></div>
    <div class="right">
      <a href="https://www.google.com/maps/search/?api=1&query=39.906804,32.811699">Yol Tarifi Alın</a>
      <a href="tel:03122862186">Hemen Arayın</a>
    </div>
  </div>
  <div class="inline-box" data-name="GÜLCE" data-district="Yenimahalle">
    <div class="left"><div class="text">
      <h4>GÜLCE ECZANESİ</h4>
      <p>Mehmet Akif Ersoy Mah. Vatan Cad. No:96/I Yenimahalle / ANKARA
      <br>Onkoloji Hastanesi Karşısı <span>03123349869</span></p>
    </div></div>
    <div class="right">
      <a href="https://www.google.com/maps/search/?api=1&query=39.970468,32.779603">Yol Tarifi Alın</a>
      <a href="tel:03123349869">Hemen Arayın</a>
    </div>
  </div>
  <div class="inline-box" data-name="ZEYNEP ULUCAN" data-district="Ilcesi Belirlenmemis">
    <div class="left"><div class="text">
      <h4>ZEYNEP ULUCAN ECZANESİ</h4>
      <p>Karşıyaka Mah. Cumhuriyet Cad. No:3 Lalahan / ANKARA <span>05010793360</span></p>
    </div></div>
    <div class="right">
      <a href="https://www.google.com/maps/search/?api=1&query=39.964030,33.107439">Yol Tarifi Alın</a>
      <a href="tel:05010793360">Hemen Arayın</a>
    </div>
  </div>
  <div class="inline-box" data-name="ÖZKAN" data-district="Kırıkkale">
    <div class="left"><div class="text">
      <h4>ÖZKAN ECZANESİ</h4>
      <p>Yenidoğan Mah. Cumhuriyet Cad. Merkez / KIRIKKALE <span>03182123484</span></p>
    </div></div>
    <div class="right">
      <a href="https://www.google.com/maps/search/?api=1&query=39.841248,33.508945">Yol Tarifi Alın</a>
      <a href="tel:03182123484">Hemen Arayın</a>
    </div>
  </div>
</div>
"""


class OnDutyPharmaciesTests(unittest.TestCase):
    def setUp(self):
        pharmacies_api.clear_cache()
        self.client = server.create_app().test_client()

    def tearDown(self):
        pharmacies_api.clear_cache()

    def test_parse_aeo_html_filters_kirikkale_and_normalizes_districts(self):
        items = pharmacies_api.parse_aeo_html(SAMPLE_AEO_HTML)
        self.assertEqual(len(items), 4)
        names = [item["name"] for item in items]
        self.assertNotIn("ÖZKAN ECZANESİ", names)

        turunc = items[0]
        self.assertEqual(turunc["name"], "TURUNÇ ECZANESİ")
        self.assertEqual(turunc["district"], "Çankaya")
        self.assertEqual(turunc["note"], "Beşevler Metrosu Çıkışı")
        self.assertEqual(turunc["phone"], "03122151737")
        self.assertAlmostEqual(turunc["latitude"], 39.931963, places=5)
        self.assertAlmostEqual(turunc["longitude"], 32.829401, places=5)
        self.assertIn("39.931963,32.829401", turunc["mapsUrl"])

        lalahan = next(item for item in items if item["name"] == "ZEYNEP ULUCAN ECZANESİ")
        self.assertEqual(lalahan["district"], "Mamak")

    def test_api_sorts_by_user_location_and_filters_by_district_and_query(self):
        parsed = pharmacies_api.parse_aeo_html(SAMPLE_AEO_HTML)
        with patch.object(pharmacies_api, "fetch_aeo_pharmacies", return_value=parsed) as mocked:
            # Near Onkoloji Hastanesi (Yenimahalle) -> GÜLCE must be closest.
            res = self.client.get("/api/pharmacies/on-duty?date=2026-12-23&lat=39.970&lng=32.780")
            self.assertEqual(res.status_code, 200)
            body = res.get_json()
            self.assertEqual(body["city"], "Ankara")
            self.assertEqual(body["date"], "2026-12-23")
            self.assertEqual(body["locationSource"], "user")
            self.assertEqual(body["total"], 4)
            self.assertEqual(body["items"][0]["name"], "GÜLCE ECZANESİ")
            self.assertLess(body["items"][0]["distanceKm"], 0.2)
            self.assertEqual(
                [item["distanceKm"] for item in body["items"]],
                sorted(item["distanceKm"] for item in body["items"]),
            )
            self.assertEqual(body["districts"], ["Çankaya", "Mamak", "Yenimahalle"])

            # Second request for same date hits in-memory cache.
            res_cankaya = self.client.get("/api/pharmacies/on-duty?date=2026-12-23&district=cankaya&q=koru")
            self.assertEqual(res_cankaya.status_code, 200)
            cankaya_body = res_cankaya.get_json()
            self.assertEqual(cankaya_body["locationSource"], "default")
            self.assertEqual(cankaya_body["total"], 1)
            self.assertEqual(cankaya_body["items"][0]["name"], "1071 ECZANESİ")
            self.assertEqual(mocked.call_count, 1)

    def test_api_validates_coordinates_and_date(self):
        bad_cases = (
            "/api/pharmacies/on-duty?lat=39.9",
            "/api/pharmacies/on-duty?lng=32.8",
            "/api/pharmacies/on-duty?lat=abc&lng=32.8",
            "/api/pharmacies/on-duty?lat=95&lng=32.8",
            "/api/pharmacies/on-duty?date=23-12-2026",
            "/api/pharmacies/on-duty?date=2026-02-31",
        )
        for path in bad_cases:
            with self.subTest(path=path):
                res = self.client.get(path)
                self.assertEqual(res.status_code, 400)

    def test_api_handles_upstream_failure_and_stale_cache_fallback(self):
        with patch.object(pharmacies_api, "fetch_aeo_pharmacies", side_effect=URLError("down")):
            res = self.client.get("/api/pharmacies/on-duty?date=2026-12-23")
            self.assertEqual(res.status_code, 503)
            self.assertIn("message", res.get_json())

        # Populate cache, expire TTL, then simulate upstream outage -> stale fallback succeeds.
        parsed = pharmacies_api.parse_aeo_html(SAMPLE_AEO_HTML)
        with patch.object(pharmacies_api, "fetch_aeo_pharmacies", return_value=parsed):
            self.assertEqual(self.client.get("/api/pharmacies/on-duty?date=2026-12-23").status_code, 200)
        pharmacies_api._cache["2026-12-23"]["fetched_at"] -= pharmacies_api.CACHE_TTL_SECONDS + 10
        with patch.object(pharmacies_api, "fetch_aeo_pharmacies", side_effect=URLError("down")):
            res = self.client.get("/api/pharmacies/on-duty?date=2026-12-23")
            self.assertEqual(res.status_code, 200)
            body = res.get_json()
            self.assertTrue(body["stale"])
            self.assertEqual(body["total"], 4)

    def test_spa_route_static_script_and_navigation_wiring(self):
        spa = self.client.get("/pharmacies")
        self.assertEqual(spa.status_code, 200)
        self.assertIn("text/html", spa.headers["Content-Type"])
        self.assertIn("/pharmacies.js", spa.data.decode("utf-8"))

        script = self.client.get("/pharmacies.js")
        self.assertEqual(script.status_code, 200)
        self.assertEqual(script.headers["Content-Type"], "application/javascript; charset=utf-8")

        discovery_js = (ROOT / "discovery.js").read_text(encoding="utf-8")
        self.assertIn('"/pharmacies"', discovery_js)
        self.assertIn("OnersenePharmacies", discovery_js)

    def test_chat_integration_fetches_live_on_duty_pharmacies(self):
        business_js = (ROOT / "business.js").read_text(encoding="utf-8")
        self.assertIn("/api/pharmacies/on-duty", business_js)
        self.assertIn("isOnDutyPharmacyQuery", business_js)
        self.assertIn("extractPharmacyFilter", business_js)
        self.assertIn("pharmacyChatEntry", business_js)
        self.assertIn("refreshLatestPharmacyChat", business_js)
        self.assertIn("os-pharmacy-chat-card", business_js)
        self.assertIn("data-aeo-link", business_js)
        self.assertIn("onPharmacies", business_js)
        self.assertIn("data-pharmacy-chat-focus", business_js)

        discovery_js = (ROOT / "discovery.js").read_text(encoding="utf-8")
        self.assertIn("showOnDutyPharmacies", discovery_js)
        self.assertIn("pharmacy-map-pin", discovery_js)
        self.assertIn("pharmacy-pin-label", discovery_js)
        self.assertIn("disableClustering: true", discovery_js)

        discovery_map_js = (ROOT / "discovery-map.js").read_text(encoding="utf-8")
        self.assertIn("disableClustering", discovery_map_js)


if __name__ == "__main__":
    unittest.main()
