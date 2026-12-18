"""Tests for SQLite online backup, off-host copy, retention pruning and restore."""

import os
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import backup
from test_auth_api import AccountApiCase, SIGNUP


class DatabaseBackupTests(AccountApiCase):
    def test_backup_offhost_copy_and_full_restore_workflow(self):
        user, cookie = self.signup()
        status, _, _ = self.request("PUT", "/api/me/saved/1", {"status": "favorite", "note": "Harika kahve"}, cookie=cookie)
        self.assertEqual(status, 200)

        with tempfile.TemporaryDirectory() as tmp:
            backup_dir = Path(tmp) / "backups"
            remote_dir = Path(tmp) / "offhost"

            result = backup.create_backup(
                db_path=self.db_path,
                backup_dir=backup_dir,
                remote_dir=remote_dir,
            )
            self.assertTrue(result["backup"].is_file())
            self.assertTrue(result["remote"].is_file())
            self.assertTrue(backup.verify_sqlite(result["backup"]))

            # Mutate the live database after backup (delete saved place).
            status, _, _ = self.request("DELETE", "/api/me/saved/1", cookie=cookie)
            self.assertEqual(status, 204)
            _, saved_after_delete, _ = self.request("GET", "/api/me/saved", cookie=cookie)
            self.assertEqual(saved_after_delete, [])

            # Restore from the verified backup and confirm data & session work again.
            restored = backup.restore_backup(result["backup"], db_path=self.db_path, safety_dir=backup_dir)
            self.assertEqual(restored["restored"], self.db_path)
            self.assertTrue(restored["safetyBackup"].is_file())

            status, me, _ = self.request("GET", "/api/auth/me", cookie=cookie)
            self.assertEqual((status, me), (200, user))
            status, saved_after_restore, _ = self.request("GET", "/api/me/saved", cookie=cookie)
            self.assertEqual(status, 200)
            self.assertEqual(len(saved_after_restore), 1)
            self.assertEqual(saved_after_restore[0]["note"], "Harika kahve")

    def test_retention_prunes_old_backups_while_keeping_minimum(self):
        self.signup()
        with tempfile.TemporaryDirectory() as tmp:
            backup_dir = Path(tmp) / "backups"
            now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
            created = []
            for days_ago in (30, 25, 20, 5, 2, 1):
                when = now - timedelta(days=days_ago)
                res = backup.create_backup(
                    db_path=self.db_path,
                    backup_dir=backup_dir,
                    keep_days=0,
                    now=when,
                )
                ts = when.timestamp()
                os.utime(res["backup"], (ts, ts))
                created.append(res["backup"])

            # keep_days=14, keep_min=4 -> keeps the 3 recent + 1 older (4 total), prunes the oldest 2.
            pruned = backup.prune_backups(backup_dir, keep_days=14, keep_min=4, now=now)
            self.assertEqual(len(pruned), 2)
            self.assertEqual(len(backup.list_backups(backup_dir)), 4)

    def test_corrupt_backup_is_rejected_before_overwriting_db(self):
        self.signup()
        with tempfile.TemporaryDirectory() as tmp:
            bad_file = Path(tmp) / "corrupt.db"
            bad_file.write_bytes(b"not-a-valid-sqlite-database")
            with self.assertRaises((sqlite3.DatabaseError, RuntimeError)):
                backup.restore_backup(bad_file, db_path=self.db_path)
            # Live DB remains intact.
            self.assertEqual(self.request("POST", "/api/auth/login", SIGNUP)[0], 200)
