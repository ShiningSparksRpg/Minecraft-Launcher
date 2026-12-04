import unittest
from unittest.mock import patch
from platform_support import platform_id, architecture_id, supports_windows_updater


class PlatformTests(unittest.TestCase):

    def test_windows(self):
        with patch("sys.platform", "win32"):
            self.assertEqual(platform_id(), "windows")

    def test_macos(self):
        with patch("sys.platform", "darwin"):
            self.assertEqual(platform_id(), "macos")

    def test_linux(self):
        with patch("sys.platform", "linux"):
            self.assertEqual(platform_id(), "linux")

    def test_x64(self):
        with patch("platform.machine", return_value="AMD64"):
            self.assertEqual(architecture_id(), "x64")

    def test_arm64(self):
        with patch("platform.machine", return_value="aarch64"):
            self.assertEqual(architecture_id(), "arm64")


    def test_mobile_platforms(self):
        for system in ("android", "ios"):
            with self.subTest(system=system), patch("sys.platform", system):
                self.assertEqual(platform_id(), system)
                self.assertFalse(supports_windows_updater())

    def test_only_windows_can_use_exe_updates(self):
        for system in ("win32", "darwin", "linux"):
            with self.subTest(system=system), patch("sys.platform", system):
                self.assertEqual(supports_windows_updater(), system == "win32")
