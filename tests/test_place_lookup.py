import os
import tempfile
import unittest
from unittest.mock import Mock, patch
import catalog
import recommend
import storage


class PlaceLookup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.dict(os.environ, ONERSENE_DB=tmp.name + "/test.db"))
        with storage.connect() as db:
            db.execute("INSERT INTO users VALUES (1,'test@example.org','x','demo','now')")
            db.execute("""INSERT INTO businesses(owner_id,name,category_id,description,address,phone,
                opening_hours,latitude,longitude,amenities,created_at,status)
                VALUES(1,'Azra',2,'','Emek, Ankara','','',39,32,'[]','now','approved')""")
            db.execute("INSERT INTO menu_items(id,business_id,section,name,description,price) VALUES (1,1000,'Kahveler','Latte','',155)")
            db.execute("""INSERT INTO campaigns(business_id,title,description,discount_text,starts_on,created_at)
                VALUES(1000,'Ders molası','','1+1','2020-01-01','now')""")

    def test_details(self):
        ai = Mock()
        for query in ("azra restoranın konumu ve menüsü nedir kampanyası var mı",
                      "azra kafe nerde", "Azra’nın menüsü", "AZRA nerede?"):
            result = recommend.recommend(query, gemini=ai)
            self.assertIn("Emek, Ankara", result["intro"])
            self.assertEqual(len(result["recommendations"]), 1)
            rec = result["recommendations"][0]
            self.assertEqual(rec["menu"][0]["price"], 155)
            self.assertEqual(rec["campaigns"][0]["title"], "Ders molası")
            self.assertEqual(rec["business"]["id"], 1000)
        ai.analyze.assert_not_called()

    def test_unavailable(self):
        with storage.connect() as db:
            db.execute("UPDATE businesses SET status='draft'")
        for q in ("azra kafe nerde", "azra restoranın konumu ve menüsü nedir kampanyası var mı"):
            out = recommend.recommend(q)
            self.assertIn("bulamadım", out["intro"])
            self.assertFalse(out["recommendations"])

    def test_followup(self):
        prev = [{"message":"Azra nerede?", "recommendations":[{"businessId":1000,"name":"Azra"}]}]
        result = recommend.recommend("Peki kampanyası var mı?", history=prev)
        self.assertTrue(result["recommendations"][0]["showOffers"])
        self.assertEqual(result["recommendations"][0]["business"]["name"], "Azra")

    def run_plan(self, question, order, history=None, **changes):
        import json
        client = Mock()
        answer = dict(focus="order", tone="birlikte", order=order, offer=1)
        answer.update(changes)
        raw = client.models.generate_content.return_value
        raw.candidates = [Mock(finish_reason="STOP")]
        raw.text = json.dumps(answer)
        with patch.dict(os.environ, ONERSENE_AI="on"):
            out = recommend.recommend(question, gemini=recommend.GeminiRecommender(client), history=history)
        payload = json.loads(client.models.generate_content.call_args.kwargs["contents"])
        self.assertEqual(payload["place"], "Azra")
        return out, payload

    def test_two_people(self):
        out,payload = self.run_plan("Azra'ya sevgilimle gideceğim, 500 TL bütçemiz var. Ne önerirsin?", [1,1])
        self.assertEqual(out["source"], "catalog_ai")
        for word in ("310 TL","190 TL","2 × Latte","Ders molası"):
            self.assertIn(word, out["intro"])
        self.assertEqual(payload["menu"][0][2], "Latte")

    def test_reject_bad_choices(self):
        for ids in ([1,1], [999], [-1], [True], []):
            out,_ = self.run_plan("Azra 200 TL bütçem var", ids)
            self.assertEqual(out["source"], "catalog")

    def test_follow_budget(self):
        prev = [{"message":"Azra'ya iki kişi gideceğiz, kişi başı 200 TL", "namedPlace":True,
                 "recommendations":[{"businessId":1000,"name":"Azra"}]}]
        out,data = self.run_plan("Peki tatlı yerine ne önerirsin?", [1,1], prev)
        self.assertEqual(data["limitTL"], "400")
        self.assertIn("90 TL",out["intro"])
        out,data = self.run_plan("Peki 150 TL altında?", [], prev, focus="missing", offer=0)
        self.assertFalse(out["recommendations"][0]["menu"])

    def test_failure(self):
        client = Mock()
        client.models.generate_content.side_effect = TimeoutError()
        result = recommend.recommend("Azra menü",gemini=recommend.GeminiRecommender(client))
        self.assertEqual(result["source"],"catalog")
        self.assertEqual(result["recommendations"][0]["menu"][0]["name"],"Latte")

    def test_price(self):
        out, data = self.run_plan("Azra Latte ne kadar?", [1], focus="menu", offer=0)
        self.assertIn("Latte 155 TL", out["intro"])
        from catalog_ai import limit_for
        self.assertEqual(limit_for(["1.000 TL bütçem var"], recommend.fold), 1000)
