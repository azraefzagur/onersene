"""Tests for applying user profile preferences to AI recommendations (#43)."""

import json
import os
from types import SimpleNamespace
from unittest.mock import patch

import catalog
import recommend
from test_business_api import BusinessApiCase


class PreferencesRecommendationTests(BusinessApiCase):
    def test_low_budget_quiet_preferences_rank_matching_cafe_higher(self):
        # Create two cafes at the exact same coordinates:
        # Cafe A: expensive & lively (no quiet), Cafe B: affordable & quiet.
        owner_a = self.register("luks_kafe@example.com", role="business")
        owner_b = self.register("sakin_kafe@example.com", role="business")
        cafe_a = self.create_business(
            owner_a, name="Lüks Lounge Kafe", categoryId=2,
            latitude=39.9200, longitude=32.8400, amenities=["wifi", "card"],
        )
        self.call("POST", "/api/my/menu", {"section": "Kahve", "name": "Özel Kahve", "price": 420},
                  client=owner_a, expect=201)

        cafe_b = self.create_business(
            owner_b, name="Sakin Köşe Kafe", categoryId=2,
            latitude=39.9200, longitude=32.8400, amenities=["wifi", "quiet", "card"],
        )
        self.call("POST", "/api/my/menu", {"section": "Kahve", "name": "Filtre Kahve", "price": 90},
                  client=owner_b, expect=201)

        # Guest (no preferences): tie broken by business ID (cafe_a < cafe_b).
        guest_res = self.call("POST", "/api/ai/recommend",
                              {"message": "kafe", "latitude": 39.9200, "longitude": 32.8400}, expect=200)[1]
        guest_ids = [r["business"]["id"] for r in guest_res["recommendations"]]
        self.assertLess(guest_ids.index(cafe_a["id"]), guest_ids.index(cafe_b["id"]))

        # Logged-in user with budget=low, ambience=quiet: cafe_b jumps ahead of cafe_a!
        user = self.register("tercihli@example.com")
        self.call("PUT", "/api/me/preferences", {"budget": "low", "ambience": "quiet", "diet": []},
                  client=user, expect=200)
        pref_res = self.call("POST", "/api/ai/recommend",
                             {"message": "kafe", "latitude": 39.9200, "longitude": 32.8400},
                             client=user, expect=200)[1]
        pref_ids = [r["business"]["id"] for r in pref_res["recommendations"]]
        self.assertEqual(pref_ids[0], cafe_b["id"])
        self.assertIn("tercihine uygun", pref_res["recommendations"][0]["reason"])

    def test_explicit_message_overrides_profile_budget_preference(self):
        owner_low = self.register("ekonomik@example.com", role="business")
        owner_high = self.register("luks_rest@example.com", role="business")
        cheap = self.create_business(
            owner_low, name="Ekonomik Lokanta", categoryId=1,
            latitude=39.8500, longitude=32.7500, amenities=["card"],
        )
        self.call("POST", "/api/my/menu", {"section": "Ana", "name": "Çorba", "price": 80},
                  client=owner_low, expect=201)

        luxury = self.create_business(
            owner_high, name="Boğaz Fine Restoran", categoryId=1,
            latitude=39.8500, longitude=32.7500, amenities=["card"],
        )
        self.call("POST", "/api/my/menu", {"section": "Ana", "name": "Steak", "price": 650},
                  client=owner_high, expect=201)

        user = self.register("low_budget@example.com")
        self.call("PUT", "/api/me/preferences", {"budget": "low"}, client=user, expect=200)
        res = self.call("POST", "/api/ai/recommend",
                        {"message": "lüks bir restoran", "latitude": 39.8500, "longitude": 32.7500},
                        client=user, expect=200)[1]
        ids = [r["business"]["id"] for r in res["recommendations"]]
        self.assertEqual(ids[0], luxury["id"])
        self.assertLess(ids.index(luxury["id"]), ids.index(cheap["id"]))

    def test_business_without_menu_remains_neutral_for_budget(self):
        biz_no_menu = {
            "id": 9001, "name": "Menüsüz Kafe", "categoryId": 2, "categoryName": "Kafe",
            "latitude": 39.924, "longitude": 32.8458, "address": "Ankara",
            "rating": 4.5, "description": "", "amenities": ["card"],
        }
        base = recommend.rank([biz_no_menu], {}, recommend.ANKARA_CENTER, [], False)[0]["score"]
        with_low = recommend.rank(
            [biz_no_menu], {}, recommend.ANKARA_CENTER, [], False,
            preferences={"budget": "low", "ambience": "any", "diet": []},
            price_levels={},
        )[0]["score"]
        with_high = recommend.rank(
            [biz_no_menu], {}, recommend.ANKARA_CENTER, [], False,
            preferences={"budget": "high", "ambience": "any", "diet": []},
            price_levels={},
        )[0]["score"]
        self.assertEqual(base, with_low)
        self.assertEqual(base, with_high)
        self.assertEqual(catalog.price_level_from_prices([80, 120]), "low")
        self.assertEqual(catalog.price_level_from_prices([200, 260]), "mid")
        self.assertEqual(catalog.price_level_from_prices([400, 500]), "high")
        self.assertIsNone(catalog.price_level_from_prices([]))

    def test_diet_preference_boosts_food_businesses_and_claude_prompt_includes_preferences(self):
        owner_plain = self.register("plain_rest@example.com", role="business")
        owner_vegan = self.register("vegan_rest@example.com", role="business")
        plain = self.create_business(
            owner_plain, name="Standart Restoran", categoryId=1,
            latitude=39.922, longitude=32.842, amenities=["card"],
        )
        vegan = self.create_business(
            owner_vegan, name="Yeşil Restoran", categoryId=1,
            latitude=39.922, longitude=32.842, amenities=["card", "vegan_options"],
        )

        user = self.register("vegan@example.com")
        self.call("PUT", "/api/me/preferences", {"diet": ["vegan"]}, client=user, expect=200)
        res = self.call("POST", "/api/ai/recommend",
                        {"message": "restoran", "latitude": 39.922, "longitude": 32.842},
                        client=user, expect=200)[1]
        ids = [r["business"]["id"] for r in res["recommendations"]]
        self.assertEqual(ids[0], vegan["id"])
        self.assertIn("vegan seçenek tercihine uygun", res["recommendations"][0]["reason"].lower())
        self.assertNotEqual(ids[0], plain["id"])

        # Verify Claude system prompt includes preferences line.
        captured = {}

        class Messages:
            def create(self, **kwargs):
                captured.update(kwargs)
                text = json.dumps({"intro": "Merhaba", "recommendations": [{"businessId": 1, "reason": "Uygun"}]})
                return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)])

        recommender = recommend.ClaudeRecommender(SimpleNamespace(beta=SimpleNamespace(messages=Messages())))
        candidate = {"business": {"id": 1, "name": "A", "categoryName": "Kafe", "description": "", "address": "",
                                  "rating": 4.5, "amenities": ["quiet", "vegan_options"]},
                     "distanceKm": 0.2, "matchedAmenities": [], "campaigns": []}
        with patch.dict(os.environ, {"ONERSENE_AI": ""}):
            recommender.choose("kafe", [candidate], True,
                               preferences={"budget": "low", "ambience": "quiet", "diet": ["vegan"]})
        self.assertIn("Kullanıcı tercihleri: bütçe düşük, sessiz ortam, vegan.", captured["system"])
