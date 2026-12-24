from datetime import date, datetime, timezone
from decimal import Decimal
import unittest

import budget_discounts as bd


class BudgetDiscountsTests(unittest.TestCase):
    def test_parse_percentage_variants(self):
        self.assertEqual(
            bd.parse_discount("%20"),
            {"type": "percent", "value": Decimal("20"), "label": "%20"},
        )
        self.assertEqual(
            bd.parse_discount("15% indirim"),
            {"type": "percent", "value": Decimal("15"), "label": "%15"},
        )
        self.assertEqual(
            bd.parse_discount("%12,5 indirim"),
            {"type": "percent", "value": Decimal("12.5"), "label": "%12,5"},
        )

    def test_parse_fixed_tl_variants(self):
        self.assertEqual(
            bd.parse_discount("50 TL indirim"),
            {"type": "fixed", "value": Decimal("50"), "label": "50 TL"},
        )
        self.assertEqual(
            bd.parse_discount("₺75,50"),
            {"type": "fixed", "value": Decimal("75.50"), "label": "75,5 TL"},
        )
        self.assertEqual(
            bd.parse_discount("1.000 TL indirim"),
            {"type": "fixed", "value": Decimal("1000"), "label": "1000 TL"},
        )
        self.assertEqual(
            bd.parse_discount("200 TL üzeri 40 TL indirim"),
            {"type": "fixed", "value": Decimal("40"), "label": "40 TL"},
        )

    def test_parse_title_fallback(self):
        self.assertEqual(
            bd.parse_discount("", "Öğle menüsünde %25 indirim"),
            {"type": "percent", "value": Decimal("25"), "label": "%25"},
        )

    def test_parse_rejects_non_monetary_and_invalid(self):
        for text in ("1+1", "2 al 1 öde", "Ücretsiz", "", None, "%0", "%150", "0 TL", "-20 TL", "-%20"):
            self.assertIsNone(bd.parse_discount(text), msg=f"expected None for {text!r}")

    def test_istanbul_today(self):
        # 2026-12-24 22:30 UTC is 2026-12-25 01:30 in Europe/Istanbul (UTC+3)
        dt = datetime(2026, 12, 24, 22, 30, tzinfo=timezone.utc)
        self.assertEqual(bd.istanbul_today(dt), date(2026, 12, 25))

    def test_eligibility_filters_invalid_offers(self):
        day = date(2026, 6, 15)
        valid = {"id": 1, "title": "Kahve", "discountText": "%20", "isActive": True, "startsOn": "2026-06-01", "endsOn": "2026-06-30"}
        inactive = {**valid, "id": 2, "isActive": False}
        sold_out = {**valid, "id": 3, "soldOut": True}
        removed = {**valid, "id": 4, "removedAt": "2026-06-10T10:00:00Z"}
        future = {**valid, "id": 5, "startsOn": "2026-07-01"}
        expired = {**valid, "id": 6, "endsOn": "2026-06-14"}
        non_monetary = {**valid, "id": 7, "discountText": "1+1"}
        bad_date = {**valid, "id": 8, "endsOn": "not-a-date"}

        self.assertTrue(bd.is_campaign_eligible(valid, today=day))
        for bad in (inactive, sold_out, removed, future, expired, non_monetary, bad_date):
            self.assertFalse(bd.is_campaign_eligible(bad, today=day), msg=f"expected ineligible for id={bad['id']}")

        eligible = bd.eligible_campaigns([valid, inactive, expired, non_monetary], today=day)
        self.assertEqual([c["id"] for c, _ in eligible], [1])

    def test_calculate_savings_clamping_and_rounding(self):
        pct = {"type": "percent", "value": Decimal("15"), "label": "%15"}
        self.assertEqual(bd.calculate_savings(Decimal("199.99"), pct), Decimal("30.00"))
        fixed = {"type": "fixed", "value": Decimal("500"), "label": "500 TL"}
        self.assertEqual(bd.calculate_savings(Decimal("120"), fixed), Decimal("120.00"))
        self.assertEqual(bd.calculate_savings(Decimal("0"), pct), Decimal("0"))

    def test_apply_order_discount_picks_best_and_prevents_duplicates(self):
        day = date(2026, 6, 15)
        campaigns = [
            {"id": 10, "title": "Küçük indirim", "discountText": "%10", "startsOn": "2026-06-01"},
            {"id": 11, "title": "Sabit indirim", "discountText": "60 TL", "startsOn": "2026-06-01"},
            {"id": 12, "title": "Büyük yüzde", "discountText": "%25", "startsOn": "2026-06-01"},
            {"id": 13, "title": "Süresi dolmuş", "discountText": "%90", "startsOn": "2026-05-01", "endsOn": "2026-06-01"},
        ]
        # On 400 TL: 10% = 40, 60 TL = 60, 25% = 100 -> picks id=12 (non-stackable)
        res = bd.apply_order_discount(Decimal("400"), campaigns, today=day)
        self.assertEqual(res["campaign"]["id"], 12)
        self.assertEqual(res["savings"], Decimal("100.00"))
        self.assertEqual(res["finalTotal"], Decimal("300.00"))

        # With id=12 already applied, falls back to id=11 (60 TL)
        res2 = bd.apply_order_discount(Decimal("400"), campaigns, applied_ids={12}, today=day)
        self.assertEqual(res2["campaign"]["id"], 11)
        self.assertEqual(res2["savings"], Decimal("60.00"))
        self.assertEqual(res2["finalTotal"], Decimal("340.00"))

        # Preferred eligible campaign takes precedence
        res3 = bd.apply_order_discount(Decimal("400"), campaigns, preferred=campaigns[0], today=day)
        self.assertEqual(res3["campaign"]["id"], 10)
        self.assertEqual(res3["savings"], Decimal("40.00"))

        # Duplicate check also applies to preferred campaign
        res4 = bd.apply_order_discount(Decimal("400"), campaigns, preferred=campaigns[0], applied_ids={10}, today=day)
        self.assertEqual(res4["campaign"]["id"], 12)


if __name__ == "__main__":
    unittest.main()
