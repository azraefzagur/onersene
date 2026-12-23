import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock

import recommend as r


class GeminiIntentTests(unittest.TestCase):
    def results(self, message):
        return r.recommend(message)["recommendations"]

    def test_no_false_matches(self):
        for msg in ("Merhaba", "İstanbul’da kafe öner", "pizza istiyorum", "vegan restoran", "nöbetçi eczane"):
            with self.subTest(msg=msg):
                self.assertEqual(self.results(msg), [])

    def test_diet_alternatives(self):
        rows = self.results("Vegan kafe veya restoran")
        self.assertTrue(rows)
        self.assertTrue(all("vegan_options" in row["business"]["amenities"] for row in rows))

    def test_product(self):
        rows = self.results("Latte istiyorum")
        self.assertEqual([b["business"]["id"] for b in rows], [1])

    def test_sorting(self):
        for message, key in [("en yakın kafe", lambda c: c["distanceKm"]),
                             ("en yüksek puanlı kafe", lambda c: -c["business"]["rating"])]:
            values = [key(row) for row in self.results(message)]
            self.assertEqual(len(values), 3)
            self.assertEqual(values, sorted(values))

    def test_negation_and_open(self):
        self.assertEqual(r.detect_budget_override("pahalı olmasın"), "low")
        self.assertFalse(r.wants_open_now("acıktım"))
        self.assertFalse(r.wants_open_now("açık hava"))
        for row in self.results("şu an açık kafe"):
            self.assertIs(row["openStatus"]["isOpen"], True)
        for row in self.results("kafe sessiz olmasın"):
            self.assertNotIn("quiet", row["business"]["amenities"])

    def test_location(self):
        rows = self.results("Kızılay'da kafe")
        self.assertTrue(rows)
        self.assertTrue(all("kizilay" in r.fold(b["business"]["address"]) for b in rows))

    @patch.dict("os.environ", {"ONERSENE_AI": ""})
    def test_two_stages_and_no_padding(self):
        def reply(data):
            return SimpleNamespace(candidates=[SimpleNamespace(finish_reason="STOP")], text=json.dumps(data))
        client = Mock()
        client.models.generate_content.side_effect = [
            reply({"category": "Kafe", "required": ["vegan_options"], "location": "Maltepe"}),
            reply({"intro": "Önerim", "recommendations": []})]
        result = r.recommend("Maltepe'de vegan bir yer öner", gemini=r.GeminiRecommender(client))
        calls = client.models.generate_content.call_args_list
        self.assertEqual(len(calls), 2)
        candidates = json.loads(calls[1].kwargs["contents"])["adaylar"]
        self.assertTrue(candidates)
        for row in candidates:
            self.assertIn("Maltepe", row["adres"])
            self.assertIn(r.catalog.AMENITIES["vegan_options"], row["amenities"])
        self.assertEqual(result["recommendations"], [])

    @patch.dict("os.environ", {"ONERSENE_AI": ""})
    def test_unsaid_model_location_and_amenity_do_not_filter(self):
        # EVREN/DeepSeek read "sessiz" as sea_view and copied the prompt's "Kızılay" example.
        def reply(data):
            return SimpleNamespace(candidates=[SimpleNamespace(finish_reason="STOP")], text=json.dumps(data))
        client = Mock()
        client.models.generate_content.side_effect = [
            reply({"mode": "places", "category": "Kafe", "required": ["sea_view"], "location": "Kızılay"}),
            reply({"intro": "Önerim", "recommendations": []})]
        r.recommend("Laptopla çalışabileceğim sessiz bir kafe", gemini=r.GeminiRecommender(client))
        candidates = json.loads(client.models.generate_content.call_args_list[1].kwargs["contents"])["adaylar"]
        self.assertGreater(len(candidates), 1)
        self.assertTrue(any("Kızılay" not in row["adres"] for row in candidates))
        self.assertTrue(any(r.catalog.AMENITIES["sea_view"] not in row["amenities"] for row in candidates))

    @patch.dict("os.environ", {"ONERSENE_AI": ""})
    def test_failure_and_missing_key(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            self.assertFalse(r.GeminiRecommender().enabled)
        client = Mock()
        client.models.generate_content.side_effect = TimeoutError()
        result = r.recommend("kafe", gemini=r.GeminiRecommender(client))
        self.assertEqual(result["source"], "rules")
        self.assertEqual(client.models.generate_content.call_count, 1)
