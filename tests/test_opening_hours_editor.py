"""Tests for the structured 7-day opening hours editor and 'Closed Today' toggle."""

from pathlib import Path

import hours
from test_business_api import BusinessApiCase

ROOT = Path(__file__).resolve().parent.parent


class OpeningHoursEditorTests(BusinessApiCase):
    def test_owner_can_save_structured_7_day_schedule_and_close_today(self):
        owner = self.register("hours-owner@example.com", role="business")
        today_key = hours.DAYS[hours.now_istanbul().weekday()]
        schedule = hours.uniform_schedule("08:30", "22:30", closed_days=(today_key,))

        biz = self.create_business(
            owner,
            name="Saatli Kafe",
            categoryId=2,
            schedule=schedule,
        )

        # Open-status endpoint immediately recognizes 'closed today'
        open_map = self.get("/api/businesses/open-status")
        status = open_map[str(biz["id"])]
        self.assertEqual(status["state"], "closed")
        self.assertFalse(status["isOpen"])

        # Extras endpoint returns 7 formatted Turkish schedule rows
        extras = self.get(f"/api/businesses/{biz['id']}/extras")
        self.assertEqual(len(extras["scheduleRows"]), 7)
        today_row = next(r for r in extras["scheduleRows"] if r["day"] == today_key)
        self.assertEqual(today_row["text"], "Kapalı")

        # Invalid schedule (open == close) is rejected with 400 on field openingHours
        bad_schedule = hours.uniform_schedule("10:00", "10:00")
        _, err = self.call(
            "PUT",
            "/api/my/business",
            {
                "name": "Saatli Kafe",
                "categoryId": 2,
                "address": "Kızılay, Ankara",
                "latitude": 39.92,
                "longitude": 32.85,
                "schedule": bad_schedule,
            },
            client=owner,
            expect=400,
        )
        self.assertEqual(err["field"], "openingHours")

    def test_panel_edit_renders_day_by_day_editor_and_close_today_button(self):
        business_js = (ROOT / "business.js").read_text(encoding="utf-8")
        css = (ROOT / "style.css").read_text(encoding="utf-8")
        self.assertIn("data-hours-editor", business_js)
        self.assertIn("data-hours-close-today", business_js)
        self.assertIn("data-hours-copy-all", business_js)
        self.assertIn("data-hours-table", business_js)
        self.assertIn(".os-hours-row", css)
        self.assertIn(".os-detail-hours-card", css)
