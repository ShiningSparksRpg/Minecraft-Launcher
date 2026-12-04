import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
import profile_manager as pm

class ProfileManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        pm.PROFILE_ROOT = Path(self.tmp.name) / "profiles"
        pm.PROFILE_INDEX = pm.PROFILE_ROOT / "profiles.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_verify_export_import_delete(self):
        item = pm.create_profile("Test Pack", "1.21.1", "fabric", 6)
        self.assertEqual(item["id"], "test-pack")
        self.assertFalse(pm.verify_profile(item["id"])["ok"])
        game = Path(item["game_dir"])
        for name in ("versions", "libraries", "assets"):
            (game / name).mkdir(parents=True)
        self.assertTrue(pm.verify_profile(item["id"])["ok"])
        marker = game / "options.txt"
        marker.write_text("sound:0.5", encoding="utf-8")
        archive = Path(self.tmp.name) / "profile.zip"
        pm.export_profile(item["id"], str(archive))
        imported = pm.import_profile(str(archive), "Imported Pack")
        self.assertTrue((Path(imported["game_dir"]) / "options.txt").is_file())
        pm.delete_profile(imported["id"])
        self.assertNotIn(imported["id"], [p["id"] for p in pm.list_profiles()])

    def test_create_rolls_back_folder_when_index_write_fails(self):
        with patch.object(pm, "_write_index", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                pm.create_profile("Rollback Pack", "1.21.1", "vanilla", 4)
        self.assertFalse((pm.PROFILE_ROOT / "rollback-pack").exists())
        self.assertNotIn("rollback-pack", [p["id"] for p in pm.list_profiles()])

    def test_delete_rolls_back_folder_when_index_write_fails(self):
        item = pm.create_profile("Delete Rollback", "1.21.1", "vanilla", 4)
        folder = pm.PROFILE_ROOT / item["id"]
        with patch.object(pm, "_write_index", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                pm.delete_profile(item["id"])
        self.assertTrue(folder.is_dir())
        self.assertIn(item["id"], [p["id"] for p in pm.list_profiles()])

    def test_import_rejects_crc_failure_before_creating_profile(self):
        archive = Path(self.tmp.name) / "bad-crc.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("sparky-profile.json", '{"name":"Bad","minecraft_version":"1.21.1","loader":"vanilla"}')
        with patch("profile_manager.zipfile.ZipFile.testzip", return_value="sparky-profile.json"):
            with self.assertRaises(ValueError):
                pm.import_profile(str(archive))
        self.assertEqual(pm.list_profiles(), [])

    def test_export_is_atomic_when_junction_is_detected(self):
        item = pm.create_profile("Junction Pack", "1.21.1", "vanilla", 4)
        game = Path(item["game_dir"])
        junction = game / "linked-folder"
        junction.mkdir()
        (junction / "private.txt").write_text("private", encoding="utf-8")
        original = pm._is_reparse_point

        def mark_junction(path):
            return Path(path).resolve() == junction.resolve() or original(Path(path))

        destination = Path(self.tmp.name) / "export.zip"
        with patch.object(pm, "_is_reparse_point", side_effect=mark_junction):
            with self.assertRaises(ValueError):
                pm.export_profile(item["id"], str(destination))
        self.assertFalse(destination.exists())
        self.assertEqual(list(Path(self.tmp.name).glob("sparky-profile-*.part")), [])

    def test_reject_zip_slip(self):
        archive = Path(self.tmp.name) / "bad.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("sparky-profile.json", '{"name":"Bad","minecraft_version":"1.21.1","loader":"vanilla"}')
            zf.writestr(".minecraft/../../outside.txt", "bad")
        with self.assertRaises(ValueError):
            pm.import_profile(str(archive))


    def test_reject_windows_backslash_traversal(self):
        archive = Path(self.tmp.name) / "windows-traversal.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("sparky-profile.json", '{"name":"Bad","minecraft_version":"1.21.1","loader":"vanilla"}')
            zf.writestr(".minecraft\\..\\..\\outside.txt", "bad")
        with self.assertRaises(ValueError):
            pm.import_profile(str(archive))

    def test_export_rejects_symlink(self):
        item = pm.create_profile("Symlink Pack", "1.21.1", "vanilla", 4)
        game = Path(item["game_dir"])
        outside = Path(self.tmp.name) / "outside.txt"
        outside.write_text("private", encoding="utf-8")
        link = game / "linked.txt"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks are unavailable in this environment")
        with self.assertRaises(ValueError):
            pm.export_profile(item["id"], str(Path(self.tmp.name) / "export.zip"))

    def test_reject_duplicate_zip_entries(self):
        archive = Path(self.tmp.name) / "duplicate.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("sparky-profile.json", '{"name":"Bad","minecraft_version":"1.21.1","loader":"vanilla"}')
            zf.writestr("sparky-profile.json", '{"name":"Bad2","minecraft_version":"1.21.1","loader":"vanilla"}')
        with self.assertRaises(ValueError):
            pm.import_profile(str(archive))


    def test_update_profile_settings_are_isolated_and_validated(self):
        first = pm.create_profile("First", "1.21.1", "fabric", 4)
        second = pm.create_profile("Second", "1.21.1", "forge", 6)
        java = Path(self.tmp.name) / "java.exe"
        java.write_bytes(b"runtime")
        updated = pm.update_profile_settings(first["id"], ram_gb=8, java_path=str(java))
        self.assertEqual(updated["ram_gb"], 8)
        self.assertEqual(updated["java_path"], str(java.resolve()))
        untouched = next(p for p in pm.list_profiles() if p["id"] == second["id"])
        self.assertEqual(untouched["ram_gb"], 6)
        with self.assertRaises(ValueError):
            pm.update_profile_settings(first["id"], ram_gb=32)
        with self.assertRaises(ValueError):
            pm.update_profile_settings(first["id"], java_path=str(Path(self.tmp.name) / "missing.exe"))


if __name__ == "__main__":
    unittest.main()
