import base64
import hashlib
import json
import unittest
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch, MagicMock
from update_manager import download_verified_package, apply_update_archive, check_for_updates, _version_key
from update_manager import verify_release_manifest, UpdateSecurityError, _canonical_payload


class UpdateManifestTests(unittest.TestCase):
    def test_missing_publisher_key_fails_closed(self):
        with self.assertRaises(UpdateSecurityError):
            verify_release_manifest(b'{"payload":{},"signature":"AA=="}', "", {"updates.example.com"})

    def test_rejects_http_even_with_placeholder_key(self):
        with self.assertRaises(UpdateSecurityError):
            verify_release_manifest(b'{}', base64.b64encode(b'0' * 32).decode(), {"updates.example.com"})

    def test_canonical_payload_is_deterministic(self):
        self.assertEqual(_canonical_payload({"b": 2, "a": 1}), b'{"a":1,"b":2}')

    def test_download_verifies_hash_and_size_before_publish(self):
        data = b"trusted package"
        release = {"url": "https://updates.example.com/app.zip", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        response = MagicMock(); response.status_code = 200
        response.headers = {"Content-Length": str(len(data))}
        response.iter_content.return_value = [data]; response.__enter__.return_value = response
        with tempfile.TemporaryDirectory() as temp, patch("update_manager.requests.get", return_value=response):
            destination = Path(temp) / "app.zip"
            self.assertEqual(download_verified_package(release, destination, {"updates.example.com"}).read_bytes(), data)

    def test_download_rejects_bad_hash_without_publishing(self):
        data = b"untrusted"
        release = {"url": "https://updates.example.com/app.zip", "size": len(data), "sha256": "0" * 64}
        response = MagicMock(); response.status_code = 200
        response.headers = {"Content-Length": str(len(data))}
        response.iter_content.return_value = [data]; response.__enter__.return_value = response
        with tempfile.TemporaryDirectory() as temp, patch("update_manager.requests.get", return_value=response):
            destination = Path(temp) / "app.zip"
            with self.assertRaises(UpdateSecurityError): download_verified_package(release, destination, {"updates.example.com"})
            self.assertFalse(destination.exists())

    def test_download_rejects_url_credentials(self):
        release = {"url": "https://user:pass@updates.example.com/app.zip", "size": 1, "sha256": "0" * 64}
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(UpdateSecurityError): download_verified_package(release, Path(temp) / "app.zip", {"updates.example.com"})

    def _package(self, folder, files):
        manifest = {"version": "1.2.3", "files": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}}
        path = Path(folder) / "update.zip"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("update-manifest.json", json.dumps(manifest))
            for name, data in files.items(): archive.writestr("files/" + name, data)
        data = path.read_bytes()
        return path, {"version": "1.2.3", "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}

    def test_apply_update_and_keep_backup(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "install"; root.mkdir()
            (root / "app.py").write_text("old", encoding="utf-8")
            package, release = self._package(temp, {"app.py": b"new", "assets/data.txt": b"asset"})
            result = apply_update_archive(package, root, release, confirmed=True)
            self.assertEqual((root / "app.py").read_bytes(), b"new")
            self.assertEqual((root / "assets/data.txt").read_bytes(), b"asset")
            self.assertEqual((Path(result["backup_dir"]) / "app.py").read_text(), "old")

    def test_apply_update_requires_confirmation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "install"; root.mkdir()
            package, release = self._package(temp, {"app.py": b"new"})
            with self.assertRaises(UpdateSecurityError): apply_update_archive(package, root, release)

    def test_apply_update_rejects_zip_slip_without_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "install"; root.mkdir()
            (root / "app.py").write_text("old", encoding="utf-8")
            package, release = self._package(temp, {"../outside.txt": b"evil"})
            with self.assertRaises((UpdateSecurityError, KeyError)): apply_update_archive(package, root, release, confirmed=True)
            self.assertEqual((root / "app.py").read_text(), "old")
            self.assertFalse((Path(temp) / "outside.txt").exists())

    def test_apply_update_rolls_back_if_replacement_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "install"; root.mkdir()
            (root / "app.py").write_text("old", encoding="utf-8")
            package, release = self._package(temp, {"app.py": b"new"})
            import update_manager
            original = update_manager.os.replace
            calls = {"count": 0}
            def fail_second(source, target):
                calls["count"] += 1
                if calls["count"] == 2: raise OSError("simulated locked executable")
                return original(source, target)
            with patch("update_manager.os.replace", side_effect=fail_second):
                with self.assertRaises(OSError): apply_update_archive(package, root, release, confirmed=True)
            self.assertEqual((root / "app.py").read_text(), "old")

    def test_apply_update_rejects_untrusted_archive_hash(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "install"; root.mkdir()
            package, release = self._package(temp, {"app.py": b"new"})
            release["sha256"] = "0" * 64
            with self.assertRaises(UpdateSecurityError): apply_update_archive(package, root, release, confirmed=True)
            self.assertFalse((root / "app.py").exists())


    def test_version_comparison(self):
        self.assertGreater(_version_key("1.2.0"), _version_key("1.1.9"))
        self.assertGreater(_version_key("1.2.0"), _version_key("1.2.0-beta"))
        with self.assertRaises(UpdateSecurityError):
            _version_key("../bad")

    def test_check_for_updates_rejects_untrusted_manifest_host(self):
        with self.assertRaises(UpdateSecurityError):
            check_for_updates("https://evil.example/manifest.json", "1.0.0", "key", {"sparky-monitoring.ru"})

    def test_check_for_updates_returns_only_newer_signed_release(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        private = Ed25519PrivateKey.generate()
        public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        payload = {"version": "1.1.0", "url": "https://sparky-monitoring.ru/launcher/update.zip",
                   "sha256": "a" * 64, "size": 12}
        signature = private.sign(_canonical_payload(payload))
        envelope = json.dumps({"payload": payload, "signature": base64.b64encode(signature).decode()}).encode()
        response = MagicMock()
        response.status_code = 200
        response.content = envelope
        response.raise_for_status.return_value = None
        with patch("update_manager.requests.get", return_value=response):
            release = check_for_updates("https://sparky-monitoring.ru/launcher/release.json",
                                        "1.0.0", base64.b64encode(public).decode(),
                                        {"sparky-monitoring.ru"})
        self.assertEqual(release["version"], "1.1.0")

    def test_check_for_updates_returns_none_for_current_version(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        private = Ed25519PrivateKey.generate()
        public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        payload = {"version": "1.0.0", "url": "https://sparky-monitoring.ru/launcher/update.zip",
                   "sha256": "a" * 64, "size": 12}
        signature = private.sign(_canonical_payload(payload))
        envelope = json.dumps({"payload": payload, "signature": base64.b64encode(signature).decode()}).encode()
        response = MagicMock()
        response.status_code = 200
        response.content = envelope
        response.raise_for_status.return_value = None
        with patch("update_manager.requests.get", return_value=response):
            release = check_for_updates("https://sparky-monitoring.ru/launcher/release.json",
                                        "1.0.0", base64.b64encode(public).decode(),
                                        {"sparky-monitoring.ru"})
        self.assertIsNone(release)


if __name__ == '__main__':
    unittest.main()
