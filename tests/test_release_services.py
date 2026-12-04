import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from release_services import stage_update, version_key
from update_manager import UpdateSecurityError


class ReleaseServicesTests(unittest.TestCase):
    def test_stage_only_newer_verified_release(self):
        release={"version":"1.0.22"}
        with tempfile.TemporaryDirectory() as d:
            with patch("release_services.fetch_signed",return_value=b"signed"), \
                 patch("release_services.verify_release_manifest",return_value=release), \
                 patch("release_services.download_verified_package",return_value=Path(d)/"update.exe") as download:
                result=stage_update("https://updates.example/release.json","trusted",{"updates.example"},"1.0.21",d)
                self.assertEqual(result,Path(d)/"update.exe")
                download.assert_called_once()

    def test_stage_does_not_download_same_or_older_version(self):
        for version in ("1.0.21","1.0.20"):
            with self.subTest(version=version), tempfile.TemporaryDirectory() as d:
                with patch("release_services.fetch_signed",return_value=b"signed"), \
                     patch("release_services.verify_release_manifest",return_value={"version":version}), \
                     patch("release_services.download_verified_package") as download:
                    self.assertIsNone(stage_update("https://updates.example/release.json","trusted",{"updates.example"},"1.0.21",d))
                    download.assert_not_called()

    def test_stage_requires_configured_key_and_trusted_https_host(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(UpdateSecurityError):
                stage_update("http://updates.example/release.json","",{"updates.example"},"1.0.21",d)

    def test_release_version_order(self):
        self.assertGreater(version_key("1.0.22"),version_key("1.0.21"))
        self.assertGreater(version_key("1.0.22"),version_key("1.0.22-rc2"))
        self.assertGreater(version_key("1.0.22-rc3"),version_key("1.0.22-rc2"))
        with self.assertRaises(ValueError):
            version_key("../bad")


if __name__ == "__main__":
    unittest.main()
