"""Tests for AI recommendation conversation history and follow-up questions (#22)."""

import json
import os
from types import SimpleNamespace
from unittest.mock import patch

from recommend import ClaudeRecommender, MAX_HISTORY_TURNS
from test_business_api import BusinessApiCase


class ConversationHistoryTests(BusinessApiCase):
    def ask(self, message, history=None, **location):
        body = {"message": message, **location}
        if history is not None:
            body["history"] = history
        return self.call("POST", "/api/ai/recommend", body, expect=200)[1]

    def to_turn(self, message, result):
        return {
            "message": message,
            "categoryId": result["category"]["id"] if result["category"] else None,
            "amenities": [a["key"] for a in result["detectedAmenities"]],
            "recommendations": [
                {"businessId": r["business"]["id"], "name": r["business"]["name"]}
                for r in result["recommendations"]
            ],
        }

    def test_market_followup_for_campaign_keeps_category(self):
        first = self.ask("Yakında market", latitude=39.925, longitude=32.848)
        self.assertEqual(first["category"]["name"], "Market")

        second = self.ask("kampanyalı olan hangisi?", history=[self.to_turn("Yakında market", first)],
                          latitude=39.925, longitude=32.848)
        self.assertEqual(second["category"]["name"], "Market")
        self.assertTrue(all(r["business"]["categoryName"] == "Market" for r in second["recommendations"]))
        self.assertTrue(second["recommendations"][0]["campaigns"])

    def test_followup_closer_and_category_reset(self):
        first = self.ask("Laptopla çalışabileceğim sessiz bir kafe", latitude=39.9259, longitude=32.8482)
        self.assertEqual(first["category"]["name"], "Kafe")
        history = [self.to_turn("Laptopla çalışabileceğim sessiz bir kafe", first)]

        closer = self.ask("Daha yakın olanı var mı?", history=history, latitude=39.9259, longitude=32.8482)
        self.assertEqual(closer["category"]["name"], "Kafe")
        self.assertTrue(all(r["business"]["categoryName"] == "Kafe" for r in closer["recommendations"]))
        self.assertIn("quiet", {a["key"] for a in closer["detectedAmenities"]})

        # Switching to a new category resets previous category and amenity context.
        switched = self.ask("Yakında eczane var mı?", history=history, latitude=39.9259, longitude=32.8482)
        self.assertEqual(switched["category"]["name"], "Eczane")
        self.assertEqual(switched["detectedAmenities"], [])
        self.assertTrue(all(r["business"]["categoryName"] == "Eczane" for r in switched["recommendations"]))

    def test_oversized_or_malformed_history_does_not_error(self):
        huge_history = [
            {
                "message": "Yakında market " + ("x" * 350),
                "categoryId": 7,
                "amenities": ["card", "invalid_key"],
                "recommendations": [{"businessId": 10, "name": "A" * 120}] * 5,
            }
            for _ in range(25)
        ]
        result = self.ask("kampanyalı olan hangisi?", history=huge_history)
        self.assertEqual(result["category"]["name"], "Market")
        self.assertEqual(len(result["recommendations"]), 3)

        # Non-list or junk entries are ignored gracefully.
        self.assertEqual(self.ask("eczane", history="not-a-list")["category"]["name"], "Eczane")
        self.assertEqual(self.ask("eczane", history=[None, 123, {"message": ""}])["category"]["name"], "Eczane")

    def test_claude_receives_truncated_history(self):
        captured = {}

        class Messages:
            def create(self, **kwargs):
                captured.update(kwargs)
                text = json.dumps({"intro": "Devam edelim", "recommendations": [{"businessId": 1, "reason": "Uygun"}]})
                return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)])

        recommender = ClaudeRecommender(SimpleNamespace(beta=SimpleNamespace(messages=Messages())))
        candidate = {"business": {"id": 1, "name": "A", "categoryName": "Kafe", "description": "", "address": "",
                                  "rating": 4.5, "amenities": ["wifi"]},
                     "distanceKm": 0.3, "matchedAmenities": [], "campaigns": []}
        history = [{"message": f"Soru {i}", "recommendations": [{"businessId": 1, "name": "A"}]} for i in range(3)]
        with patch.dict(os.environ, {"ONERSENE_AI": ""}):
            out = recommender.choose("Daha yakın?", [candidate], True, history=history)
        self.assertEqual(out["intro"], "Devam edelim")
        sent = json.loads(captured["messages"][0]["content"])
        self.assertEqual(len(sent["konusmaGecmisi"]), 3)
        self.assertLessEqual(len(sent["konusmaGecmisi"]), MAX_HISTORY_TURNS)
