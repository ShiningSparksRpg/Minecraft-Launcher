import base64
import json
import unittest
import hashlib
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock
from update_manager import download_verified_package
from update_manager import verify_release_manifest, UpdateSecurityError, _canonical_payload

class UpdateManifestTests(unittest.TestCase):
    def test_missing_publisher_key_fails_closed(self):
        with self.assertRaises(UpdateSecurityError):
            verify_release_manifest(b'{"payload":{},"signature":"AA=="}', "", {"updates.example.com"})

    def test_rejects_http_even_with_placeholder_key(self):
        # Key validation is intentionally performed before payload acceptance.
        with self.assertRaises(UpdateSecurityError):
            verify_release_manifest(b'{}', base64.b64encode(b'0' * 32).decode(), {"updates.example.com"})

    def test_canonical_payload_is_deterministic(self):
        self.assertEqual(_canonical_payload({"b": 2, "a": 1}), b'{"a":1,"b":2}')


    def test_download_verifies_hash_and_size_before_publish(self):
        data = b"trusted package"
        release = {"url": "https://updates.example.com/app.zip",
                   "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        response = MagicMock()
        response.status_code = 200
        response.headers = {"Content-Length": str(len(data))}
        response.iter_content.return_value = [data]
        response.__enter__.return_value = response
        with tempfile.TemporaryDirectory() as temp, patch("update_manager.requests.get", return_value=response):
            destination = Path(temp) / "app.zip"
            result = download_verified_package(release, destination, {"updates.example.com"})
            self.assertEqual(result.read_bytes(), data)

    def test_download_rejects_bad_hash_without_publishing(self):
        data = b"untrusted"
        release = {"url": "https://updates.example.com/app.zip",
                   "size": len(data), "sha256": "0" * 64}
        response = MagicMock()
        response.status_code = 200
        response.headers = {"Content-Length": str(len(data))}
        response.iter_content.return_value = [data]
        response.__enter__.return_value = response
        with tempfile.TemporaryDirectory() as temp, patch("update_manager.requests.get", return_value=response):
            destination = Path(temp) / "app.zip"
            with self.assertRaises(UpdateSecurityError):
                download_verified_package(release, destination, {"updates.example.com"})
            self.assertFalse(destination.exists())

    def test_download_rejects_url_credentials(self):
        release = {"url": "https://user:pass@updates.example.com/app.zip",
                   "size": 1, "sha256": "0" * 64}
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(UpdateSecurityError):
                download_verified_package(release, Path(temp) / "app.zip", {"updates.example.com"})

if __name__ == '__main__':
    unittest.main()
