"""Business accounts, campaigns, menus, the owner dashboard and AI recommendations."""

import gc
import json
import os
import tempfile
import threading
import unittest
from http.cookiejar import CookieJar
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

import business_api
import google_auth
from auth import reset_rate_limits
from recommend import GeminiRecommender
from server import make_server

PASSWORD = "Gizli12345"


class FakeGemini:
    """Stands in for GeminiRecommender so tests never call the network."""

    def __init__(self, answer=None):
        self.answer = answer
        self.calls = []

    @property
    def enabled(self):
        return self.answer is not None

    def choose(self, message, candidates, location_known):
        self.calls.append({"message": message, "ids": [c["business"]["id"] for c in candidates]})
        return self.answer(candidates) if callable(self.answer) else self.answer


def fake_google(credential):
    tokens = {
        "google-ayse": {"sub": "g-1", "email": "ayse@example.com", "name": "Ayşe"},
        "google-owner": {"sub": "g-2", "email": "owner@example.com", "name": "Sahip"},
    }
    if credential not in tokens:
        raise google_auth.GoogleTokenError("Google oturumu doğrulanamadı")
    return tokens[credential]


class BusinessApiCase(unittest.TestCase):
    gemini_answer = None

    @classmethod
    def setUpClass(cls):
        server = make_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{server.server_port}"
        cls.addClassCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(server.shutdown)

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(gc.collect)
        environment = patch.dict(os.environ, {
            "ONERSENE_DB": str(Path(directory.name) / "test.sqlite3"),
            "ONERSENE_SECURE_COOKIE": "0",
            "ONERSENE_AUTO_APPROVE": "1",
        })
        environment.start()
        self.addCleanup(environment.stop)
        self.gemini = FakeGemini(self.gemini_answer)
        for target, value in ((business_api, self.gemini), (google_auth, fake_google)):
            name = "gemini" if target is business_api else "verify_token"
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        for limiter in (business_api.ai_requests, google_auth.attempts):
            limiter.clear()
        reset_rate_limits()

    def client(self):
        return build_opener(HTTPCookieProcessor(CookieJar()))

    def call(self, method, path, body=None, client=None, expect=None, csrf=True):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = Request(self.base + path, data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        if csrf:
            request.add_header("X-Onersene-Request", "1")
        try:
            with (client or build_opener()).open(request, timeout=10) as response:
                status, raw = response.status, response.read()
        except HTTPError as error:
            status, raw = error.code, error.read()
            error.close()
        payload = json.loads(raw) if raw else None
        if expect is not None:
            self.assertEqual(status, expect, payload)
        return status, payload

    def get(self, path, client=None):
        return self.call("GET", path, client=client, expect=200)[1]

    def register(self, email, role="user"):
        client = self.client()
        user = self.call("POST", "/api/auth/register",
                         {"email": email, "password": PASSWORD, "displayName": "Test", "role": role},
                         client=client, expect=201)[1]
        self.assertEqual(user["role"], role)
        return client

    def create_business(self, client, **overrides):
        body = {"name": "Yeni Market", "categoryId": 7, "address": "Maltepe, Çankaya, Ankara",
                "latitude": 39.9289, "longitude": 32.8532, "amenities": ["parking", "card"],
                "description": "Taze ürünler", "openingHours": "08.00–22.00"}
        body.update(overrides)
        return self.call("POST", "/api/my/business", body, client=client, expect=201)[1]["business"]


class PublicCatalogTests(BusinessApiCase):
    def test_demo_extras_campaigns_and_amenities(self):
        extras = self.get("/api/businesses/1/extras")
        self.assertEqual(len(extras["campaigns"]), 1)
        self.assertTrue(extras["menu"])
        self.assertIn("Wi-Fi", extras["amenityLabels"])
        self.call("GET", "/api/businesses/999/extras", expect=404)
        self.assertEqual({c["business"]["id"] for c in self.get("/api/campaigns")}, {1, 4, 7, 10, 15, 19, 22, 25, 26, 31, 33, 37, 40, 43, 44, 49, 51, 55})
        self.assertEqual(len(self.get("/api/amenities")), 15)
        self.assertEqual(self.get("/api/config"), {"googleClientId": None, "aiEnabled": False,
                                                "aiProvider": {"name": "Gemini", "recipient": "Google"}})

    def test_reads_do_not_create_the_database(self):
        for path in ("/api/campaigns", "/api/businesses", "/api/businesses/1/extras", "/api/my/dashboard"):
            self.call("GET", path)
        self.assertFalse(Path(os.environ["ONERSENE_DB"]).exists())


class AccountTypeTests(BusinessApiCase):
    def test_role_is_returned_and_validated(self):
        client = self.register("sahip@example.com", role="business")
        self.assertEqual(self.get("/api/auth/me", client)["role"], "business")
        _, payload = self.call("POST", "/api/auth/register",
                               {"email": "a@example.com", "password": PASSWORD, "displayName": "A", "role": "admin"},
                               expect=400)
        self.assertEqual(payload["field"], "role")
        other = self.client()
        self.call("POST", "/api/auth/login", {"email": "sahip@example.com", "password": PASSWORD}, client=other, expect=200)
        self.assertEqual(self.get("/api/auth/me", other)["role"], "business")

    def test_google_sign_in_creates_then_reuses_account(self):
        client = self.client()
        _, user = self.call("POST", "/api/auth/google", {"credential": "google-owner", "role": "business"},
                            client=client, expect=201)
        self.assertEqual((user["email"], user["displayName"], user["role"]), ("owner@example.com", "Sahip", "business"))
        self.assertEqual(self.get("/api/auth/me", client)["id"], user["id"])
        _, again = self.call("POST", "/api/auth/google", {"credential": "google-owner", "role": "user"}, expect=200)
        self.assertEqual(again["role"], "business", "an existing account keeps its role")
        self.call("POST", "/api/auth/google", {"credential": "sahte"}, expect=401)
        self.call("POST", "/api/auth/google", {"credential": "google-owner"}, csrf=False, expect=403)
        # A Google-only account has no password that could be guessed.
        self.call("POST", "/api/auth/login", {"email": "owner@example.com", "password": "google123"}, expect=401)

    def test_google_links_existing_email_account(self):
        self.register("ayse@example.com")
        _, user = self.call("POST", "/api/auth/google", {"credential": "google-ayse"}, expect=200)
        self.assertEqual(user["role"], "user")
        self.call("POST", "/api/auth/login", {"email": "ayse@example.com", "password": PASSWORD}, expect=200)


class BusinessOwnerFlowTests(BusinessApiCase):
    def test_full_owner_flow_is_visible_to_visitors(self):
        owner = self.register("sahip@example.com", role="business")
        self.assertIsNone(self.get("/api/my/business", owner)["business"])
        self.call("GET", "/api/my/campaigns", client=owner, expect=404)

        business = self.create_business(owner)
        self.assertGreaterEqual(business["id"], 1000)
        self.call("POST", "/api/my/business", {"name": "İkinci", "categoryId": 7, "address": "x",
                                               "latitude": 41, "longitude": 29}, client=owner, expect=409)
        _, campaign = self.call("POST", "/api/my/campaigns", {"title": "Açılışa özel %15", "discountText": "%15"},
                                client=owner, expect=201)
        self.call("POST", "/api/my/menu", {"section": "Fırın", "name": "Ekşi mayalı ekmek", "price": 85},
                  client=owner, expect=201)

        self.assertIn(business["id"], [b["id"] for b in self.get("/api/businesses")])
        self.assertIn(business["id"], [b["id"] for b in self.get("/api/businesses?q=yeni%20market")])
        self.assertEqual(self.get(f"/api/businesses/{business['id']}")["name"], "Yeni Market")
        extras = self.get(f"/api/businesses/{business['id']}/extras")
        self.assertEqual([c["title"] for c in extras["campaigns"]], ["Açılışa özel %15"])
        self.assertEqual([m["name"] for m in extras["menu"]], ["Ekşi mayalı ekmek"])
        self.assertIn("Açılışa özel %15", [c["title"] for c in self.get("/api/campaigns")])

        self.call("PUT", f"/api/my/campaigns/{campaign['id']}", {"title": "Açılışa özel %20", "isActive": False},
                  client=owner, expect=200)
        self.assertEqual(self.get(f"/api/businesses/{business['id']}/extras")["campaigns"], [])

        _, updated = self.call("PUT", "/api/my/business", {**business, "name": "Yeni Market Plus",
                                                           "amenities": ["parking", "open_24h"]}, client=owner, expect=200)
        self.assertEqual(updated["business"]["name"], "Yeni Market Plus")
        self.assertEqual(updated["business"]["amenities"], ["parking", "open_24h"])

    def test_dashboard_counts_visitor_views_and_recommendations(self):
        owner = self.register("ozet@example.com", role="business")
        self.assertIsNone(self.get("/api/my/dashboard", owner)["business"])
        business = self.create_business(owner, latitude=39.921, longitude=32.8403)
        path = f"/api/businesses/{business['id']}/extras"
        self.get(path, owner)  # the owner's own view is not counted
        self.get(path)
        self.get(path)
        self.get(path + "?track=0")
        self.call("POST", "/api/ai/recommend", {"message": "market", "latitude": 39.9209, "longitude": 32.8402}, expect=200)
        data = self.get("/api/my/dashboard", owner)
        self.assertEqual(data["views"]["last7"], 2)
        self.assertEqual(data["views"]["daily"][-1]["count"], 2)
        self.assertEqual(len(data["views"]["daily"]), 7)
        self.assertEqual(data["recommended"]["last7"], 1)
        done = {item["key"]: item["done"] for item in data["checklist"]}
        self.assertEqual((done["description"], done["phone"], done["campaign"]), (True, False, False))
        self.call("POST", "/api/my/campaigns", {"title": "Hafta sonu", "endsOn": "2099-01-01"}, client=owner, expect=201)
        data = self.get("/api/my/dashboard", owner)
        self.assertEqual(len(data["liveCampaigns"]), 1)
        self.assertGreater(data["liveCampaigns"][0]["daysLeft"], 0)
        self.call("GET", "/api/my/dashboard", expect=401)

    def test_owner_cannot_touch_other_owners_records(self):
        first = self.register("bir@example.com", role="business")
        second = self.register("iki@example.com", role="business")
        self.create_business(first)
        self.create_business(second, name="Diğer Kafe", categoryId=2)
        _, campaign = self.call("POST", "/api/my/campaigns", {"title": "Bizim kampanya"}, client=first, expect=201)
        _, item = self.call("POST", "/api/my/menu", {"section": "A", "name": "B", "price": 1}, client=first, expect=201)
        self.call("PUT", f"/api/my/campaigns/{campaign['id']}", {"title": "Ele geçirildi"}, client=second, expect=404)
        self.call("DELETE", f"/api/my/campaigns/{campaign['id']}", client=second, expect=404)
        self.call("DELETE", f"/api/my/menu/{item['id']}", client=second, expect=404)
        self.assertEqual(self.get("/api/my/campaigns", first)[0]["title"], "Bizim kampanya")
        self.call("DELETE", f"/api/my/menu/{item['id']}", client=first, expect=204)

    def test_visitors_and_regular_users_cannot_manage(self):
        self.call("GET", "/api/my/business", expect=401)
        self.call("POST", "/api/my/campaigns", {"title": "x"}, expect=401)
        user = self.register("normal@example.com")
        self.call("POST", "/api/my/business", {"name": "x"}, client=user, expect=403)
        self.call("GET", "/api/my/menu", client=user, expect=403)
        owner = self.register("sahip@example.com", role="business")
        self.call("POST", "/api/my/campaigns", {"title": "x"}, client=owner, csrf=False, expect=403)

    def test_invalid_business_campaign_and_menu_data(self):
        owner = self.register("veri@example.com", role="business")
        base = {"name": "X", "categoryId": 7, "address": "Adres", "latitude": 41, "longitude": 29}
        for override, field in [({"categoryId": 999}, "categoryId"), ({"latitude": 200}, "latitude"),
                                ({"name": ""}, "name"), ({"amenities": ["havuz"]}, "amenities"),
                                ({"longitude": "abc"}, "longitude")]:
            _, payload = self.call("POST", "/api/my/business", {**base, **override}, client=owner, expect=400)
            self.assertEqual(payload["field"], field)
        self.create_business(owner)
        _, payload = self.call("POST", "/api/my/campaigns",
                               {"title": "T", "startsOn": "2026-05-10", "endsOn": "2026-05-01"}, client=owner, expect=400)
        self.assertEqual(payload["field"], "endsOn")
        self.call("POST", "/api/my/campaigns", {"title": "T", "startsOn": "10.05.2026"}, client=owner, expect=400)
        self.call("POST", "/api/my/menu", {"section": "A", "name": "B", "price": -5}, client=owner, expect=400)
        self.call("POST", "/api/my/menu", {"section": "A", "name": "B"}, client=owner, expect=400)


class RecommendationRuleTests(BusinessApiCase):
    def recommend(self, message, **location):
        return self.call("POST", "/api/ai/recommend", {"message": message, **location}, expect=200)[1]

    def test_market_question_returns_three_markets(self):
        result = self.recommend("Yakında bir market var mı?", latitude=39.9209, longitude=32.8402)
        self.assertEqual(result["source"], "rules")
        self.assertEqual(result["category"]["name"], "Market")
        self.assertEqual(len(result["recommendations"]), 3)
        self.assertTrue(all(r["business"]["categoryName"] == "Market" for r in result["recommendations"]))
        self.assertEqual(result["recommendations"][0]["business"]["id"], 10)  # closest, with a campaign
        self.assertTrue(result["recommendations"][0]["campaigns"])
        reason = result["recommendations"][0]["reason"]
        self.assertNotIn("uzaklıkta", reason)
        self.assertNotIn("puanı", reason)

    def test_cafe_question_uses_physical_conditions(self):
        result = self.recommend("Laptopla çalışabileceğim sessiz bir kafe", latitude=39.9259, longitude=32.8482)
        self.assertEqual(result["category"]["name"], "Kafe")
        self.assertEqual({a["key"] for a in result["detectedAmenities"]}, {"outlets", "quiet"})
        self.assertTrue(all(r["business"]["categoryName"] == "Kafe" for r in result["recommendations"]))
        self.assertIn(result["recommendations"][0]["business"]["id"], (1, 4))
        self.assertIn("Sessiz ortam", result["recommendations"][0]["matchedAmenities"])

    def test_new_business_campaign_is_recommended(self):
        owner = self.register("yeni@example.com", role="business")
        business = self.create_business(owner, latitude=39.921, longitude=32.8403)
        self.call("POST", "/api/my/campaigns", {"title": "Bugüne özel"}, client=owner, expect=201)
        result = self.recommend("market", latitude=39.9209, longitude=32.8402)
        self.assertEqual(result["recommendations"][0]["business"]["id"], business["id"])

    def test_without_location_uses_city_center_and_validates_input(self):
        result = self.recommend("eczane")
        self.assertFalse(result["locationUsed"])
        self.assertEqual(len(result["recommendations"]), 3)
        self.call("POST", "/api/ai/recommend", {"message": ""}, expect=400)
        self.call("POST", "/api/ai/recommend", {"message": "x" * 501}, expect=400)
        self.call("POST", "/api/ai/recommend", {"message": "kafe"}, csrf=False, expect=403)

    def test_rate_limit(self):
        with patch.object(business_api.ai_requests, "count", 2):
            self.recommend("kafe")
            self.recommend("kafe")
            self.call("POST", "/api/ai/recommend", {"message": "kafe"}, expect=429)


class RecommendationGeminiTests(BusinessApiCase):
    @staticmethod
    def gemini_answer(candidates):
        ids = [c["business"]["id"] for c in candidates]
        return {"intro": "İşte önerilerim.",
                "recommendations": [{"businessId": 999, "reason": "uydurma"},
                                    {"businessId": ids[-1], "reason": "Sonuncuyu seçtim."},
                                    {"businessId": ids[-1], "reason": "Tekrar"}]}

    def test_gemini_choice_is_kept_and_invalid_ids_are_dropped(self):
        result = self.call("POST", "/api/ai/recommend", {"message": "market lazım"}, expect=200)[1]
        self.assertEqual(result["source"], "ai")
        self.assertIn(result["recommendations"][0]["business"]["name"], result["intro"])
        ids = [r["business"]["id"] for r in result["recommendations"]]
        self.assertEqual(len(set(ids)), 1)
        self.assertNotIn(999, ids)
        self.assertEqual(result["recommendations"][0]["reason"], "Sonuncuyu seçtim.")
        self.assertTrue(all(r["business"]["categoryName"] == "Market" for r in result["recommendations"]))
        candidates = self.gemini.calls[0]["ids"]
        self.assertEqual(len(candidates), 3)
        self.assertEqual(len(set(candidates)), 3)
        self.assertTrue(set(candidates) <= {3, 9, 10, 26, 27, 28, 29, 30, 31})
        self.assertEqual(result["recommendations"][0]["business"]["id"], candidates[-1])


class GeminiRecommenderTests(unittest.TestCase):
    def test_parses_structured_output_and_handles_refusal(self):
        captured = {}

        class Messages:
            def __init__(self, stop_reason):
                self.stop_reason = stop_reason

            def generate_content(self, **kwargs):
                captured.update(kwargs)
                text = json.dumps({"intro": "Merhaba", "recommendations": [{"businessId": 1, "reason": "Yakın"}]})
                return SimpleNamespace(candidates=[SimpleNamespace(finish_reason=self.stop_reason)], text=text)

        def recommender(stop_reason):
            return GeminiRecommender(SimpleNamespace(models=Messages(stop_reason)))

        candidate = {"business": {"id": 1, "name": "A", "categoryName": "Kafe", "description": "", "address": "",
                                  "rating": 4.5, "amenities": ["wifi"]},
                     "distanceKm": 0.3, "matchedAmenities": [], "campaigns": []}
        with patch.dict(os.environ, {"ONERSENE_AI": ""}):
            self.assertEqual(recommender("STOP").choose("kafe", [candidate], True)["intro"], "Merhaba")
            self.assertEqual(captured["model"], os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite")
            self.assertEqual(captured["config"]["response_mime_type"], "application/json")
            self.assertEqual(captured["config"]["response_json_schema"]["type"], "object")
            self.assertIsNone(recommender("refusal").choose("kafe", [candidate], True))


class GoogleClaimTests(unittest.TestCase):
    def test_audience_issuer_and_verified_email_are_required(self):
        good = {"aud": "app", "iss": "https://accounts.google.com", "email_verified": "true",
                "exp": "9999999999", "sub": "1", "email": "A@Example.com", "name": "Ayşe"}
        self.assertEqual(google_auth.check_claims(good, "app"), {"sub": "1", "email": "a@example.com", "name": "Ayşe"})
        for change in ({"aud": "other"}, {"iss": "evil"}, {"email_verified": "false"}, {"exp": "1"}, {"sub": ""}):
            with self.subTest(change=change), self.assertRaises(google_auth.GoogleTokenError):
                google_auth.check_claims({**good, **change}, "app")


if __name__ == "__main__":
    unittest.main()
