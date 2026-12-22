import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import recommend as r


class ChatTests(unittest.TestCase):
    def test_offline_dialogue(self):
        with patch("recommend.catalog.all_businesses", side_effect=AssertionError):
            first = r.recommend("Bugün çok yoruldum")
            self.assertEqual(first["mode"], "chat")
            again = r.recommend("Dersler", history=[{"message":"Bugün çok yoruldum",
                                 "reply":first["intro"], "mode":"chat"}])
            self.assertIn("içini", again["intro"])
            self.assertEqual(again["recommendations"], [])

    def test_back_to_search(self):
        prior = [{"message": "Yoruldum", "mode":"chat", "reply":"Bugün seni en çok ne yordu?"}]
        self.assertEqual(r.recommend("Tamam, bir kafe bulalım", history=prior)["category"]["name"], "Kafe")

    def test_thanks_after_places(self):
        prior = [{"message":"kafe", "categoryId":2}]
        for msg in ("Sağ ol", "Sadece konuşalım", "Merhaba", "Bugün çok yoruldum"):
            self.assertEqual(r.recommend(msg, history=prior)["mode"], "chat")

    @patch.dict("os.environ", {"ONERSENE_AI": ""})
    def test_ai_remembers_reply_and_uses_one_call(self):
        client = Mock()
        response = {"mode":"chat", "reply":"Sınav nasıl geçti?"}
        client.models.generate_content.return_value = SimpleNamespace(
            candidates=[SimpleNamespace(finish_reason="STOP")], text=json.dumps(response))
        prior = [{"message":"Yoruldum", "mode":"chat", "reply":"Ne oldu?"}]
        out = r.recommend("Sınavım vardı", history=prior, gemini=r.GeminiRecommender(client))
        self.assertEqual(out["source"], "ai")
        self.assertEqual(out["intro"], response["reply"])
        self.assertFalse(out["recommendations"])
        client.models.generate_content.assert_called_once()
        sent = json.loads(client.models.generate_content.call_args.kwargs["contents"])
        self.assertEqual(sent["gecmis"][0]["asistan"], "Ne oldu?")

    def test_chat_to_consent(self):
        provider = Mock()
        provider.analyze.return_value = {"mode":"places", "category":"Kafe", "required":["quiet"]}
        provider.choose.return_value = None
        out = r.recommend("Olur", history=[{"message":"Kafa dinlemek istiyorum",
            "reply":"Sessiz bir kafe bulayım mı?", "mode":"chat"}], gemini=provider)
        self.assertTrue(out["recommendations"])
        for rec in out["recommendations"]:
            self.assertIn("quiet", rec["business"]["amenities"])
            self.assertEqual(rec["business"]["categoryName"], "Kafe")
