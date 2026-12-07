import base64
import hashlib
import json
from unittest import TestCase
from unittest.mock import Mock, call, patch

import requests
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from config import MODS_MANIFEST_URL, RELEASE_MANIFEST_URL, TRUSTED_DOWNLOAD_HOSTS
from deployment.verify_public_release import verify_once
from update_manager import UpdateSecurityError, _canonical_payload, check_for_updates

NEW = 'sparky-project.online'
OLD = 'sparky-monitoring.ru'


def response(status=200, data=b''):
    r = requests.Response()
    r.status_code = status
    r._content = data
    return r


class ReleaseDomainTransitionTests(TestCase):
    def setUp(self):
        self.private = Ed25519PrivateKey.generate()
        self.key = base64.b64encode(self.private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)).decode()

    def envelope(self, host, version='1.0.26', data=b'Sparky fixture'):
        payload = {'url': f'https://{host}/launcher/releases/{version}/SparkyLauncher-Setup-{version}.exe',
                   'version': version, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
        return payload, json.dumps({'payload': payload, 'signature': base64.b64encode(
            self.private.sign(_canonical_payload(payload))).decode()}).encode()

    def check(self):
        return check_for_updates(RELEASE_MANIFEST_URL, '1.0.25', self.key, TRUSTED_DOWNLOAD_HOSTS)

    def test_only_new_release_host(self):
        payload, raw = self.envelope(NEW)
        with patch('update_manager.requests.get', return_value=response(data=raw)) as get:
            self.assertEqual(self.check(), payload)
            get.assert_called_once_with(RELEASE_MANIFEST_URL, timeout=(10, 20),
                                        headers={'User-Agent': 'SparkyLauncher-Updater'}, allow_redirects=False)
        self.assertEqual(TRUSTED_DOWNLOAD_HOSTS, {NEW})
        self.assertEqual(RELEASE_MANIFEST_URL, 'https://' + NEW + '/launcher/manifests/release.json')
        self.assertEqual(MODS_MANIFEST_URL, 'https://' + NEW + '/launcher/manifests/mods.json')

    def test_no_fallback_to_old_host_or_redirects(self):
        _, old = self.envelope(OLD)
        for result, error in [(response(302), UpdateSecurityError), (response(data=old), UpdateSecurityError),
                              (requests.exceptions.ConnectionError(), requests.exceptions.ConnectionError)]:
            with self.subTest(result=result), patch('update_manager.requests.get', side_effect=[result]) as get:
                with self.assertRaises(error):
                    self.check()
                self.assertEqual(get.call_count, 1)

    def test_public_gate_checks_exact_host_and_installer_bytes(self):
        installer = b'Sparky fixture'
        for host in (NEW, OLD):
            payload, raw = self.envelope(host, data=installer)
            page = b'Sparky Launcher ' + payload['url'].encode()
            with patch('deployment.verify_public_release.fetch', side_effect=[page, raw, installer]) as get:
                result = verify_once('1.0.26', self.key, host)
                self.assertEqual(result['installer'], payload['url'])
                self.assertEqual(get.call_args_list[-1], call(payload['url'], timeout=90, host=host))
        _, old = self.envelope(OLD)
        with patch('deployment.verify_public_release.fetch', side_effect=[b'Sparky Launcher', old]) as get:
            with self.assertRaisesRegex(RuntimeError, 'first-party versioned URL'):
                verify_once('1.0.26', self.key, NEW)
            self.assertEqual(get.call_count, 2)

