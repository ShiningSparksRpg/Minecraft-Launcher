import json, tempfile, unittest
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from tools.publish import sign_file, public
from update_manager import verify_release_manifest, UpdateSecurityError
class PublisherTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'setup.exe'; p.write_bytes(b'test')
            k=Ed25519PrivateKey.generate()
            e=sign_file(k,p,'https://example.com/setup.exe','1.0.0-rc12')
            self.assertEqual(verify_release_manifest(json.dumps(e).encode(),public(k),{'example.com'})['size'],4)
            e['payload']['size']=5
            with self.assertRaises(UpdateSecurityError): verify_release_manifest(json.dumps(e).encode(),public(k),{'example.com'})
    def test_http_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'setup.exe'; p.write_bytes(b'test')
            with self.assertRaises(UpdateSecurityError): sign_file(Ed25519PrivateKey.generate(),p,'http://example.com/setup.exe','1.0.0')
