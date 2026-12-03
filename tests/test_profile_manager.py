import tempfile
import unittest
import zipfile
from pathlib import Path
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

if __name__ == "__main__":
    unittest.main()
