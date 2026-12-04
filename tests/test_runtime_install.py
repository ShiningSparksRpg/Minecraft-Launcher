import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from runtime_install import ensure_runtime

class RuntimeInstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.meta = self.root/'versions'/'1.21.11'/'1.21.11.json'
        self.meta.parent.mkdir(parents=True)
        self.meta.write_text(json.dumps({'javaVersion': {'component':'java-runtime-delta','majorVersion':21}}))
        self.lib = Mock(); self.cb = {'setStatus':Mock()}
        self.java = self.root/'java.exe'; self.java.touch()
    @patch('runtime_install.java_major', return_value=21)
    def test_existing(self, _):
        self.lib.runtime.get_executable_path.return_value = str(self.java)
        self.assertEqual(ensure_runtime('1.21.11',str(self.root),21,self.cb,self.lib),(str(self.java.resolve()),21))
        self.lib.runtime.install_jvm_runtime.assert_not_called()
    @patch('runtime_install.java_major', return_value=21)
    def test_install(self, _):
        self.lib.runtime.get_executable_path.side_effect = [None,str(self.java)]
        ensure_runtime('1.21.11',str(self.root),21,self.cb,self.lib)
        self.lib.runtime.install_jvm_runtime.assert_called_once()
    def test_wrong_metadata(self):
        with self.assertRaises(RuntimeError):
            ensure_runtime('1.21.11',str(self.root),17,self.cb,self.lib)
        self.lib.runtime.install_jvm_runtime.assert_not_called()
    @patch('runtime_install.java_major', return_value=17)
    def test_wrong_runtime(self, _):
        self.lib.runtime.get_executable_path.return_value = str(self.java)
        with self.assertRaises(RuntimeError):
            ensure_runtime('1.21.11',str(self.root),21,self.cb,self.lib)
