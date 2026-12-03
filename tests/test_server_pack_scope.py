import tempfile, unittest
from pathlib import Path
from resourcepack_manager import activate_pack, is_official_server, PACK_NAME
class ScopeTests(unittest.TestCase):
    def test_address(self):
        host='example.org'
        for value in ('EXAMPLE.org:25565','example.org.'):
            self.assertTrue(is_official_server(value,host))
        for value in ('','example.org:25566','example.org.evil.net'):
            self.assertFalse(is_official_server(value,host))
    def test_disable(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/'options.txt'
            p.write_text('resourcePacks:["vanilla","file/custom.zip","file/'+PACK_NAME+'"]\n')
            activate_pack(root,False)
            self.assertNotIn(PACK_NAME,p.read_text())
            self.assertIn('custom.zip',p.read_text())
    def test_no_options(self):
        with tempfile.TemporaryDirectory() as root:
            activate_pack(root,False)
            self.assertFalse((Path(root)/'options.txt').exists())
