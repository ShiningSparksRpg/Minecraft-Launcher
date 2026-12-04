import unittest
from server_version import exact_version, server_profile_id


class ServerVersionTests(unittest.TestCase):
    def test_exact(self):
        for hint, version in [("Paper 1.21.11", "1.21.11"), ("Purpur 1.21.4", "1.21.4"), ("1.16.5", "1.16.5")]:
            self.assertEqual(exact_version(hint), version)

    def test_ambiguous(self):
        for hint in ("1.16.5-26.3", "1.20.x", "1.20 / 1.21", "unknown", "", None):
            self.assertIsNone(exact_version(hint))

    def test_normalization(self):
        self.assertEqual(server_profile_id("PLAY.example.net.", "1.21.11", "fabric"),
                         server_profile_id("play.example.net:25565", "1.21.11", "fabric"))

    def test_isolation(self):
        base = server_profile_id("play.example.net", "1.21.11", "fabric")
        for args in [("other.example.net", "1.21.11", "fabric"),
                     ("play.example.net:25566", "1.21.11", "fabric"),
                     ("play.example.net", "1.21.4", "fabric"),
                     ("play.example.net", "1.21.11", "vanilla")]:
            self.assertNotEqual(base, server_profile_id(*args))
        self.assertEqual(len(base), 31)

    def test_invalid(self):
        for address in ("../escape", "https://example.net", "example.net:65536", "example.net:0"):
            with self.assertRaises(ValueError):
                server_profile_id(address, "1.21.11", "fabric")


class ServerProfileFilesystemTests(unittest.TestCase):
    def test_separate_addons_and_reuse(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import profile_manager as pm

        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "profiles"
            with patch.object(pm, "PROFILE_ROOT", root), patch.object(pm, "PROFILE_INDEX", root / "profiles.json"):
                first = pm.ensure_server_profile("play.example.net", "1.21.11", "fabric")
                game = Path(first["game_dir"])
                for name in ("mods", "resourcepacks"):
                    (game / name).mkdir()
                    (game / name / "local-test.txt").write_text("local", encoding="utf-8")
                for address, version, loader in (
                    ("other.example.net", "1.21.11", "fabric"),
                    ("play.example.net:25566", "1.21.11", "fabric"),
                    ("play.example.net", "1.21.4", "fabric"),
                    ("play.example.net", "1.21.11", "vanilla"),
                ):
                    other = pm.ensure_server_profile(address, version, loader)
                    other_game = Path(other["game_dir"])
                    self.assertNotEqual(game, other_game)
                    self.assertTrue(other_game.is_dir())
                    for name in ("mods", "resourcepacks"):
                        self.assertFalse((other_game / name / "local-test.txt").exists())
                reused = pm.ensure_server_profile("PLAY.example.net:25565", "1.21.11", "fabric")
                self.assertEqual(first["id"], reused["id"])
                for name in ("mods", "resourcepacks"):
                    self.assertEqual((game / name / "local-test.txt").read_text(encoding="utf-8"), "local")
                self.assertEqual(len(pm.list_profiles()), 5)
