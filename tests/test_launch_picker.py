import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from launch_picker import (filter_rows, profile_rows, release_rows, server_rows,
                           loader_rows, ensure_quick_profile)


class LaunchPickerTests(unittest.TestCase):
    def test_numeric_version_order_and_release_filter(self):
        entries = [{"id": "1.21.9", "type": "release"},
                   {"id": "1.21.10", "type": "release"},
                   {"id": "1.21.11", "type": "release"},
                   {"id": "1.22", "type": "snapshot"},
                   {"id": "../../evil", "type": "release"}]
        rows = release_rows(entries, "1.21.11")
        self.assertEqual([r.key for r in rows], ["1.21.11", "1.21.10", "1.21.9"])

    def test_duplicate_names_keep_distinct_profile_identity(self):
        profiles = [{"id": "a", "name": "RPG", "minecraft_version": "1.21.11", "loader": "fabric"},
                    {"id": "b", "name": "RPG", "minecraft_version": "1.21.11", "loader": "fabric"}]
        rows = profile_rows(profiles, "1.21.11", "fabric", "b")
        self.assertEqual({r.key for r in filter_rows(rows, "fabric rpg")}, {"a", "b"})
        self.assertEqual([r.key for r in rows if r.selected], ["b"])
        self.assertEqual(len({r.subtitle for r in filter_rows(rows, "fabric rpg")}), 2)

    def test_server_aliases_favorites_and_selection(self):
        public = [{"name": "Public", "address": "play.example.net", "version": "1.21.11", "online": True}]
        local = [{"name": "My server", "address": "PLAY.example.net:25565", "favorite": True}]
        rows = server_rows(local, public, "play.example.net")
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[1].selected)
        self.assertEqual(rows[1].title, "★ My server")
        self.assertIn("1.21.11", rows[1].subtitle)

    def test_selected_custom_server_is_preserved(self):
        rows = server_rows([], [], "custom.example.net:25566")
        self.assertEqual([r.key for r in rows if r.selected], ["custom.example.net:25566"])

    def test_only_implemented_loaders(self):
        self.assertEqual({r.key for r in loader_rows()}, {"vanilla", "fabric", "forge", "neoforge", "quilt"})

    def test_quick_profile_is_reused_and_default_unchanged(self):
        import profile_manager
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "profiles"
            with patch.object(profile_manager, "PROFILE_ROOT", root), \
                 patch.object(profile_manager, "PROFILE_INDEX", root / "profiles.json"):
                self.assertEqual(ensure_quick_profile("1.21.11", "fabric", "1.21.11", "fabric", 4), "")
                key = ensure_quick_profile("1.21.10", "vanilla", "1.21.11", "fabric", 4)
                self.assertEqual(key, ensure_quick_profile("1.21.10", "vanilla", "1.21.11", "fabric", 8))
                profiles = profile_manager.list_profiles()
                self.assertEqual(len(profiles), 1)
                self.assertEqual(profiles[0]["ram_gb"], 4)
                with self.assertRaises(ValueError):
                    ensure_quick_profile("../escape", "fabric", "1.21.11", "fabric", 4)
