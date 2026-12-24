"""Tests for admin system health metrics and online SQLite backup endpoints."""

import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import admin_api
import backup
from test_business_api import BusinessApiCase


class AdminBackupApiTests(BusinessApiCase):
    def make_admin_client(self, email="admin@example.com"):
        client = self.register(email, role="user")
        admin_api.make_admin(email)
        return client

    def test_system_and_backup_require_admin(self):
        regular = self.register("normal@example.com", role="user")
        self.call("GET", "/api/admin/system", expect=401)
        self.call("GET", "/api/admin/system", client=regular, expect=403)
        self.call("POST", "/api/admin/backup", {}, expect=401)
        self.call("POST", "/api/admin/backup", {}, client=regular, expect=403)

    def test_system_metrics_and_backup_creation(self):
        admin = self.make_admin_client()
        with tempfile.TemporaryDirectory() as backup_dir:
            with patch.dict(os.environ, {"ONERSENE_BACKUP_DIR": backup_dir}):
                _, info = self.call("GET", "/api/admin/system", client=admin, expect=200)
                self.assertGreater(info["schemaVersion"], 0)
                self.assertGreater(info["dbSizeBytes"], 0)
                self.assertEqual(info["uploadsCount"], 0)
                self.assertEqual(info["uploadsSizeBytes"], 0)
                self.assertEqual(info["backupCount"], 0)
                self.assertIsNone(info["latestBackup"])

                _, created = self.call("POST", "/api/admin/backup", {}, client=admin, expect=201)
                self.assertTrue(created["name"].startswith("onersene-"))
                self.assertGreater(created["sizeBytes"], 0)
                backup_path = Path(backup_dir) / created["name"]
                self.assertTrue(backup_path.is_file())
                self.assertTrue(backup.verify_sqlite(backup_path))

                _, after = self.call("GET", "/api/admin/system", client=admin, expect=200)
                self.assertEqual(after["backupCount"], 1)
                self.assertIsNotNone(after["latestBackup"])
                self.assertEqual(after["latestBackup"]["name"], created["name"])

                _, actions = self.call("GET", "/api/admin/actions", client=admin, expect=200)
                self.assertTrue(any(a["action"] == "create_backup" and a["targetType"] == "system" for a in actions))
