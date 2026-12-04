import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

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
