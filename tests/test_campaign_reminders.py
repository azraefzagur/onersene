import unittest
from datetime import date, timedelta
from unittest.mock import patch
from test_business_api import BusinessApiCase
from storage import connect


class ReminderTests(BusinessApiCase):
    path = "/api/me/campaign-reminders"

    def setUp(self):
        super().setUp()
        self.owner = self.register("shop@example.com", role="business")
        self.create_business(self.owner)
        self.reader = self.register("reader@example.com")
        _, item = self.call("POST", "/api/my/campaigns", {"title": "Test"}, client=self.owner, expect=201)
        self.cid = item["id"]
        self.call("PUT", f"/api/me/saved-campaigns/{self.cid}", client=self.reader, expect=204)
        self.today = date(2027, 1, 30)
        clock = patch("campaign_reminders.today_tr", return_value=self.today)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.end(2)

    def end(self, days):
        with connect() as db:
            db.execute("UPDATE campaigns SET starts_on=?,ends_on=? WHERE id=?",
                       ("2020-01-01", (self.today + timedelta(days=days)).isoformat(), self.cid))

    def items(self):
        return self.get(self.path, self.reader)["items"]

    def update(self, body):
        return self.call("PUT", self.path, body, client=self.reader, expect=200)[1]

    def test_countdown_and_expiration(self):
        self.end(4)
        self.assertEqual(self.items(), [])
        for n in (3, 2, 1, 0, -1):
            self.end(n)
            item, = self.items()
            self.assertEqual((item["daysLeft"], item["ended"]), (n, n < 0))
        self.update({"dismiss": [self.cid]})
        self.clock.return_value += timedelta(days=1)
        self.assertEqual(self.items(), [])

    def test_dismiss_and_mute(self):
        self.assertEqual(self.update({"dismiss": [self.cid]})["items"], [])
        self.assertEqual(self.items(), [])
        self.clock.return_value += timedelta(days=2)
        self.assertEqual(self.items()[0]["daysLeft"], 0)
        self.update({"enabled": False})
        self.assertEqual(self.get(self.path, self.reader), {"enabled": False, "items": []})
        self.assertTrue(self.update({"enabled": True})["items"])

    def test_isolation_and_pause(self):
        self.call("GET", self.path, expect=401)
        other = self.register("other@example.com")
        self.assertEqual(self.get(self.path, other)["items"], [])
        self.call("PUT", self.path, {"dismiss": [self.cid]}, client=other, expect=200)
        self.assertEqual(len(self.items()), 1)
        self.call("PUT", self.path, {"enabled": False}, client=self.reader, csrf=False, expect=403)
        with connect() as db:
            db.execute("UPDATE campaigns SET is_active=0 WHERE id=?", (self.cid,))
        self.assertTrue(self.items()[0]["ended"])
        self.update({"dismiss": [self.cid]})
        self.assertEqual(self.items(), [])


class ReminderMigrationTests(unittest.TestCase):
    def check_upgrade(self, preview):
        import sqlite3
        import storage
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("PRAGMA foreign_keys=ON")
        versions = storage.MIGRATIONS[:8]
        if preview:
            versions = versions[:7] + ((8, dict(storage.MIGRATIONS)[9]),)
        with patch.object(storage, "MIGRATIONS", versions):
            storage.migrate(db)
        db.execute("INSERT INTO users(id,email,password_hash,display_name,created_at) VALUES(1,'a@example.com','x','A','now')")
        db.execute("INSERT INTO saved_campaigns VALUES(1,-1,'now')")
        if preview:
            db.execute("INSERT INTO muted_campaign_reminders VALUES(1)")
            db.execute("INSERT INTO dismissed_campaign_reminders VALUES(1,-1,'2026-12-18')")
        else:
            db.execute("INSERT INTO business_reviews VALUES(1,1,1,5,'ok','now','now')")
        db.commit()
        storage.migrate(db)
        storage.migrate(db)
        self.assertGreaterEqual(storage.schema_version(db), 9)
        self.assertEqual(db.execute("SELECT campaign_id FROM saved_campaigns").fetchone(), (-1,))
        self.assertEqual(db.execute("SELECT count(*) FROM business_reviews").fetchone()[0], int(not preview))
        for table in ("muted_campaign_reminders", "dismissed_campaign_reminders"):
            self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone()[0], int(preview))
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_upgrade_reviews(self):
        self.check_upgrade(False)

    def test_upgrade_reminder_preview(self):
        self.check_upgrade(True)
