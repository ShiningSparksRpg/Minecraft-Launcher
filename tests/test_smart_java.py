import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from runtime_install import ensure_runtime


class SmartJavaTests(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.lib = Mock()
        self.cb = {'setStatus': Mock()}
        self.java = self.root / 'java'
        self.java.touch()

    def metadata(self, major):
        p = self.root / 'versions' / 'test' / 'test.json'
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({
            'javaVersion': {
                'component': 'test-runtime',
                'majorVersion': major
            }
        }))

    def test_metadata_selection(self):
        for major in (8, 16, 17, 21, 25):
            with self.subTest(major=major):
                self.metadata(major)
                self.lib.runtime.get_executable_path.return_value = str(self.java)
                with patch('runtime_install.java_major', return_value=major):
                    path, actual = ensure_runtime(
                        'test', str(self.root), None,
                        self.cb, self.lib
                    )
                    self.assertEqual(actual, major)
                    self.assertEqual(path, str(self.java.resolve()))

    def test_missing_java_download(self):
        self.metadata(21)
        self.lib.runtime.get_executable_path.side_effect = [
            None, str(self.java)
        ]
        with patch('runtime_install.java_major', return_value=21):
            ensure_runtime(
                'test', str(self.root), None,
                self.cb, self.lib
            )
        self.lib.runtime.install_jvm_runtime.assert_called_once()

    def test_missing_after_install(self):
        self.metadata(21)
        self.lib.runtime.get_executable_path.return_value = None
        with self.assertRaises(RuntimeError):
            ensure_runtime(
                'test', str(self.root), None,
                self.cb, self.lib
            )

    def test_invalid_component(self):
        self.metadata(21)
        p = self.root / 'versions' / 'test' / 'test.json'
        p.write_text(json.dumps({
            'javaVersion': {
                'component': '../../invalid',
                'majorVersion': 21
            }
        }))
        with self.assertRaises(RuntimeError):
            ensure_runtime(
                'test', str(self.root), None,
                self.cb, self.lib
            )
        self.lib.runtime.install_jvm_runtime.assert_not_called()
