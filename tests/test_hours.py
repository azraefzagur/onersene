"""Unit tests for structured weekly opening hours, open_status, and recommender integration (#45)."""

import unittest
from datetime import datetime
from unittest.mock import patch

import hours
import recommend


def istanbul(year, month, day, hour, minute):
    return datetime(year, month, day, hour, minute, tzinfo=hours.istanbul_tz())


class OpeningHoursTests(unittest.TestCase):
    def test_normal_day_open_closing_soon_and_closed(self):
        schedule = hours.uniform_schedule("08:00", "23:00")
        # Monday 14:00 -> open
        status = hours.open_status(schedule, now=istanbul(2026, 12, 14, 14, 0))
        self.assertEqual(status["state"], "open")
        self.assertTrue(status["isOpen"])
        self.assertIn("23:00", status["label"])

        # Monday 22:40 -> closing_soon (< 30 min)
        soon = hours.open_status(schedule, now=istanbul(2026, 12, 14, 22, 40))
        self.assertEqual(soon["state"], "closing_soon")
        self.assertTrue(soon["isOpen"])
        self.assertEqual(soon["minutesUntilClose"], 20)

        # Monday 23:15 -> closed, opens at 08:00
        closed = hours.open_status(schedule, now=istanbul(2026, 12, 14, 23, 15))
        self.assertEqual(closed["state"], "closed")
        self.assertFalse(closed["isOpen"])
        self.assertIn("08:00", closed["label"])

    def test_midnight_crossing_interval_stays_open_next_morning(self):
        schedule = hours.uniform_schedule("09:00", "18:00")
        schedule["mon"] = {"mode": "hours", "open": "18:00", "close": "02:00"}
        # Tuesday 01:30 (2026-12-15 is Tuesday) -> still open from Monday's 18:00-02:00 shift
        status = hours.open_status(schedule, now=istanbul(2026, 12, 15, 1, 30))
        self.assertEqual(status["state"], "open")
        self.assertTrue(status["isOpen"])
        self.assertEqual(status["minutesUntilClose"], 30)

        # Tuesday 01:45 -> closing_soon (15 min left)
        soon = hours.open_status(schedule, now=istanbul(2026, 12, 15, 1, 45))
        self.assertEqual(soon["state"], "closing_soon")
        self.assertEqual(soon["minutesUntilClose"], 15)

        # Tuesday 02:00 -> closed
        closed = hours.open_status(schedule, now=istanbul(2026, 12, 15, 2, 0))
        self.assertEqual(closed["state"], "closed")
        self.assertFalse(closed["isOpen"])

    def test_closed_day_and_24h_open(self):
        schedule = hours.uniform_schedule("08:30", "19:00", closed_days=("sun",))
        # Sunday 12:00 (2026-12-20 is Sunday) -> closed
        sunday = hours.open_status(schedule, now=istanbul(2026, 12, 20, 12, 0))
        self.assertEqual(sunday["state"], "closed")
        self.assertFalse(sunday["isOpen"])

        always = hours.always_open_schedule()
        status = hours.open_status(always, now=istanbul(2026, 12, 20, 3, 45))
        self.assertEqual(status["state"], "open")
        self.assertTrue(status["isOpen"])
        self.assertEqual(status["label"], "24 saat açık")

    def test_legacy_free_text_and_missing_hours_return_unknown_without_error(self):
        legacy = {"id": 9999, "name": "Eski Kafe", "openingHours": "08.00–22.00"}
        missing = {"id": 9998, "name": "Boş Kafe"}
        for business in (legacy, missing):
            status = hours.open_status(business, now=istanbul(2026, 12, 14, 15, 0))
            self.assertEqual(status["state"], "unknown")
            self.assertIsNone(status["isOpen"])
            self.assertEqual(status["label"], "Saat bilgisi yok")

    def test_recommender_filters_closed_and_finds_night_open_pharmacy_without_open_24h(self):
        fake_businesses = [
            {
                "id": 1001, "name": "Gündüz Eczanesi", "categoryId": 8, "categoryName": "Eczane",
                "latitude": 39.921, "longitude": 32.840, "address": "Maltepe", "rating": 4.9,
                "description": "Gündüz açık", "amenities": [],
                "schedule": hours.uniform_schedule("08:30", "19:00"),
            },
            {
                "id": 1002, "name": "Gece Nöbet Eczanesi", "categoryId": 8, "categoryName": "Eczane",
                "latitude": 39.922, "longitude": 32.841, "address": "Maltepe", "rating": 4.6,
                "description": "Gece 02:00'ye kadar açık", "amenities": [],
                "schedule": hours.uniform_schedule("08:30", "02:00"),
            },
        ]
        # 01:40 -> Gündüz closed, Gece open & closing in 20 minutes!
        night = istanbul(2026, 12, 15, 1, 40)
        with patch("recommend.catalog.all_businesses", return_value=fake_businesses), \
             patch("recommend.catalog.active_campaigns", return_value=[]):
            result = recommend.recommend("Gece açık eczane", now=night)
        ids = [item["business"]["id"] for item in result["recommendations"]]
        self.assertEqual(ids, [1002])
        self.assertIn("20 dk", result["recommendations"][0]["reason"])
        self.assertEqual(result["recommendations"][0]["openStatus"]["state"], "closing_soon")


if __name__ == "__main__":
    unittest.main()
