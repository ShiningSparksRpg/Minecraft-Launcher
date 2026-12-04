import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from mod_diagnostics import inspect_mods
from unittest.mock import patch


class ModDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.mods = self.root / "mods"
        self.mods.mkdir()

    def mod(self, filename, metadata):
        with zipfile.ZipFile(self.mods / filename, "w") as archive:
            archive.writestr("fabric.mod.json", json.dumps(metadata))

    def test_missing_dependency(self):
        self.mod("a.jar", {"id": "a", "depends": {"minecraft": "*", "b": "*"}})
        self.assertEqual(inspect_mods(self.root, "fabric"), [
            ("a.jar", "Возможно отсутствует зависимость: b")])

    def test_alias_and_dependency_present(self):
        self.mod("a.jar", {"id": "a", "depends": {"alias": "*", "java": "*"}})
        self.mod("b.jar", {"id": "b", "provides": ["alias"]})
        self.assertEqual(inspect_mods(self.root, "fabric"), [])

    def test_duplicate(self):
        self.mod("a.jar", {"id": "same"})
        self.mod("b.jar", {"id": "same"})
        self.assertTrue(any("same" in reason for _, reason in inspect_mods(self.root, "fabric")))

    def test_corrupt_archive_preserved(self):
        path = self.mods / "broken.jar"
        path.write_bytes(b"broken")
        self.assertTrue(inspect_mods(self.root, "fabric"))
        self.assertEqual(path.read_bytes(), b"broken")

    def test_archive_entry_count_is_bounded(self):
        path = self.mods / "large.jar"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("one.txt", "x")
            archive.writestr("two.txt", "x")
        with patch("mod_diagnostics.MAX_ARCHIVE_ENTRIES", 1):
            issues = inspect_mods(self.root, "fabric")
        self.assertTrue(any(name == "large.jar" for name, _ in issues))

    def test_duplicate_archive_entries_are_reported(self):
        path = self.mods / "duplicate.jar"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("fabric.mod.json", '{"id":"first"}')
            archive.writestr("fabric.mod.json", '{"id":"second"}')
        issues = inspect_mods(self.root, "fabric")
        self.assertTrue(any(name == "duplicate.jar" and "повторяются" in reason
                            for name, reason in issues))

    def test_symlinked_mods_directory_is_not_scanned(self):
        outside = self.root / "outside"
        outside.mkdir()
        with zipfile.ZipFile(outside / "bad.jar", "w") as archive:
            archive.writestr("fabric.mod.json", '{"id":"bad"}')
        original = self.root / "mods-original"
        self.mods.rename(original)
        try:
            self.mods.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            original.rename(self.mods)
            self.skipTest("Symlinks unavailable")
        self.assertEqual(inspect_mods(self.root, "fabric"), [])

    def test_loader_warning(self):
        self.mod("a.jar", {"id": "a"})
        self.assertTrue(inspect_mods(self.root, "forge"))
