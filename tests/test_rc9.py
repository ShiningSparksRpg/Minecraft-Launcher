import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import features, java_runtime, preflight

class RC9Tests(unittest.TestCase):
    def test_repair_selected_profile(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); default=root/'default'; active=root/'active'
            for p in (default,active):
                (p/'assets').mkdir(parents=True); (p/'assets'/'data').write_text('data')
                (p/'saves').mkdir(); (p/'saves'/'world').write_text('world')
            with patch.object(features,'GAME_DIR',str(default)):
                features.repair_client_files(str(active))
            self.assertTrue((default/'assets'/'data').exists())
            self.assertTrue((active/'saves'/'world').exists())
            self.assertFalse((active/'assets').exists())
            self.assertEqual(next((active/'repair-backups').rglob('data')).read_text(),'data')
    def test_java_diagnostic_exact(self):
        with patch.object(java_runtime,'java_candidates',return_value=['java25']), patch.object(java_runtime.Path,'is_file',return_value=True), patch.object(java_runtime,'java_major',return_value=25):
            self.assertFalse(java_runtime.inspect_java(21)['ok'])
    def test_preflight_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'.sparky-write-test'; p.write_text('keep')
            with patch.object(preflight,'GAME_DIR',d), patch.object(preflight,'find_java',return_value=(None,None)):
                preflight.run_preflight()
            self.assertEqual(p.read_text(),'keep')
    def test_shader_search_version(self):
        with patch.object(features.requests,'get') as get:
            get.return_value.json.return_value={'hits':[]}
            features.search_modrinth_shaders('test','1.20.1')
            self.assertIn('versions:1.20.1',get.call_args.kwargs['params']['facets'])
