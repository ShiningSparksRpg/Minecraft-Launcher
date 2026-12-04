from pathlib import Path
import unittest


class ReleaseWorkflowContractTests(unittest.TestCase):
    def test_sftp_upload_targets_the_directory_watched_by_systemd(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "release-deploy.yml").read_text(encoding="utf-8")
        watcher = (Path(__file__).resolve().parents[1] / "deployment" / "sparky-launcher-deploy.path").read_text(encoding="utf-8")
        self.assertIn("PathExistsGlob=/var/lib/sparky-deploy/incoming/release-*.zip", watcher)
        self.assertIn('"/incoming/$archive.part"', workflow)
        self.assertIn('"/incoming/$archive"', workflow)
        self.assertNotIn('"$archive.part"', workflow)

    def test_release_archive_contains_the_vps_validator_bundle_and_signed_release_inputs(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "release-deploy.yml").read_text(encoding="utf-8")
        for item in ("SparkyLauncher.exe", "SparkyLauncher-Setup-$version.exe", "release-meta.json", "SHA256SUMS", "release.zip", "vps-setup.zip"):
            with self.subTest(item=item):
                self.assertIn(item, workflow)
        self.assertIn("Verify public launcher page, signed manifest and installer", workflow)


if __name__ == "__main__":
    unittest.main()
