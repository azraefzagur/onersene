"""Automated verification tests for the 10-prompt AI harness and invalid-credential fallback (#15)."""

import os
import unittest
from unittest.mock import patch

import recommend
from scripts.verify_gemini_ai import VERIFICATION_PROMPTS, run_verification


class FailingGemini:
    """Simulates invalid credentials or API failure."""

    enabled = True

    def choose(self, message, candidates, location_known):
        return None


class HallucinatingGemini:
    """Simulates a model trying to invent a non-existent business ID."""

    enabled = True

    def choose(self, message, candidates, location_known):
        return {
            "intro": "İşte önerilerim:",
            "recommendations": [
                {"businessId": 999999, "reason": "Uydurma işletme"},
                {"businessId": candidates[0]["business"]["id"], "reason": "Gerçek aday işletme"},
            ],
        }


class GeminiVerificationTests(unittest.TestCase):
    def test_ten_prompts_pass_in_rule_fallback_mode(self):
        self.assertEqual(len(VERIFICATION_PROMPTS), 10)
        with patch.dict(os.environ, {"ONERSENE_AI": "off"}):
            report = run_verification(require_ai=False)
        self.assertEqual(report["failures"], [])
        self.assertEqual(len(report["results"]), 10)
        for row in report["results"]:
            self.assertEqual(row["source"], "rules")
            self.assertLessEqual(row["count"], 3)

    def test_invalid_credentials_fall_back_gracefully_to_rules(self):
        report = run_verification(gemini=FailingGemini(), require_ai=False)
        self.assertEqual(report["failures"], [])
        self.assertTrue(all(r["source"] == "rules" for r in report["results"]))

    def test_hallucinated_business_id_from_ai_is_rejected(self):
        output = recommend.recommend("Yakında kafe", 39.9208, 32.8401, gemini=HallucinatingGemini())
        ids = [item["business"]["id"] for item in output["recommendations"]]
        self.assertNotIn(999999, ids)
        self.assertEqual(len(ids), 1)
        self.assertEqual(output["source"], "ai")


if __name__ == "__main__":
    unittest.main()
