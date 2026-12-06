import re
import unittest
from pathlib import Path

import config


class ReleaseMetadataTests(unittest.TestCase):
    def test_launcher_and_installer_versions_match(self):
        installer = (Path(__file__).resolve().parents[1] / "windows_installer.iss").read_text(encoding="utf-8")
        match = re.search(r'^\s*#define\s+MyAppVersion\s+"([^"]+)"', installer, re.MULTILINE)
        self.assertIsNotNone(match, "Inno Setup version macro is missing")
        self.assertEqual(config.APP_VERSION, "1.0.25")
        self.assertEqual(match.group(1), config.APP_VERSION)

    def test_game_target_is_pinned(self):
        self.assertEqual(config.GAME_VERSION, "1.21.11")


if __name__ == "__main__":
    unittest.main()
