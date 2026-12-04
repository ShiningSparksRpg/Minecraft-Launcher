import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import resourcepack_manager as manager


class ResourcePackTests(unittest.TestCase):

    def test_activation(self):
        with tempfile.TemporaryDirectory() as folder:
            manager.activate_pack(folder)
            text = (Path(folder) / "options.txt").read_text()
            self.assertIn("file/" + manager.PACK_NAME, text)

    def test_preserve_other_packs(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "options.txt"
            path.write_text(
                'renderDistance:12\n'
                'resourcePacks:["vanilla","file/custom.zip"]\n'
            )
            manager.activate_pack(folder)
            manager.activate_pack(folder)
            text = path.read_text()
            self.assertIn("renderDistance:12", text)
            self.assertIn("file/custom.zip", text)
            self.assertEqual(text.count(manager.PACK_NAME), 1)

    def test_cached_pack(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder) / "resourcepacks"
            directory.mkdir()
            data = b"test-resource-pack"
            (directory / manager.PACK_NAME).write_bytes(data)

            with patch.object(
                manager, "PACK_SHA256",
                hashlib.sha256(data).hexdigest()
            ), patch.object(manager.requests, "get") as get:
                manager.ensure_resourcepack(
                    folder, {"setStatus": lambda value: None}
                )
                get.assert_not_called()


    def test_compatible_pack_is_not_activated_with_main_pack(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder) / "resourcepacks"
            directory.mkdir()
            compatible = directory / "shiningsparksrpg_compatible_1.0.0.zip"
            compatible.write_bytes(b"compatible pack")
            path = Path(folder) / "options.txt"
            path.write_text(
                'resourcePacks:["vanilla","file/shiningsparksrpg_compatible_1.0.0.zip","file/custom.zip"]\n',
                encoding="utf-8",
            )

            manager.activate_pack(folder, enabled=True)

            packs = json.loads(
                next(line for line in path.read_text(encoding="utf-8").splitlines()
                     if line.startswith("resourcePacks:"))[len("resourcePacks:"):]
            )
            self.assertIn("file/" + manager.PACK_NAME, packs)
            self.assertNotIn(
                "file/shiningsparksrpg_compatible_1.0.0.zip", packs
            )
            self.assertIn("file/custom.zip", packs)
            self.assertTrue(compatible.is_file())

    def test_official_packs_are_disabled_on_other_servers(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "options.txt"
                'resourcePacks:["vanilla","file/' + manager.PACK_NAME + '",
                '"file/shiningsparksrpg_compatible_1.0.0.zip","file/custom.zip"]\n',
                + '","file/shiningsparksrpg_compatible_1.0.0.zip","file/custom.zip"]\n',
                encoding="utf-8",
            )

            manager.activate_pack(folder, enabled=False)

            packs = json.loads(
                next(line for line in path.read_text(encoding="utf-8").splitlines()
                     if line.startswith("resourcePacks:"))[len("resourcePacks:"):]
            )
            self.assertNotIn("file/" + manager.PACK_NAME, packs)
            self.assertFalse(any(
                item.startswith(manager.COMPATIBLE_PACK_PREFIX)
                for item in packs
            ))
            self.assertIn("file/custom.zip", packs)


    def test_detect_pack_tier_for_weak_and_powerful_pcs(self):
        self.assertEqual(manager.detect_pack_tier(4, 2), "light")
        self.assertEqual(manager.detect_pack_tier(8, 8), "light")
        self.assertEqual(manager.detect_pack_tier(16, 8), "full")
        self.assertEqual(manager.detect_pack_tier(16, 4), "light")

    def test_weak_pc_uses_installed_compatible_pack(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder) / "resourcepacks"
            directory.mkdir()
            compatible_name = "shiningsparksrpg_compatible_1.0.0.zip"
            compatible = directory / compatible_name
            compatible.write_bytes(b"compatible pack")
            with patch.object(manager, "detect_pack_tier", return_value="light"):
                chosen = manager.ensure_resourcepack(
                    folder, {"setStatus": lambda value: None}
                )
            self.assertEqual(chosen.name, compatible_name)
            options = (Path(folder) / "options.txt").read_text(encoding="utf-8")
            self.assertIn("file/" + compatible_name, options)
            self.assertNotIn("file/" + manager.PACK_NAME, options)

    def test_powerful_pc_uses_main_pack(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder) / "resourcepacks"
            directory.mkdir()
            compatible_name = "shiningsparksrpg_compatible_1.0.0.zip"
            (directory / compatible_name).write_bytes(b"compatible pack")
            main_data = b"main pack"
            main = directory / manager.PACK_NAME
            with (patch.object(manager, "detect_pack_tier", return_value="full"),
                  patch.object(manager, "PACK_SHA256", hashlib.sha256(main_data).hexdigest()),
                  patch.object(manager.requests, "get") as get):
                main.write_bytes(main_data)
                chosen = manager.ensure_resourcepack(
                    folder, {"setStatus": lambda value: None}
                )
                get.assert_not_called()
            self.assertEqual(chosen.name, manager.PACK_NAME)
            options = (Path(folder) / "options.txt").read_text(encoding="utf-8")
            self.assertIn("file/" + manager.PACK_NAME, options)
            self.assertNotIn("file/" + compatible_name, options)


    def test_rejects_pack_path_traversal(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                manager.activate_pack(folder, pack_name="../outside.zip")

    def test_rejects_symlinked_options_file(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            outside = root / "outside.txt"
            outside.write_text('resourcePacks:["vanilla"]\n', encoding="utf-8")
            options = root / "options.txt"
            try:
                options.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks unavailable")
            with self.assertRaises(ValueError):
                manager.activate_pack(folder)
            self.assertIn("vanilla", outside.read_text(encoding="utf-8"))

    def test_duplicate_resourcepack_keys_are_normalized(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "options.txt"
            path.write_text(
                'resourcePacks:["vanilla","file/custom.zip"]\n'
                'resourcePacks:["vanilla","file/' + manager.PACK_NAME + '"]\n',
                encoding="utf-8",
            )
            manager.activate_pack(folder)
            lines = [line for line in path.read_text(encoding="utf-8").splitlines()
                     if line.startswith("resourcePacks:")]
            self.assertEqual(len(lines), 1)
            packs = json.loads(lines[0][len("resourcePacks:"):])
            self.assertEqual(packs.count("file/" + manager.PACK_NAME), 1)
            self.assertIn("file/custom.zip", packs)


if __name__ == "__main__":
    unittest.main()
