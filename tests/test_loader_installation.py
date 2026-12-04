import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import game_engine


class LoaderInstallationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.java = self.root / "java.exe"
        self.java.write_bytes(b"java")
        self.callbacks = {"setStatus": Mock()}

    def test_fabric_installer_supporting_reduced_signature(self):
        called = {}
        def install(version, game_dir):
            called["args"] = (version, game_dir)
        fake = SimpleNamespace(
            fabric=SimpleNamespace(install_fabric=install),
            utils=SimpleNamespace(get_installed_versions=lambda _root: [
                {"id": "fabric-loader-0.16.0-1.21.1"}
            ]),
        )
        with patch.object(game_engine, "mclib", fake):
            result = game_engine._install_game("1.21.1", "fabric", str(self.root / "game"),
                                               self.callbacks, str(self.java))
        self.assertEqual(result, "fabric-loader-0.16.0-1.21.1")
        self.assertEqual(called["args"][0], "1.21.1")

    def test_neoforge_receives_supported_java_and_callbacks(self):
        called = {}
        def install(version, game_dir, callback=None, java=None):
            called.update(version=version, game_dir=game_dir, callback=callback, java=java)
        fake = SimpleNamespace(
            neoforge=SimpleNamespace(install_neoforge=install),
            utils=SimpleNamespace(get_installed_versions=lambda _root: [
                {"id": "neoforge-21.1.1-1.21.1"}
            ]),
        )
        with patch.object(game_engine, "mclib", fake):
            result = game_engine._install_game("1.21.1", "neoforge", str(self.root / "game"),
                                               self.callbacks, str(self.java))
        self.assertIn("neoforge", result)
        self.assertEqual(called["java"], str(self.java.resolve()))
        self.assertIs(called["callback"], self.callbacks)

    def test_unified_neoforge_uses_actual_installed_version_id(self):
        installer = Mock(return_value="neoforge-21.1.1")
        fake = SimpleNamespace(
            mod_loader=SimpleNamespace(get_mod_loader=lambda _: SimpleNamespace(install=installer)),
            utils=SimpleNamespace(get_installed_versions=lambda _: [{"id": "neoforge-21.1.1"}]),
        )
        with patch.object(game_engine, "mclib", fake):
            result = game_engine._install_game("1.21.1", "neoforge", str(self.root / "game"),
                                               self.callbacks, str(self.java))
        self.assertEqual(result, "neoforge-21.1.1")
        installer.assert_called_once()

    def test_rejects_symlink_java(self):
        link = self.root / "java-link.exe"
        try:
            link.symlink_to(self.java)
        except OSError:
            self.skipTest("Symlinks unavailable")
        fake = SimpleNamespace()
        with patch.object(game_engine, "mclib", fake):
            with self.assertRaises(RuntimeError):
                game_engine._install_game("1.21.1", "fabric", str(self.root / "game"),
                                           self.callbacks, str(link))


if __name__ == "__main__":
    unittest.main()
