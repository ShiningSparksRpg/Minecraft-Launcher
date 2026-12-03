import unittest
from diagnostic_export import redact_text

class DiagnosticRedactionTests(unittest.TestCase):
    def test_redacts_tokens_and_home_path(self):
        value = redact_text('access_token=abc123 Bearer xyz.secret /home/test/game', '/home/test')
        self.assertNotIn('abc123', value)
        self.assertNotIn('xyz.secret', value)
        self.assertNotIn('/home/test', value)
        self.assertIn('[REDACTED]', value)

if __name__ == '__main__':
    unittest.main()
