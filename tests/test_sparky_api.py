import unittest
from unittest.mock import Mock
from sparky_api import validate_catalog_url, fetch_public_catalog

class FakeResponse:
    status_code = 200
    headers = {'Content-Type': 'application/json; charset=utf-8'}
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def raise_for_status(self): pass
    def iter_content(self, chunk_size):
        yield b'{"servers":[{"name":"Test","host":"example.org","port":25565,"online":true,"players_online":4}]}'

class CatalogTests(unittest.TestCase):
    def test_allow_official_https(self):
        self.assertEqual(validate_catalog_url('https://sparky-project.online/api/public/servers'), 'https://sparky-project.online/api/public/servers')
    def test_reject_other_hosts(self):
        for url in ['http://sparky-project.online/x', 'https://evil.com/x', 'https://sparky-project.online.evil.com/x', 'https://user:pass@sparky-project.online/x']:
            with self.subTest(url=url), self.assertRaises(ValueError): validate_catalog_url(url)
    def test_parse_catalog(self):
        session = Mock()
        session.get.return_value = FakeResponse()
        rows = fetch_public_catalog('https://sparky-project.online/api/servers', session)
        self.assertEqual(rows[0]['address'], 'example.org:25565')
        self.assertEqual(rows[0]['players_online'], 4)
        self.assertFalse(session.get.call_args.kwargs['allow_redirects'])

if __name__ == '__main__': unittest.main()
