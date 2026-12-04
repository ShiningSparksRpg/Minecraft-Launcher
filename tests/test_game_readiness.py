"""Regression checks for the next launcher readiness package."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import game_engine
import server_catalog
from runtime_install import ensure_runtime


class GameReadinessTests(unittest.TestCase):
    def test_existing_runtime_skips_full_game_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            metadata = root / "versions" / "1.21.11" / "1.21.11.json"
            metadata.parent.mkdir(parents=True)
            metadata.write_text(json.dumps({"javaVersion": {
                "component": "java-runtime-delta", "majorVersion": 21
            }}), encoding="utf-8")
            java = root / "java.exe"
            java.touch()
            lib = Mock()
            lib.runtime.get_executable_path.return_value = str(java)
            with patch("runtime_install.java_major", return_value=21):
                self.assertEqual(ensure_runtime("1.21.11", tmp, 21, {"setStatus": Mock()}, lib),
                                 (str(java.resolve()), 21))
            lib.install.install_minecraft_version.assert_not_called()
            lib.runtime.install_jvm_runtime.assert_not_called()

    def test_failed_version_scan_is_retried_without_directory_change(self):
        game_engine._INSTALLED_VERSION_CACHE.clear()
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "versions").mkdir()
            with patch.object(game_engine.mclib.utils, "get_installed_versions",
                              side_effect=[OSError("temporary failure"), [{"id": "1.21.11"}]]) as scan:
                self.assertEqual(game_engine._installed_version_id(tmp, "1.21.11", "vanilla"), "")
                self.assertEqual(game_engine._installed_version_id(tmp, "1.21.11", "vanilla"), "1.21.11")
                self.assertEqual(scan.call_count, 2)

    def test_invalid_server_port_does_not_change_favorites(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "favorites.json"
            with patch.object(server_catalog, "STORE", store):
                for address in ("example.org:0", "example.org:65536"):
                    with self.assertRaises(ValueError):
                        server_catalog.add_server("Test", address)
                self.assertFalse(store.exists())
                self.assertEqual(server_catalog.add_server("Test", "example.org:25565")["address"],
                                 "example.org:25565")
