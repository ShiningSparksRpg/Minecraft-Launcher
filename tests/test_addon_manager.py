import tempfile
import unittest
from pathlib import Path

import addon_manager


class AddonManagerSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.mods = self.root / "mods"
        self.mods.mkdir()

    def test_lists_only_regular_jar_files(self):
        (self.mods / "normal.jar").write_bytes(b"jar")
        outside = self.root / "outside.jar"
        outside.write_bytes(b"private")
        try:
            (self.mods / "linked.jar").symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        result = addon_manager.list_installed_mods(self.root)
        self.assertEqual([item["name"] for item in result], ["normal.jar"])

    def test_remove_rejects_symlinked_jar(self):
        outside = self.root / "outside.jar"
        outside.write_bytes(b"keep")
        link = self.mods / "linked.jar"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        with self.assertRaises(ValueError):
            addon_manager.remove_installed_mod("linked.jar", self.root)
        self.assertEqual(outside.read_bytes(), b"keep")

    def test_mod_directory_symlink_is_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        original = self.root / "mods-original"
        self.mods.rename(original)
        try:
            self.mods.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            original.rename(self.mods)
            self.skipTest("Symlinks unavailable")
        with self.assertRaises(ValueError):
            addon_manager.list_installed_mods(self.root)

    def test_rejects_unsafe_mod_filename(self):
        with self.assertRaises(ValueError):
            addon_manager.remove_installed_mod("../outside.jar", self.root)


if __name__ == "__main__":
    unittest.main()
