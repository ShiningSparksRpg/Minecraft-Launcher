import json
from pathlib import Path
import tempfile
import unittest

from ice_pack import PACK_NAME
from sparky_ui_pack import set_pack_active


class SparkyUiPackTests(unittest.TestCase):
    def test_preserve_other_packs_and_settings(self):
        with tempfile.TemporaryDirectory() as d:
            options = Path(d) / "options.txt"
            original = b'gamma:0.5\r\nresourcePacks:["vanilla","file/custom.zip"]\r\n'
            options.write_bytes(original)
            set_pack_active(d, True)
            self.assertEqual(json.loads(options.read_text().splitlines()[1].split(":",1)[1]),
                             ["vanilla","file/custom.zip","file/"+PACK_NAME])
            before = options.read_bytes()
            set_pack_active(d, True)
            self.assertEqual(options.read_bytes(), before)
            set_pack_active(d, False)
            self.assertEqual(options.read_bytes(), original)

    def test_invalid_is_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            options = Path(d) / "options.txt"
            options.write_bytes(b"resourcePacks:bad")
            with self.assertRaises(ValueError):
                set_pack_active(d, True)
            self.assertEqual(options.read_bytes(), b"resourcePacks:bad")

    def test_disable_missing_does_not_create_options(self):
        with tempfile.TemporaryDirectory() as d:
            set_pack_active(d, False)
            self.assertFalse((Path(d)/"options.txt").exists())
