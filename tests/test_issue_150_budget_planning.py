import json
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

import onersene_trip
import recommend
import storage


class Issue150BudgetPlanningTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.dict(os.environ, ONERSENE_DB=tmp.name + "/test.db"))
        with storage.connect() as db:
            db.execute("INSERT INTO users VALUES (1,'owner@example.org','x','owner','now')")
            db.execute("INSERT INTO users VALUES (2,'cafe@example.org','x','cafe','now')")
            # Restaurant (id 1000)
            db.execute("""INSERT INTO businesses(owner_id,name,category_id,description,address,phone,
                opening_hours,latitude,longitude,amenities,created_at,status)
                VALUES(1,'Pide Evi',1,'','Kızılay, Ankara','','',39.92,32.85,'[]','now','approved')""")
            # Quiet study cafe (id 1001)
            db.execute("""INSERT INTO businesses(owner_id,name,category_id,description,address,phone,
                opening_hours,latitude,longitude,amenities,created_at,status)
                VALUES(2,'Sakin Kafe',2,'','Kızılay, Ankara','','',39.921,32.851,'["quiet","wifi"]','now','approved')""")
            # Restaurant menu: sold-out cheap item should be excluded
            db.execute("""INSERT INTO menu_items(id,business_id,section,name,description,price,is_available)
                VALUES (1,1000,'Ana Yemekler','Ucuz Biten Çorba','',50,0)""")
            db.execute("""INSERT INTO menu_items(id,business_id,section,name,description,price,is_available)
                VALUES (2,1000,'Ana Yemekler','Izgara Köfte','',200,1)""")
            # Cafe menu: sold-out cheap item should be excluded
            db.execute("""INSERT INTO menu_items(id,business_id,section,name,description,price,is_available)
                VALUES (3,1001,'Kahveler','Biten Espresso','',40,0)""")
            db.execute("""INSERT INTO menu_items(id,business_id,section,name,description,price,is_available)
                VALUES (4,1001,'Kahveler','Filtre Kahve','',150,1)""")
            # Active campaigns: restaurant %20 (200 -> 160, saves 40), cafe fixed 30 TL (150 -> 120, saves 30)
            db.execute("""INSERT INTO campaigns(business_id,title,description,discount_text,starts_on,ends_on,is_active,created_at)
                VALUES(1000,'Öğle İndirimi','','%20','2020-01-01','2099-12-31',1,'now')""")
            db.execute("""INSERT INTO campaigns(business_id,title,description,discount_text,starts_on,ends_on,is_active,created_at)
                VALUES(1001,'Kahve Kuponu','','30 TL','2020-01-01','2099-12-31',1,'now')""")
            # Expired huge campaign (must be ignored)
            db.execute("""INSERT INTO campaigns(business_id,title,description,discount_text,starts_on,ends_on,is_active,created_at)
                VALUES(1001,'Eski Kampanya','','%90','2020-01-01','2020-12-31',1,'now')""")
            # Smaller active cafe campaign (must not stack with 30 TL)
            db.execute("""INSERT INTO campaigns(business_id,title,description,discount_text,starts_on,ends_on,is_active,created_at)
                VALUES(1001,'Mini İndirim','','%10','2020-01-01','2099-12-31',1,'now')""")

    def _run_named_ai(self, question, order, offer=1, focus="order"):
        client = Mock()
        raw = client.models.generate_content.return_value
        raw.candidates = [Mock(finish_reason="STOP")]
        raw.text = json.dumps({"focus": focus, "tone": "butce", "order": order, "offer": offer})
        with patch.dict(os.environ, ONERSENE_AI="on"):
            out = recommend.recommend(question, gemini=recommend.GeminiRecommender(client))
        payload = json.loads(client.models.generate_content.call_args.kwargs["contents"])
        return out, payload

    def test_catalog_ai_percent_discount_and_unavailable_exclusion(self):
        # Sold-out 'Ucuz Biten Çorba' must not be present in menu payload
        out, payload = self._run_named_ai("Pide Evi 170 TL bütçem var ne önerirsin?", [1], offer=1)
        names = [row[2] for row in payload["menu"]]
        self.assertNotIn("Ucuz Biten Çorba", names)
        self.assertEqual(names, ["Izgara Köfte"])  # 200 TL raw, 160 TL after %20 -> unlocked by discount!
        self.assertEqual(out["source"], "catalog_ai")
        self.assertIn("200 TL", out["intro"])
        self.assertIn("40 TL indirim", out["intro"])
        self.assertIn("160 TL", out["intro"])
        self.assertIn("10 TL kalır", out["intro"])
        # Applied campaign must not be repeated in trailing suggestion
        self.assertNotIn("Ayrıca şu kampanyaya bakabilirsin", out["intro"])
        self.assertTrue(out["recommendations"][0]["showOffers"])
        self.assertEqual(
            out["budgetSummary"],
            {
                "originalTL": 200.0,
                "savingsTL": 40.0,
                "finalTL": 160.0,
                "remainingTL": 10.0,
                "campaignTitle": "Öğle İndirimi",
                "discountText": "%20",
            },
        )

    def test_catalog_ai_fixed_discount_picks_best_without_stacking_or_expired(self):
        # On 150 TL Filtre Kahve: 30 TL fixed > 10% (15 TL); expired %90 ignored.
        out, payload = self._run_named_ai("Sakin Kafe 125 TL bütçem var", [1], offer=0)
        names = [row[2] for row in payload["menu"]]
        self.assertNotIn("Biten Espresso", names)
        self.assertEqual(names, ["Filtre Kahve"])
        bs = out["budgetSummary"]
        self.assertEqual(bs["originalTL"], 150.0)
        self.assertEqual(bs["savingsTL"], 30.0)
        self.assertEqual(bs["finalTL"], 120.0)
        self.assertEqual(bs["remainingTL"], 5.0)
        self.assertEqual(bs["campaignTitle"], "Kahve Kuponu")

    def test_trip_planner_applies_discounts_and_skips_unavailable(self):
        # Total raw: 200 + 150 = 350 TL; discounts: 40 TL + 30 TL = 70 TL; final: 280 TL.
        # Budget 300 TL would fail without discounts, succeeds with discounts!
        ai = Mock()
        ai._json.return_value = {"no": 0, "reply": "Önce Pide Evi ardından Sakin Kafe iyi gider."}
        result = onersene_trip.respond(
            "300 TL bütçeyle akşam yemeği ve sonra ders çalışmalık kafe öner",
            [],
            39.92,
            32.85,
            ai,
            {},
        )
        self.assertIsNotNone(result)
        trip = result["trip"]
        self.assertEqual(trip["originalCost"], 35000)
        self.assertEqual(trip["savings"], 7000)
        self.assertEqual(trip["cost"], 28000)
        self.assertEqual(trip["remaining"], 2000)
        self.assertEqual(len(trip["appliedCampaigns"]), 2)
        products = [item["product"] for item in trip["items"]]
        self.assertEqual(products, ["Izgara Köfte", "Filtre Kahve"])
        self.assertEqual(trip["items"][0]["savings"], 4000)
        self.assertEqual(trip["items"][0]["discountedTotal"], 16000)
        self.assertEqual(trip["items"][1]["savings"], 3000)
        self.assertEqual(trip["items"][1]["discountedTotal"], 12000)


if __name__ == "__main__":
    unittest.main()
