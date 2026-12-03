import unittest
from unittest.mock import patch
import preflight

class PreflightTests(unittest.TestCase):
    @patch('preflight.find_java', return_value=('', None))
    @patch('preflight.shutil.disk_usage')
    @patch('preflight.Path.mkdir')
    @patch('preflight.Path.write_text')
    @patch('preflight.Path.unlink')
    def test_returns_structured_warnings_without_crashing(self, unlink, write_text, mkdir, disk, java):
        disk.return_value.free = 2 * 1024**3
        result = preflight.run_preflight(21)
        self.assertIn('checks', result)
        self.assertIn('java', {item['key'] for item in result['checks']})
        self.assertGreaterEqual(result['warnings'], 1)
        self.assertFalse(result['ready'])

if __name__ == '__main__':
    unittest.main()
