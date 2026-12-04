import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from mod_diagnostics import inspect_mods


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

    def test_loader_warning(self):
        self.mod("a.jar", {"id": "a"})
        self.assertTrue(inspect_mods(self.root, "forge"))
