import unittest, tempfile, json
from pathlib import Path
from release_services import version_key, sync_mods, fetch_signed
from update_manager import UpdateSecurityError
from features import apply_graphics_preset

class RC11Tests(unittest.TestCase):
    def test_versions(self):
        self.assertGreater(version_key('1.0.0'), version_key('1.0.0-rc11'))
        self.assertGreater(version_key('1.0.0-rc11'), version_key('1.0.0-rc9'))
    def test_invalid_version(self):
        with self.assertRaises(ValueError): version_key('../bad')
    def test_unconfigured_download(self):
        with self.assertRaises(UpdateSecurityError): fetch_signed('https://example.com', '', {'example.com'})
    def test_empty_mod_list(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(sync_mods(b'[]', '', set(), d, '1.21.11', 'fabric'), 0)
    def test_bad_mod_list(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(UpdateSecurityError): sync_mods(b'{}', '', set(), d, '1.21.11', 'fabric')
    def test_profile_graphics(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'options.txt'; p.write_text('foo:bar\nrenderDistance:12\n')
            apply_graphics_preset('fps', d)
            self.assertIn('foo:bar', p.read_text()); self.assertIn('renderDistance:6', p.read_text())
