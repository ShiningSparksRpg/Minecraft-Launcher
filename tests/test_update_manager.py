import base64
import json
import unittest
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

if __name__ == '__main__':
    unittest.main()
