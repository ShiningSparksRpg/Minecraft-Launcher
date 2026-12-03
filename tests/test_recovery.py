import unittest, tempfile, zipfile
from pathlib import Path
import profile_manager as pm
from unittest.mock import patch

class RecoveryTests(unittest.TestCase):
    def test_world_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'profiles'
            with patch.object(pm,'PROFILE_ROOT',root), patch.object(pm,'PROFILE_INDEX',root/'profiles.json'):
                p=pm.create_profile('World','1.21.11')
                world=Path(p['game_dir'])/'saves'/'world.dat'; world.parent.mkdir(); world.write_bytes(b'world')
                pm.delete_profile(p['id'])
                self.assertEqual(next((root/'_trash').rglob('world.dat')).read_bytes(),b'world')
    def test_unsafe_windows_paths(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ['.minecraft/CON.txt','.minecraft/file:stream','.minecraft/file.']:
                with self.subTest(name=name):
                    z=Path(d)/'bad.zip'
                    with zipfile.ZipFile(z,'w') as f:
                        f.writestr('sparky-profile.json','{}'); f.writestr(name,'bad')
                    with self.assertRaises(ValueError): pm.import_profile(str(z))
