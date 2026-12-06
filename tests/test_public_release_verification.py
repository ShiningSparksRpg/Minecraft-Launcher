import base64
import hashlib
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from deployment.verify_public_release import verify_baseline, verify_once


class PublicReleaseVerificationTests(unittest.TestCase):
    def test_requires_matching_baseline_and_unused_target(self):
        baseline = {"version": "1.0.23", "sha256": "a" * 64}
        request = {"version": "1.0.24", "baseline": {
            "version": baseline["version"], "installer_sha256": baseline["sha256"],
        }}
        with patch("deployment.verify_public_release.verify_once", return_value=baseline) as verify:
            for status in (404, 403, 200):
                with self.subTest(status=status):
                    error = HTTPError("https://sparky-monitoring.ru", status, "", {}, None)
                    with patch("deployment.verify_public_release.fetch", return_value=b"installer",
                               side_effect=error if status != 200 else None) as fetch:
                        if status == 404:
                            self.assertEqual(verify_baseline(request, "key"), baseline)
                        elif status == 403:
                            with self.assertRaises(HTTPError):
                                verify_baseline(request, "key")
                        else:
                            with self.assertRaisesRegex(RuntimeError, "already exists"):
                                verify_baseline(request, "key")
                    fetch.assert_called_once_with(
                        "https://sparky-monitoring.ru/launcher/releases/1.0.24/SparkyLauncher-Setup-1.0.24.exe"
                    )
            verify.assert_called_with("1.0.23", "key")
            request["baseline"]["installer_sha256"] = "b" * 64
            with patch("deployment.verify_public_release.fetch") as fetch:
                with self.assertRaisesRegex(RuntimeError, "SHA-256"):
                    verify_baseline(request, "key")
                fetch.assert_not_called()

    def test_verifies_page_signed_manifest_and_exact_installer_bytes(self):
        private = Ed25519PrivateKey.generate()
        public = base64.b64encode(private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()
        installer = b"fake but hash-verified installer bytes"
        url = "https://sparky-monitoring.ru/launcher/releases/1.0.4/SparkyLauncher-Setup-1.0.4.exe"
        payload = {
            "version": "1.0.4",
            "url": url,
            "sha256": hashlib.sha256(installer).hexdigest(),
            "size": len(installer),
        }
        canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        envelope = json.dumps({
            "payload": payload,
            "signature": base64.b64encode(private.sign(canonical)).decode(),
        }).encode()
        page = b'<html><title>Sparky Launcher</title><a href="' + url.encode() + b'">Download</a></html>'
        with patch("deployment.verify_public_release.fetch", side_effect=[page, envelope, installer]) as fetch:
            result = verify_once("1.0.4", public)
        self.assertEqual(result["version"], "1.0.4")
        self.assertEqual(result["installer_bytes"], len(installer))
        self.assertEqual(fetch.call_count, 3)

    def test_rejects_page_without_brand(self):
        with patch("deployment.verify_public_release.fetch", return_value=b"<html>not our page</html>"):
            with self.assertRaisesRegex(RuntimeError, "brand"):
                verify_once("1.0.4", base64.b64encode(b"x" * 32).decode())

    def test_rejects_manifest_with_wrong_version(self):
        page = b"<html>Sparky Launcher</html>"
        payload = {"version": "1.0.3", "url": "https://sparky-monitoring.ru/launcher/releases/1.0.3/SparkyLauncher-Setup-1.0.3.exe",
                   "sha256": "a" * 64, "size": 1}
        envelope = json.dumps({"payload": payload, "signature": base64.b64encode(b"x" * 64).decode()}).encode()
        with patch("deployment.verify_public_release.fetch", side_effect=[page, envelope]):
            with self.assertRaises(Exception):
                verify_once("1.0.4", base64.b64encode(b"x" * 32).decode())


if __name__ == "__main__":
    unittest.main()
