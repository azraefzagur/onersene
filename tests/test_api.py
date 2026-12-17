import json
import shutil
import tempfile
import threading
import unittest
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen

from backend import auth
from server import App, Server


class FakeClaude:
    """Stands in for ClaudeRecommender so tests never call the network."""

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
        raise auth.GoogleTokenError("Google oturumu doğrulanamadı")
    return tokens[credential]


class ApiTestCase(unittest.TestCase):
    claude_answer = None

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.claude = FakeClaude(self.claude_answer)
        self.app = App(Path(self.tmp) / "test.db", google_client_id="test-client", google_verifier=fake_google, claude=self.claude)
        self.server = Server(("127.0.0.1", 0), self.app)
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def client(self):
        return build_opener(HTTPCookieProcessor(CookieJar()))

    def call(self, method, path, body=None, client=None, content_type="application/json", expect=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = Request(self.base + path, data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", content_type)
        opener = client or build_opener()
        try:
            with opener.open(request) as response:
                status, payload = response.status, json.load(response)
        except HTTPError as error:
            status, payload = error.code, json.load(error)
            error.close()
        if expect is not None:
            self.assertEqual(status, expect, payload)
        return status, payload

    def get_json(self, path, client=None):
        return self.call("GET", path, client=client, expect=200)[1]

    def register(self, email, role="user", name="Test"):
        client = self.client()
        self.call("POST", "/api/auth/register", {"email": email, "password": "gizli-sifre", "name": name, "role": role},
                  client=client, expect=201)
        return client

    def create_business(self, client, **overrides):
        body = {"name": "Yeni Market", "categoryId": 7, "address": "Beşiktaş, İstanbul",
                "latitude": 41.0430, "longitude": 29.0050, "amenities": ["parking", "card"],
                "description": "Taze ürünler", "openingHours": "08.00–22.00"}
        body.update(overrides)
        return self.call("POST", "/api/my/business", body, client=client, expect=201)[1]["business"]


class DiscoveryTests(ApiTestCase):
    def test_category_and_text_filters_combine_and_clear(self):
        all_businesses = self.get_json("/api/businesses")
        self.assertEqual([item["id"] for item in all_businesses], list(range(1, 14)))
        for category in self.get_json("/api/categories"):
            self.assertTrue(self.get_json(f"/api/businesses?categoryId={category['id']}"))
        self.assertEqual([item["id"] for item in self.get_json("/api/businesses?categoryId=2&q=sahil")], [5])
        self.assertEqual(self.get_json("/api/businesses?categoryId=1&q=kafe"), [])
        self.assertEqual([item["id"] for item in self.get_json("/api/businesses?q=besiktas")], [1, 6, 11])

    def test_search_returns_filtered_items_and_total(self):
        result = self.get_json("/api/businesses/search?q=market&page=1&pageSize=12")
        self.assertEqual(result["total"], 3)
        self.assertEqual([item["id"] for item in result["items"]], [3, 9, 10])
        page_two = self.get_json("/api/businesses/search?q=market&page=2&pageSize=2")
        self.assertEqual([item["id"] for item in page_two["items"]], [10])

    def test_business_detail_includes_campaigns_menu_and_amenities(self):
        business = self.get_json("/api/businesses/1")
        self.assertEqual(business["name"], "Mavi Kafe")
        self.assertEqual(len(business["campaigns"]), 1)
        self.assertTrue(business["menu"])
        self.assertIn("Wi-Fi", business["amenityLabels"])
        self.call("GET", "/api/businesses/999", expect=404)

    def test_campaign_map_filter(self):
        ids = [b["id"] for b in self.get_json("/api/businesses?withCampaign=1")]
        self.assertEqual(ids, [1, 4, 7, 10])
        campaigns = self.get_json("/api/campaigns")
        self.assertEqual({c["business"]["id"] for c in campaigns}, {1, 4, 7, 10})


class AccountTests(ApiTestCase):
    def test_register_login_me_logout(self):
        client = self.register("kisi@example.com")
        me = self.get_json("/api/auth/me", client)["user"]
        self.assertEqual((me["email"], me["role"]), ("kisi@example.com", "user"))
        self.call("POST", "/api/auth/logout", {}, client=client, expect=200)
        self.call("GET", "/api/auth/me", client=client, expect=401)

        other = self.client()
        self.call("POST", "/api/auth/login", {"email": "kisi@example.com", "password": "yanlis-sifre"}, client=other, expect=401)
        self.call("POST", "/api/auth/login", {"email": "KISI@example.com", "password": "gizli-sifre"}, client=other, expect=200)
        self.assertEqual(self.get_json("/api/auth/me", other)["user"]["email"], "kisi@example.com")

    def test_register_validation(self):
        self.call("POST", "/api/auth/register", {"email": "gecersiz", "password": "gizli-sifre", "name": "A"}, expect=400)
        self.call("POST", "/api/auth/register", {"email": "a@example.com", "password": "kisa", "name": "A"}, expect=400)
        self.call("POST", "/api/auth/register", {"email": "a@example.com", "password": "gizli-sifre", "name": "A", "role": "admin"}, expect=400)
        self.register("a@example.com")
        self.call("POST", "/api/auth/register", {"email": "A@example.com", "password": "gizli-sifre", "name": "A"}, expect=409)

    def test_google_sign_in_creates_then_reuses_account(self):
        client = self.client()
        status, payload = self.call("POST", "/api/auth/google", {"credential": "google-owner", "role": "business"}, client=client)
        self.assertEqual(status, 201)
        self.assertEqual(payload["user"]["role"], "business")
        self.assertTrue(payload["user"]["hasGoogle"])
        status, payload = self.call("POST", "/api/auth/google", {"credential": "google-owner", "role": "user"}, client=self.client())
        self.assertEqual(status, 200)
        self.assertEqual(payload["user"]["role"], "business", "existing account keeps its role")
        self.call("POST", "/api/auth/google", {"credential": "sahte"}, expect=401)

    def test_google_links_existing_email_account(self):
        self.register("ayse@example.com")
        _, payload = self.call("POST", "/api/auth/google", {"credential": "google-ayse"}, expect=200)
        self.assertTrue(payload["user"]["hasPassword"])
        self.assertTrue(payload["user"]["hasGoogle"])

    def test_change_password(self):
        client = self.register("p@example.com")
        self.call("PUT", "/api/auth/password", {"currentPassword": "yanlis", "newPassword": "yeni-sifre-1"}, client=client, expect=400)
        self.call("PUT", "/api/auth/password", {"currentPassword": "gizli-sifre", "newPassword": "yeni-sifre-1"}, client=client, expect=200)
        self.call("POST", "/api/auth/login", {"email": "p@example.com", "password": "yeni-sifre-1"}, expect=200)

    def test_writes_require_json_and_same_origin(self):
        self.call("POST", "/api/auth/login", {"email": "x"}, content_type="application/x-www-form-urlencoded", expect=415)
        request = Request(self.base + "/api/auth/login", data=b"{}", method="POST",
                          headers={"Content-Type": "application/json", "Origin": "https://evil.example"})
        with self.assertRaises(HTTPError) as error:
            urlopen(request)
        self.assertEqual(error.exception.code, 403)
        error.exception.close()


class BusinessOwnerFlowTests(ApiTestCase):
    def test_full_owner_flow_is_visible_to_visitors(self):
        owner = self.register("sahip@example.com", role="business")
        self.assertIsNone(self.get_json("/api/my/business", owner)["business"])
        self.call("GET", "/api/my/campaigns", client=owner, expect=404)

        business = self.create_business(owner)
        self.assertEqual(self.get_json("/api/auth/me", owner)["user"]["businessId"], business["id"])
        self.call("POST", "/api/my/business", {"name": "İkinci", "categoryId": 7, "address": "x", "latitude": 41, "longitude": 29},
                  client=owner, expect=409)

        _, campaign = self.call("POST", "/api/my/campaigns", {"title": "Açılışa özel %15", "discountText": "%15",
                                                               "description": "İlk hafta tüm ürünlerde"}, client=owner, expect=201)
        self.call("POST", "/api/my/menu", {"section": "Fırın", "name": "Ekşi mayalı ekmek", "price": 85}, client=owner, expect=201)

        # Visitors see the new business on the map list, its campaign and its menu.
        visible = self.get_json("/api/businesses?withCampaign=1")
        self.assertIn(business["id"], [b["id"] for b in visible])
        self.assertIn(business["id"], [b["id"] for b in self.get_json("/api/businesses?q=yeni%20market")])
        detail = self.get_json(f"/api/businesses/{business['id']}")
        self.assertEqual([c["title"] for c in detail["campaigns"]], ["Açılışa özel %15"])
        self.assertEqual([m["name"] for m in detail["menu"]], ["Ekşi mayalı ekmek"])
        self.assertIn("Açılışa özel %15", [c["title"] for c in self.get_json("/api/campaigns")])

        # Edit and deactivate the campaign; it disappears for visitors.
        self.call("PUT", f"/api/my/campaigns/{campaign['id']}", {"title": "Açılışa özel %20", "isActive": False}, client=owner, expect=200)
        self.assertEqual(self.get_json(f"/api/businesses/{business['id']}")["campaigns"], [])

        # Update business info.
        _, updated = self.call("PUT", "/api/my/business", {**business, "categoryId": 7, "name": "Yeni Market Plus",
                                                            "amenities": ["parking", "open_24h"]}, client=owner, expect=200)
        self.assertEqual(updated["business"]["name"], "Yeni Market Plus")
        self.assertEqual(updated["business"]["amenities"], ["parking", "open_24h"])

    def test_dashboard_counts_visitor_views_and_recommendations(self):
        owner = self.register("ozet@example.com", role="business")
        self.assertIsNone(self.get_json("/api/my/dashboard", owner)["business"])
        business = self.create_business(owner, latitude=41.0351, longitude=28.9921)
        self.get_json(f"/api/businesses/{business['id']}", owner)  # owner's own view is not counted
        self.get_json(f"/api/businesses/{business['id']}")
        self.get_json(f"/api/businesses/{business['id']}")
        self.call("POST", "/api/ai/recommend", {"message": "market", "latitude": 41.035, "longitude": 28.992}, expect=200)
        data = self.get_json("/api/my/dashboard", owner)
        self.assertEqual(data["views"]["last7"], 2)
        self.assertEqual(data["views"]["daily"][-1]["count"], 2)
        self.assertEqual(len(data["views"]["daily"]), 7)
        self.assertEqual(data["recommended"]["last7"], 1)
        done = {item["key"]: item["done"] for item in data["checklist"]}
        self.assertTrue(done["description"])
        self.assertFalse(done["phone"])
        self.assertFalse(done["campaign"])
        self.call("POST", "/api/my/campaigns", {"title": "Hafta sonu", "endsOn": "2099-01-01"}, client=owner, expect=201)
        data = self.get_json("/api/my/dashboard", owner)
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
        self.assertEqual(self.get_json("/api/my/campaigns", first)[0]["title"], "Bizim kampanya")
        self.call("DELETE", f"/api/my/menu/{item['id']}", client=first, expect=200)

    def test_visitors_and_regular_users_cannot_manage(self):
        self.call("GET", "/api/my/business", expect=401)
        self.call("POST", "/api/my/campaigns", {"title": "x"}, expect=401)
        user = self.register("normal@example.com")
        self.call("POST", "/api/my/business", {"name": "x"}, client=user, expect=403)
        self.call("GET", "/api/my/menu", client=user, expect=403)

    def test_invalid_business_campaign_and_menu_data(self):
        owner = self.register("veri@example.com", role="business")
        base = {"name": "X", "categoryId": 7, "address": "Adres", "latitude": 41, "longitude": 29}
        for override, field in [({"categoryId": 999}, "categoryId"), ({"latitude": 200}, "latitude"),
                                ({"name": ""}, "name"), ({"amenities": ["havuz"]}, "amenities"),
                                ({"longitude": "abc"}, "longitude")]:
            _, payload = self.call("POST", "/api/my/business", {**base, **override}, client=owner, expect=400)
            self.assertEqual(payload["field"], field)
        self.create_business(owner)
        _, payload = self.call("POST", "/api/my/campaigns", {"title": "T", "startsOn": "2026-05-10", "endsOn": "2026-05-01"},
                               client=owner, expect=400)
        self.assertEqual(payload["field"], "endsOn")
        self.call("POST", "/api/my/campaigns", {"title": "T", "startsOn": "10.05.2026"}, client=owner, expect=400)
        self.call("POST", "/api/my/menu", {"section": "A", "name": "B", "price": -5}, client=owner, expect=400)
        self.call("POST", "/api/my/menu", {"section": "A", "name": "B"}, client=owner, expect=400)


class RecommendationRuleTests(ApiTestCase):
    def recommend(self, message, **location):
        return self.call("POST", "/api/ai/recommend", {"message": message, **location}, expect=200)[1]

    def test_market_question_returns_three_markets(self):
        result = self.recommend("Yakında bir market var mı?", latitude=41.035, longitude=28.992)
        self.assertEqual(result["source"], "rules")
        self.assertEqual(result["category"]["name"], "Market")
        self.assertEqual(len(result["recommendations"]), 3)
        self.assertTrue(all(r["business"]["categoryName"] == "Market" for r in result["recommendations"]))
        # Kıyı Market is closest and has a campaign.
        self.assertEqual(result["recommendations"][0]["business"]["id"], 10)
        self.assertTrue(result["recommendations"][0]["campaigns"])

    def test_cafe_question_uses_physical_conditions(self):
        result = self.recommend("Laptopla çalışabileceğim sessiz bir kafe", latitude=41.04, longitude=29.0)
        self.assertEqual(result["category"]["name"], "Kafe")
        self.assertEqual({a["key"] for a in result["detectedAmenities"]}, {"outlets", "quiet"})
        self.assertTrue(all(r["business"]["categoryName"] == "Kafe" for r in result["recommendations"]))
        self.assertIn(result["recommendations"][0]["business"]["id"], (1, 4))
        self.assertIn("Sessiz ortam", result["recommendations"][0]["matchedAmenities"])

    def test_new_business_campaign_is_recommended(self):
        owner = self.register("yeni@example.com", role="business")
        business = self.create_business(owner, latitude=41.0351, longitude=28.9921)
        self.call("POST", "/api/my/campaigns", {"title": "Bugüne özel"}, client=owner, expect=201)
        result = self.recommend("market", latitude=41.035, longitude=28.992)
        self.assertEqual(result["recommendations"][0]["business"]["id"], business["id"])

    def test_without_location_uses_city_center_and_validates_input(self):
        result = self.recommend("eczane")
        self.assertFalse(result["locationUsed"])
        self.assertEqual(len(result["recommendations"]), 3)
        self.call("POST", "/api/ai/recommend", {"message": ""}, expect=400)
        self.call("POST", "/api/ai/recommend", {"message": "x" * 501}, expect=400)

    def test_rate_limit(self):
        self.app.ai_limiter.limit = 2
        self.recommend("kafe")
        self.recommend("kafe")
        self.call("POST", "/api/ai/recommend", {"message": "kafe"}, expect=429)


class RecommendationClaudeTests(ApiTestCase):
    @staticmethod
    def claude_answer(candidates):
        ids = [c["business"]["id"] for c in candidates]
        return {"intro": "İşte önerilerim.",
                "recommendations": [{"businessId": 999, "reason": "uydurma"},
                                    {"businessId": ids[-1], "reason": "Sonuncuyu seçtim."},
                                    {"businessId": ids[-1], "reason": "Tekrar"}]}

    def test_claude_choice_is_kept_and_invalid_ids_are_dropped(self):
        result = self.call("POST", "/api/ai/recommend", {"message": "market lazım"}, expect=200)[1]
        self.assertEqual(result["source"], "ai")
        self.assertEqual(result["intro"], "İşte önerilerim.")
        ids = [r["business"]["id"] for r in result["recommendations"]]
        self.assertEqual(len(ids), 3)
        self.assertEqual(len(set(ids)), 3)
        self.assertNotIn(999, ids)
        self.assertEqual(result["recommendations"][0]["reason"], "Sonuncuyu seçtim.")
        self.assertTrue(all(r["business"]["categoryName"] == "Market" for r in result["recommendations"]))
        self.assertEqual(self.claude.calls[0]["ids"], [10, 9, 3])


class ClaudeRecommenderTests(unittest.TestCase):
    def test_parses_structured_output_and_handles_refusal(self):
        from types import SimpleNamespace
        from backend.recommend import ClaudeRecommender

        captured = {}

        class Messages:
            def __init__(self, stop_reason):
                self.stop_reason = stop_reason

            def create(self, **kwargs):
                captured.update(kwargs)
                text = json.dumps({"intro": "Merhaba", "recommendations": [{"businessId": 1, "reason": "Yakın"}]})
                return SimpleNamespace(stop_reason=self.stop_reason, content=[SimpleNamespace(type="text", text=text)])

        def recommender(stop_reason):
            client = SimpleNamespace(beta=SimpleNamespace(messages=Messages(stop_reason)))
            return ClaudeRecommender(client)

        candidate = {"business": {"id": 1, "name": "A", "categoryName": "Kafe", "description": "", "address": "",
                                  "rating": 4.5, "amenities": ["wifi"]},
                     "distanceKm": 0.3, "matchedAmenities": [], "campaigns": []}
        self.assertEqual(recommender("end_turn").choose("kafe", [candidate], True)["intro"], "Merhaba")
        self.assertEqual(captured["model"], "claude-opus-5-5")
        self.assertEqual(captured["output_config"]["format"]["type"], "json_schema")
        self.assertIsNone(recommender("refusal").choose("kafe", [candidate], True))


if __name__ == "__main__":
    unittest.main()
