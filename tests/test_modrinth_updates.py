import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import modrinth_updates as updates


def version(version_id, published, filename="sample.jar"):
    payload = b"old" if version_id == "v1" else b"new"
    return {
        "id": version_id,
        "date_published": published,
        "files": [{
            "filename": filename,
            "url": "https://cdn.modrinth.com/" + filename,
            "hashes": {"sha1": hashlib.sha1(payload).hexdigest()},
            "primary": True,
        }],
    }


class ModrinthUpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.game = Path(self.temp.name) / "game"
        (self.game / "mods").mkdir(parents=True)
        self.target = self.game / "mods" / "sample.jar"
        self.target.write_bytes(b"old")
        self.v1 = version("v1", "2026-01-01T00:00:00Z")
        self.v2 = version("v2", "2026-02-01T00:00:00Z")
        with patch.object(updates.catalog, "compatible_versions", return_value=[self.v1]):
            updates.record_modrinth_install(
                self.game, "project123", "Sample Mod", "1.21.11", "fabric", ["sample.jar"]
            )

    def test_check_reports_available_update_without_changing_file(self):
        with patch.object(updates.catalog, "compatible_versions", return_value=[self.v2, self.v1]):
            report = updates.check_modrinth_updates(self.game)
        self.assertEqual(report[0]["status"], "update_available")
        self.assertEqual(self.target.read_bytes(), b"old")

    def test_update_replaces_only_tracked_unchanged_jar(self):
        with patch.object(updates.catalog, "compatible_versions", return_value=[self.v2, self.v1]), \
             patch.object(updates.catalog, "_download_verified", return_value=b"new"):
            result = updates.update_modrinth_project(self.game, "project123")
        self.assertTrue(result["updated"])
        self.assertEqual(self.target.read_bytes(), b"new")
        with patch.object(updates.catalog, "compatible_versions", return_value=[self.v2, self.v1]):
            report = updates.check_modrinth_updates(self.game)
        self.assertEqual(report[0]["status"], "up_to_date")

    def test_modified_local_jar_is_never_overwritten(self):
        self.target.write_bytes(b"user-customized")
        with patch.object(updates.catalog, "compatible_versions", return_value=[self.v2, self.v1]):
            report = updates.check_modrinth_updates(self.game)
        self.assertEqual(report[0]["status"], "modified")
        with patch.object(updates.catalog, "_download_verified") as download:
            with self.assertRaises(updates.ModrinthUpdateError):
                updates.update_modrinth_project(self.game, "project123")
        download.assert_not_called()
        self.assertEqual(self.target.read_bytes(), b"user-customized")

    def test_missing_tracked_jar_is_reported(self):
        self.target.unlink()
        report = updates.check_modrinth_updates(self.game)
        self.assertEqual(report[0]["status"], "missing")

    def test_unknown_project_cannot_be_updated(self):
        with self.assertRaises(updates.ModrinthUpdateError):
            updates.update_modrinth_project(self.game, "unknown")

    def test_changed_filename_requires_manual_reinstall(self):
        changed = version("v2", "2026-02-01T00:00:00Z", "renamed.jar")
        with patch.object(updates.catalog, "compatible_versions", return_value=[changed, self.v1]):
            with self.assertRaises(updates.ModrinthUpdateError):
                updates.update_modrinth_project(self.game, "project123")
        self.assertEqual(self.target.read_bytes(), b"old")


if __name__ == "__main__":
    unittest.main()
