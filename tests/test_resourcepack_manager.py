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


if __name__ == "__main__":
    unittest.main()
