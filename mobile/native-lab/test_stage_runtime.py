import tempfile
import unittest
from pathlib import Path
from stage_runtime import stage_runtime


class StageRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "jre"
        self.root.mkdir()
        (self.root / "bin").mkdir()
        (self.root / "bin/java").write_bytes(b"java")
        (self.root / "bin/java").chmod(0o755)
        (self.root / "lib/server").mkdir(parents=True)
        (self.root / "lib/server/libjvm.so").write_bytes(b"jvm")
        (self.root / "legal").mkdir()
        (self.root / "legal/LICENSE").write_text("license")
        self.target = self.root.parent / "staged"

    def test_internal_file_link_is_materialized(self):
        (self.root / "legal/NOTICE").symlink_to("LICENSE")
        stage_runtime(self.root, self.target)
        self.assertFalse((self.target / "legal/NOTICE").is_symlink())
        self.assertEqual((self.target / "legal/NOTICE").read_text(), "license")
        self.assertTrue((self.target / "bin/java").stat().st_mode & 0o111)

    def test_escape_rejected(self):
        external = self.root.parent / "outside"
        external.write_text("outside")
        (self.root / "bad").symlink_to(external)
        with self.assertRaises(ValueError):
            stage_runtime(self.root, self.target)
        self.assertFalse(self.target.exists())

    def test_directory_cycle_rejected(self):
        (self.root / "legal/cycle").symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            stage_runtime(self.root, self.target)
        self.assertFalse(self.target.exists())
