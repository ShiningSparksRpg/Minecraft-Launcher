import hashlib
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from deployment import deploy_release
from deployment.deploy_release import parse_sums, safe_extract


class ReleaseBundleTests(unittest.TestCase):
    def make_archive(self, root, *, version="1.0.0", bad_path=False, bad_hash=False):
        installer = f"SparkyLauncher-Setup-{version}.exe"
        exe_data = b"launcher-binary"
        installer_data = b"installer-binary"
        sums = [
            f"{hashlib.sha256(exe_data).hexdigest()}  SparkyLauncher.exe",
            f"{'0' * 64 if bad_hash else hashlib.sha256(installer_data).hexdigest()}  {installer}",
        ]
        metadata = json.dumps({"version": version, "commit": "a" * 40}).encode()
        archive_path = root / "release.zip"
        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("../SparkyLauncher.exe" if bad_path else "SparkyLauncher.exe", exe_data)
            archive.writestr(installer, installer_data)
            archive.writestr("release-meta.json", metadata)
            archive.writestr("SHA256SUMS", "\n".join(sums) + "\n")
        return archive_path

    def test_parse_sums_requires_exact_file_set(self):
        digest = "a" * 64
        self.assertEqual(parse_sums(f"{digest}  launcher.exe\n", {"launcher.exe"}),
                         {"launcher.exe": digest})
        with self.assertRaises(ValueError):
            parse_sums(f"{digest}  launcher.exe\n", {"other.exe"})

    def test_valid_release_bundle_extracts_and_verifies(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = self.make_archive(root)
            staging = root / "stage"
            staging.mkdir()
            metadata, files = safe_extract(archive, staging)
            self.assertEqual(metadata["version"], "1.0.0")
            self.assertEqual(set(files), {"SparkyLauncher.exe", "SparkyLauncher-Setup-1.0.0.exe"})
            self.assertEqual(files["SparkyLauncher.exe"].read_bytes(), b"launcher-binary")

    def test_rejects_symlink_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = self.make_archive(root)
            link = root / "release-link.zip"
            link.symlink_to(archive)
            with self.assertRaises(ValueError):
                safe_extract(link, root / "stage")

    def test_published_version_directory_is_traversable_by_web_server(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            incoming = root / "incoming"
            processed = root / "processed"
            failed = root / "failed"
            releases = root / "web" / "releases"
            manifests = root / "web" / "manifests"
            for directory in (incoming, processed, failed, releases, manifests):
                directory.mkdir(parents=True, exist_ok=True)
            archive = self.make_archive(incoming)
            with (
                mock.patch.object(deploy_release, "verify_publisher_keys"),
                mock.patch.object(deploy_release, "PROCESSED", processed),
                mock.patch.object(deploy_release, "FAILED", failed),
                mock.patch.object(deploy_release, "WEBROOT", root / "web"),
                mock.patch.object(deploy_release, "RELEASES", releases),
                mock.patch.object(deploy_release, "MANIFESTS", manifests),
                mock.patch.object(deploy_release, "sign_manifest", return_value=b'{"test":true}\n'),
            ):
                deploy_release.process(archive)
            published = releases / "1.0.0"
            self.assertTrue(published.is_dir())
            self.assertTrue((published / "SparkyLauncher-Setup-1.0.0.exe").is_file())
            if os.name == "posix":
                self.assertEqual(published.stat().st_mode & 0o777, 0o755)
                self.assertEqual((published / "SparkyLauncher-Setup-1.0.0.exe").stat().st_mode & 0o777, 0o644)
            self.assertTrue((manifests / "release.json").is_file())
            page = (root / "web" / "index.html").read_text(encoding="utf-8")
            self.assertIn("Sparky Launcher", page)
            self.assertIn("/launcher/releases/1.0.0/SparkyLauncher-Setup-1.0.0.exe", page)
            self.assertIn("Выберите платформу", page)
            self.assertIn("Windows 10 / 11", page)
            self.assertIn("macOS", page)
            self.assertIn("Linux", page)
            self.assertIn("Android", page)
            self.assertIn("Скоро", page)
            self.assertNotIn("Ed25519", page)
            self.assertNotIn("SHA-256", page)
            self.assertNotIn("Ice Side News 2", page)

    def test_identical_release_retry_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            incoming = root / "incoming"
            processed = root / "processed"
            failed = root / "failed"
            webroot = root / "web"
            releases = webroot / "releases"
            manifests = webroot / "manifests"
            for directory in (incoming, processed, failed, releases, manifests):
                directory.mkdir(parents=True, exist_ok=True)
            archive = self.make_archive(incoming)
            with (
                mock.patch.object(deploy_release, "verify_publisher_keys"),
                mock.patch.object(deploy_release, "WEBROOT", webroot),
                mock.patch.object(deploy_release, "PROCESSED", processed),
                mock.patch.object(deploy_release, "FAILED", failed),
                mock.patch.object(deploy_release, "RELEASES", releases),
                mock.patch.object(deploy_release, "MANIFESTS", manifests),
                mock.patch.object(deploy_release, "sign_manifest", return_value=b'{"test":true}\\n'),
            ):
                deploy_release.process(archive)
                deploy_release.process(archive)
            self.assertTrue((releases / "1.0.0" / "SparkyLauncher-Setup-1.0.0.exe").is_file())
            self.assertTrue((manifests / "release.json").is_file())

    def test_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = self.make_archive(root, bad_path=True)
            with self.assertRaises(ValueError):
                safe_extract(archive, root / "stage")

    def test_rejects_checksum_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = self.make_archive(root, bad_hash=True)
            staging = root / "stage"
            staging.mkdir()
            with self.assertRaises(ValueError):
                safe_extract(archive, staging)

    def test_rejects_non_semver_version(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = self.make_archive(root, version="1.0.0/evil")
            with self.assertRaises(ValueError):
                safe_extract(archive, root / "stage")


if __name__ == "__main__":
    unittest.main()
