import tempfile
import unittest
import zipfile
from pathlib import Path
from recovery_manager import (
    RecoveryError, create_recovery_snapshot, quarantine_mod,
    restore_quarantined_mod, recovery_report,
)


class RecoveryManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "mods").mkdir()
        (self.root / "config").mkdir()
        (self.root / "mods" / "example.jar").write_bytes(b"mod-binary")
        (self.root / "config" / "example.json").write_text("{}", encoding="utf-8")
        (self.root / ".sparky-modrinth-installed.json").write_text(
            '{"schema":1,"projects":{}}', encoding="utf-8"
        )

    def test_snapshot_contains_configs_and_mods(self):
        target = self.root / "backup.zip"
        create_recovery_snapshot(self.root, target)
        with zipfile.ZipFile(target) as archive:
            self.assertEqual(set(archive.namelist()), {"mods/example.jar", "config/example.json", ".sparky-modrinth-installed.json"})
            self.assertIsNone(archive.testzip())

    def test_quarantine_and_restore_are_reversible(self):
        disabled = quarantine_mod(self.root, "example.jar", confirmed=True)
        self.assertTrue(disabled.is_file())
        self.assertFalse((self.root / "mods" / "example.jar").exists())
        restored = restore_quarantined_mod(self.root, "example.jar", confirmed=True)
        self.assertEqual(restored.read_bytes(), b"mod-binary")

    def test_quarantine_requires_confirmation(self):
        with self.assertRaises(RecoveryError):
            quarantine_mod(self.root, "example.jar")

    def test_restore_does_not_overwrite(self):
        quarantine_mod(self.root, "example.jar", confirmed=True)
        (self.root / "mods" / "example.jar").write_bytes(b"new")
        with self.assertRaises(FileExistsError):
            restore_quarantined_mod(self.root, "example.jar", confirmed=True)
        self.assertEqual((self.root / "mods" / "example.jar").read_bytes(), b"new")

    def test_paths_are_restricted_to_single_jar(self):
        with self.assertRaises(RecoveryError):
            quarantine_mod(self.root, "../secret.jar", confirmed=True)

    def test_recovery_report_is_actionable(self):
        report = recovery_report(self.root)
        self.assertIn("findings", report)
        self.assertTrue(report["actions"])


if __name__ == "__main__":
    unittest.main()
