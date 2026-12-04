"""Recovery and integrity checks preserve the user's data."""
import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from installation_audit import audit_installation
from recovery_manager import create_recovery_snapshot, recovery_report


class RecoveryPackageFourTests(unittest.TestCase):
    def test_backup_includes_options_without_touching_worlds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "options.txt").write_text("renderDistance:8", encoding="utf-8")
            (root / "saves").mkdir()
            (root / "saves" / "world.dat").write_bytes(b"keep")
            target = create_recovery_snapshot(root, root / "backup.zip")
            with zipfile.ZipFile(target) as archive:
                self.assertEqual(archive.read("options.txt"), b"renderDistance:8")
                self.assertNotIn("saves/world.dat", archive.namelist())
            self.assertEqual((root / "saves" / "world.dat").read_bytes(), b"keep")

    def test_recovery_uses_launcher_log_if_no_crash_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "logs"
            folder.mkdir()
            (folder / "sparky-launcher-latest.log").write_text("UnsupportedClassVersionError", encoding="utf-8")
            report = recovery_report(tmp)
            self.assertEqual(report["report"], "sparky-launcher-latest.log")
            self.assertEqual(report["findings"][0]["category"], "java")

    def test_client_jar_sha1_checks_corruption_without_deleting(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "versions" / "1.21.11"
            folder.mkdir(parents=True)
            jar = folder / "1.21.11.jar"
            jar.write_bytes(b"correct")
            (folder / "1.21.11.json").write_text(json.dumps({
                "downloads": {"client": {"sha1": hashlib.sha1(b"correct").hexdigest()}},
                "libraries": []
            }), encoding="utf-8")
            self.assertEqual(audit_installation(tmp, "1.21.11"), [])
            jar.write_bytes(b"corrupt")
            self.assertTrue(any("основного JAR" in issue for issue in audit_installation(tmp, "1.21.11")))
            self.assertEqual(jar.read_bytes(), b"corrupt")
