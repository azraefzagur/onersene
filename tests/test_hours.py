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

    def test_weekly_schedule_weekday_weekend_and_overrides(self):
        schedule = hours.weekly_schedule(
            ("08:00", "19:00"),
            sat=("09:00", "17:00"),
            sun="closed",
            overrides={"fri": ("08:00", "21:00")},
        )
        valid = hours.validate_schedule(schedule)
        self.assertIsNotNone(valid)
        # Friday 20:00 (2026-12-18 is Friday) -> open via override
        fri = hours.open_status(valid, now=istanbul(2026, 12, 18, 20, 0))
        self.assertTrue(fri["isOpen"])
        # Saturday 17:30 (2026-12-19 is Saturday) -> closed (closed at 17:00)
        sat = hours.open_status(valid, now=istanbul(2026, 12, 19, 17, 30))
        self.assertFalse(sat["isOpen"])
        # Next open day is Monday (Sunday is closed) -> label mentions Pazartesi & 08:00
        self.assertIn("Pazartesi", sat["label"])
        self.assertIn("08:00", sat["label"])

    def test_overnight_into_closed_sunday_and_24h_normalization(self):
        # Saturday 11:00-01:00, Sunday closed
        schedule = hours.weekly_schedule(("11:00", "01:00"), sat=("11:00", "01:00"), sun="closed")
        # Sunday 00:30 (2026-12-20 is Sunday) -> still open from Saturday overnight shift
        sun_early = hours.open_status(schedule, now=istanbul(2026, 12, 20, 0, 30))
        self.assertEqual(sun_early["state"], "open")
        self.assertTrue(sun_early["isOpen"])
        # Sunday 00:45 -> closing_soon (15 min left)
        sun_soon = hours.open_status(schedule, now=istanbul(2026, 12, 20, 0, 45))
        self.assertEqual(sun_soon["state"], "closing_soon")
        self.assertEqual(sun_soon["minutesUntilClose"], 15)
        # Sunday 01:00 -> closed until Monday 11:00
        sun_closed = hours.open_status(schedule, now=istanbul(2026, 12, 20, 1, 0))
        self.assertEqual(sun_closed["state"], "closed")
        self.assertFalse(sun_closed["isOpen"])
        self.assertIn("11:00", sun_closed["label"])

        # 24:00 close time normalizes to 00:00 (midnight)
        midnight_sched = hours.validate_schedule(hours.uniform_schedule("07:30", "24:00"))
        self.assertIsNotNone(midnight_sched)
        self.assertEqual(midnight_sched["mon"]["close"], "00:00")
        self.assertEqual(
            hours.open_status(midnight_sched, now=istanbul(2026, 12, 14, 23, 45))["state"],
            "closing_soon",
        )
        self.assertFalse(
            hours.open_status(midnight_sched, now=istanbul(2026, 12, 15, 0, 0))["isOpen"]
        )

    def test_overnight_into_24h_day_does_not_mark_closing_soon(self):
        schedule = hours.weekly_schedule(("18:00", "02:00"), sat="24h", sun="24h")
        # Saturday 01:45 -> today is 24h, so it stays open 24h instead of closing at 02:00
        sat_early = hours.open_status(schedule, now=istanbul(2026, 12, 19, 1, 45))
        self.assertEqual(sat_early["state"], "open")
        self.assertEqual(sat_early["label"], "24 saat açık")


if __name__ == "__main__":
    unittest.main()
