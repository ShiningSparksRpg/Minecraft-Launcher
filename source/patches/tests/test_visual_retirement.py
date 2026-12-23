import hashlib
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import visual_retirement as vr


class RetireVisual(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pack = self.root / "resourcepacks" / vr.PACK_NAME
        self.mod = self.root / "mods" / vr.MOD
        self.options = self.root / "options.txt"
        for path in (self.pack, self.mod):
            path.parent.mkdir()
            path.write_bytes(b"fixture")
        self.digest = hashlib.sha256(b"fixture").hexdigest()
        self.config = {"sparky_pack_digests": {str(self.pack.resolve()): self.digest}}

    def test_backup_and_idempotence(self):
        old = 'resourcePacks:["vanilla","file/Sparky resurspack.zip","file/other.zip"]\r\nmusic:1\r\n'
        self.options.write_bytes(old.encode())
        api = self.mod.with_name("fabric-api.jar")
        api.write_bytes(b"user")
        with patch.object(vr, "MOD_HASHES", {self.digest}):
            backup = vr.retire_visual(self.root, self.config)
            self.assertIsNone(vr.retire_visual(self.root, self.config))
        for path in (self.pack, self.mod):
            self.assertFalse(path.exists())
            self.assertEqual((backup / path.name).read_bytes(), b"fixture")
        self.assertEqual((backup / self.options.name).read_bytes(), old.encode())
        self.assertEqual(api.read_bytes(), b"user")
        self.assertIn("file/other.zip", self.options.read_text())
        self.assertNotIn(vr.PACK_NAME, self.options.read_text())

    def test_unrecognized_files_untouched(self):
        self.assertIsNone(vr.retire_visual(self.root, {}))
        self.assertTrue(self.mod.exists() and self.pack.exists())

    def test_restore_if_options_invalid(self):
        self.options.write_text("resourcePacks:broken")
        with self.assertRaises(ValueError):
            vr.retire_visual(self.root, self.config)
        self.assertEqual(self.pack.read_bytes(), b"fixture")
        self.assertEqual(self.options.read_text(), "resourcePacks:broken")

    def test_no_packed_visual_dependency(self):
        import desktop_shell
        self.assertNotIn("visual", [row[0] for row in desktop_shell.NAV])
        for filename in ("main.py","tab_profile_settings.py","game_engine.py","build_windows.bat"):
            file = Path(__file__).resolve().parents[1] / filename
            if filename == "build_windows.bat" and not file.exists() and sys.platform != "win32":
                continue  # Unix source archives contain no Windows build script.
            source = file.read_text(encoding="utf-8")
            self.assertNotIn("sparky-ui-bundle", source)
            self.assertNotIn("from ice_pack", source)
