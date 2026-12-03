import unittest
from unittest.mock import patch
import java_runtime

class JavaSelectionTests(unittest.TestCase):
    @patch('java_runtime.java_major', side_effect=[17, 21, 25])
    @patch('java_runtime.Path.is_file', return_value=True)
    @patch('java_runtime.java_candidates', return_value=['java17', 'java21', 'java25'])
    def test_exact_major(self, *_):
        self.assertEqual(java_runtime.find_java(21, 21), ('java21', 21))

    @patch('java_runtime.java_major', return_value=25)
    @patch('java_runtime.Path.is_file', return_value=True)
    @patch('java_runtime.java_candidates', return_value=['java25'])
    def test_incompatible_major(self, *_):
        self.assertEqual(java_runtime.find_java(21, 21), (None, None))

    @patch('java_runtime.java_major', return_value=25)
    @patch('java_runtime.Path.is_file', return_value=True)
    @patch('java_runtime.java_candidates', return_value=['java25'])
    def test_legacy_minimum_only(self, *_):
        self.assertEqual(java_runtime.find_java(21), ('java25', 25))
