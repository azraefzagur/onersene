import unittest
from unittest.mock import Mock
import recommend as r


class FirstPickTests(unittest.TestCase):
    def test_quiet_results_in_star_order(self):
        out = r.recommend("Sessiz bir kafe")
        self.assertEqual([row["business"]["id"] for row in out["recommendations"]], [1, 4])
        self.assertIn("Mavi Kafe", out["intro"])
        self.assertIn("4,8", out["intro"])

    def test_match_before_stars(self):
        rows = r.recommend("WiFi ve açık alanı olan kafe")["recommendations"]
        self.assertEqual(rows[0]["business"]["id"], 20)
        self.assertEqual(len(rows[0]["matchedAmenities"]), 2)

    def test_model_cannot_reverse_order_or_intro(self):
        model = Mock()
        model.analyze.return_value = {"mode":"places"}
        model.choose.return_value = {"intro":"Önce Köşe Kitap Kafe",
            "recommendations":[{"businessId":4,"reason":"Sessiz."},{"businessId":1,"reason":"Sakin."}]}
        out = r.recommend("Sessiz kafe", gemini=model)
        self.assertEqual(out["recommendations"][0]["business"]["id"], 1)
        self.assertIn("Mavi Kafe", out["intro"])

    def test_alternatives(self):
        first = r.recommend("kafe")
        ids = [b["business"]["id"] for b in first["recommendations"]]
        history = [{"message":"kafe","categoryId":2,"recommendations":[{"businessId":k,"name":"Kafe"} for k in ids]}]
        next_rows = r.recommend("Başka seçenekler?", history=history)["recommendations"]
        self.assertTrue(next_rows)
        self.assertFalse(set(ids).intersection(b["business"]["id"] for b in next_rows))
