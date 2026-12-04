"""Non-destructive repair and rollback regressions."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from features import repair_client_files


class RepairPackageFiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for folder in ("assets", "libraries", "versions", "saves", "mods"):
            (self.root / folder).mkdir()
            (self.root / folder / "data").write_bytes(folder.encode())

    def test_backup_contains_only_system_folders(self):
        backup = repair_client_files(self.root)
        self.assertEqual({p.name for p in backup.iterdir()}, {"assets", "libraries", "versions"})
        for folder in ("saves", "mods"):
            self.assertEqual((self.root / folder / "data").read_bytes(), folder.encode())

    def test_failed_second_move_restores_first_folder(self):
        original = os.rename
        def fail_second(source, target):
            if Path(source) == self.root / "libraries":
                raise OSError("Simulated locked directory")
            return original(source, target)
        with patch("os.rename", side_effect=fail_second):
            with self.assertRaises(OSError):
                repair_client_files(self.root)
        for folder in ("assets", "libraries", "versions", "saves", "mods"):
            self.assertEqual((self.root / folder / "data").read_bytes(), folder.encode())

    def test_prevalidation_does_not_move_anything(self):
        import shutil
        shutil.rmtree(self.root / "libraries")
        (self.root / "libraries").write_bytes(b"not a directory")
        with self.assertRaises(ValueError):
            repair_client_files(self.root)
        self.assertTrue((self.root / "assets" / "data").is_file())
        self.assertFalse((self.root / "repair-backups").exists())
