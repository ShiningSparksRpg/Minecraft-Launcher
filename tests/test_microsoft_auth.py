import unittest
from unittest.mock import patch

import microsoft_auth


class MicrosoftAuthUnitTests(unittest.TestCase):
    def test_pkce_encoder_is_url_safe_without_padding(self):
        value = microsoft_auth._b64url(b'hello world')
        self.assertNotIn('=', value)
        self.assertNotIn('+', value)
        self.assertNotIn('/', value)

    def test_empty_client_id_is_rejected_before_browser_or_network(self):
        with patch('webbrowser.open') as browser:
            with self.assertRaises(ValueError):
                microsoft_auth.microsoft_login('')
            browser.assert_not_called()

    def test_xbox_response_without_user_hash_is_rejected(self):
        with patch.object(microsoft_auth, '_post_json', return_value={'Token': 'fake', 'DisplayClaims': {'xui': []}}):
            with self.assertRaisesRegex(RuntimeError, 'Xbox Live'):
                microsoft_auth._minecraft_exchange('fake-ms-token')


if __name__ == '__main__':
    unittest.main()
