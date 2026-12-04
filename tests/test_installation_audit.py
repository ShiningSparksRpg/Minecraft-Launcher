import json
import tempfile
import unittest
from pathlib import Path
from installation_audit import audit_installation


class InstallationAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.version = "1.21.11"
        self.directory = self.root / "versions" / self.version
        self.directory.mkdir(parents=True)
        (self.directory / (self.version + ".jar")).write_bytes(b"jar")

    def write_metadata(self, data):
        (self.directory / (self.version + ".json")).write_text(json.dumps(data), encoding="utf-8")

    def test_valid_installation(self):
        self.write_metadata({"libraries": []})
        self.assertEqual(audit_installation(self.root, self.version), [])

    def test_missing_jar(self):
        (self.directory / (self.version + ".jar")).unlink()
        self.write_metadata({"libraries": []})
        self.assertIn("Отсутствует основной JAR-файл версии", audit_installation(self.root, self.version))

    def test_missing_library(self):
        self.write_metadata({"libraries": [{"downloads": {"artifact": {"path": "org/example/lib/1/lib.jar"}}}]})
        self.assertEqual(audit_installation(self.root, self.version), ["Отсутствуют библиотеки: 1"])

    def test_corrupt_json(self):
        (self.directory / (self.version + ".json")).write_text("{bad", encoding="utf-8")
        self.assertIn("повреждён", audit_installation(self.root, self.version)[0])

    def test_rejects_traversal(self):
        with self.assertRaises(ValueError):
            audit_installation(self.root, "../outside")

    def test_rejects_library_path_escape(self):
        self.write_metadata({"libraries": [{"downloads": {"artifact": {"path": "../../outside.jar"}}}]})
        self.assertIn("небезопасный путь", audit_installation(self.root, self.version)[0])

    def test_rejects_version_metadata_symlink_escape(self):
        external = tempfile.TemporaryDirectory()
        self.addCleanup(external.cleanup)
        outside = Path(external.name) / "outside.json"
        outside.write_text(json.dumps({"libraries": []}), encoding="utf-8")
        metadata = self.directory / (self.version + ".json")
        try:
            metadata.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        self.assertIn("Небезопасный путь", audit_installation(self.root, self.version)[0])

    def test_inherited_version_without_own_jar(self):
        self.write_metadata({"libraries": []})
        child = self.root / "versions" / "fabric-test"
        child.mkdir()
        (child / "fabric-test.json").write_text(json.dumps({"inheritsFrom": self.version}), encoding="utf-8")
        self.assertEqual(audit_installation(self.root, "fabric-test"), [])

    def test_cycle(self):
        self.write_metadata({"inheritsFrom": self.version})
        self.assertTrue(any("наследование" in issue for issue in audit_installation(self.root, self.version)))

    def test_bad_checksum(self):
        path = self.root / "libraries" / "test.jar"
        path.parent.mkdir()
        path.write_bytes(b"wrong")
        self.write_metadata({"libraries": [{"downloads": {"artifact": {"path": "test.jar", "sha1": "0" * 40}}}]})
        self.assertTrue(any("Контрольная сумма" in issue for issue in audit_installation(self.root, self.version)))

    def test_conditional_library(self):
        self.write_metadata({"libraries": [{"rules": [{"action": "allow", "os": {"name": "osx"}}], "downloads": {"artifact": {"path": "missing.jar"}}}]})
        self.assertEqual(audit_installation(self.root, self.version), [])
