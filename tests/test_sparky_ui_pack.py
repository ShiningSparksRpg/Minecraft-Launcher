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

    def test_repeated_launch_preserves_player_pack_priority_and_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            options = Path(d) / "options.txt"
            packs = ["vanilla", "file/" + PACK_NAME, "file/custom.zip"]
            original = ("gamma:0.5\r\nresourcePacks:" + json.dumps(packs) + "\r\n").encode()
            options.write_bytes(original)
            set_pack_active(d, True)
            self.assertEqual(options.read_bytes(), original)

    def test_duplicate_sparky_entries_keep_first_position(self):
        with tempfile.TemporaryDirectory() as d:
            options = Path(d) / "options.txt"
            sparky = "file/" + PACK_NAME
            packs = ["vanilla", sparky, "file/custom.zip", sparky, "file/other.zip"]
            options.write_text("resourcePacks:" + json.dumps(packs), encoding="utf-8")
            set_pack_active(d, True)
            self.assertEqual(json.loads(options.read_text().split(":", 1)[1]),
                             ["vanilla", sparky, "file/custom.zip", "file/other.zip"])
            set_pack_active(d, False)
            self.assertEqual(json.loads(options.read_text().split(":", 1)[1]),
                             ["vanilla", "file/custom.zip", "file/other.zip"])

    def test_duplicate_resource_pack_lines_are_rejected_without_writing(self):
        with tempfile.TemporaryDirectory() as d:
            options = Path(d) / "options.txt"
            original = b'resourcePacks:["vanilla"]\nresourcePacks:["vanilla"]\n'
            options.write_bytes(original)
            with self.assertRaises(ValueError):
                set_pack_active(d, True)
            self.assertEqual(options.read_bytes(), original)
