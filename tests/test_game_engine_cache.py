import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import game_engine


class InstalledVersionCacheTests(unittest.TestCase):
    def setUp(self):
        game_engine._INSTALLED_VERSION_CACHE.clear()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.game = Path(self.temp.name) / "game"
        (self.game / "versions").mkdir(parents=True)

    def test_reuses_installed_version_scan_when_inventory_is_unchanged(self):
        installed = [{"id": "fabric-loader-0.16.0-1.21.1"}]
        with patch.object(game_engine.mclib.utils, "get_installed_versions", return_value=installed) as scan:
            first = game_engine._installed_version_id(str(self.game), "1.21.1", "fabric")
            second = game_engine._installed_version_id(str(self.game), "1.21.1", "fabric")
        self.assertEqual(first, installed[0]["id"])
        self.assertEqual(second, first)
        scan.assert_called_once()

    def test_invalidates_cache_when_versions_directory_changes(self):
        with patch.object(
            game_engine.mclib.utils, "get_installed_versions",
            side_effect=[
                [{"id": "1.21.1"}],
                [{"id": "fabric-loader-0.16.0-1.21.1"}],
            ],
        ) as scan:
            first = game_engine._installed_version_id(str(self.game), "1.21.1", "fabric")
            (self.game / "versions" / "new-version").mkdir()
            second = game_engine._installed_version_id(str(self.game), "1.21.1", "fabric")
        self.assertEqual(first, "")
        self.assertEqual(second, "fabric-loader-0.16.0-1.21.1")
        self.assertEqual(scan.call_count, 2)

    def test_cache_isolated_by_loader(self):
        installed = [{"id": "fabric-loader-0.16.0-1.21.1"}]
        with patch.object(game_engine.mclib.utils, "get_installed_versions", return_value=installed) as scan:
            fabric = game_engine._installed_version_id(str(self.game), "1.21.1", "fabric")
            vanilla = game_engine._installed_version_id(str(self.game), "1.21.1", "vanilla")
        self.assertTrue(fabric)
        self.assertEqual(vanilla, "")
        self.assertEqual(scan.call_count, 2)


if __name__ == "__main__":
    unittest.main()
