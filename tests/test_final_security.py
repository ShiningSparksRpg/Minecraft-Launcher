import base64
import hashlib
import json
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch, MagicMock
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from update_manager import (
    verify_release_manifest,
    download_verified_package,
    UpdateSecurityError,
    _canonical_payload,
)

class FinalSecurityTests(unittest.TestCase):

    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.pub = base64.b64encode(
            self.key.public_key().public_bytes_raw()
        ).decode()
        self.data = b"Sparky Launcher QA"
        self.hosts = {"example.com"}
        self.payload = {
            "version": "1.0.0-rc14",
            "url": "https://example.com/setup.exe",
            "sha256": hashlib.sha256(self.data).hexdigest(),
            "size": len(self.data),
        }

    def signed(self, payload):
        return json.dumps({
            "payload": payload,
            "signature": base64.b64encode(
                self.key.sign(_canonical_payload(payload))
            ).decode()
        }).encode()

    def test_valid(self):
        self.assertEqual(
            verify_release_manifest(
                self.signed(self.payload),
                self.pub,
                self.hosts
            ),
            self.payload
        )

    def test_invalid_descriptors(self):
        cases = [
            ("version", "../../setup"),
            ("version", ""),
            ("url", "http://example.com/setup.exe"),
            ("url", "https://untrusted.example/setup.exe"),
            ("sha256", "invalid"),
            ("size", True),
            ("size", 0),
            ("size", 701 * 1024 * 1024),
        ]

        for field, value in cases:
            with self.subTest(field=field, value=value):
                payload = dict(self.payload)
                payload[field] = value

                with self.assertRaises(UpdateSecurityError):
                    verify_release_manifest(
                        self.signed(payload),
                        self.pub,
                        self.hosts
                    )

    def test_tampering(self):
        envelope = json.loads(self.signed(self.payload))
        envelope["payload"]["size"] += 1

        with self.assertRaises(UpdateSecurityError):
            verify_release_manifest(
                json.dumps(envelope).encode(),
                self.pub,
                self.hosts
            )

    def test_download(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "setup.exe"

            response = MagicMock()
            response.status_code = 200
            response.headers = {}
            response.iter_content.return_value = [self.data]

            with patch("update_manager.requests.get") as get:
                get.return_value.__enter__.return_value = response

                download_verified_package(
                    self.payload, target, self.hosts
                )

                self.assertFalse(
                    get.call_args.kwargs["allow_redirects"]
                )

            self.assertEqual(target.read_bytes(), self.data)

    def test_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "setup.exe"
            target.write_bytes(b"original")

            response = MagicMock()
            response.status_code = 200
            response.headers = {}
            response.iter_content.return_value = [
                b"x" * len(self.data)
            ]

            with patch("update_manager.requests.get") as get:
                get.return_value.__enter__.return_value = response

                with self.assertRaises(UpdateSecurityError):
                    download_verified_package(
                        self.payload, target, self.hosts
                    )

            self.assertEqual(target.read_bytes(), b"original")
            self.assertEqual(list(Path(d).glob("*.part")), [])

if __name__ == "__main__":
    unittest.main()
