import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from PIL import Image
import ice_pack as p

class IcePackTests(unittest.TestCase):
    def test_archive(self):
        data=p.build_pack()
        self.assertEqual(data,p.build_pack())
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()),set(p.pack_entries()))
            meta=json.loads(z.read("pack.mcmeta"))["pack"]
            self.assertEqual(meta["description"],"Sparky resurspack")
            self.assertEqual(p.PACK_NAME,"Sparky resurspack.zip")
            self.assertEqual(meta["min_format"],[75,0])
            self.assertEqual(meta["max_format"],[75,0])
            for name in p.BUTTON_STATES:
                with Image.open(io.BytesIO(z.read(p.WIDGET_ROOT+name))) as im:
                    self.assertEqual(im.size,(200,20));self.assertEqual(im.mode,"RGBA")
    def test_install_is_opt_in_and_preserves_everything(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); opts=root/"options.txt";opts.write_bytes(b"resourcePacks:[\"vanilla\",\"file/custom.zip\"]\n")
            jar=root/"client.jar";jar.write_bytes(b"untouched")
            target=p.install_pack(root,"1.21.11")
            self.assertEqual(target,p.install_pack(root,"1.21.11"))
            self.assertEqual(opts.read_bytes(),b"resourcePacks:[\"vanilla\",\"file/custom.zip\"]\n")
            self.assertEqual(jar.read_bytes(),b"untouched")
            target.write_bytes(b"user customized")
            with self.assertRaises(FileExistsError):p.install_pack(root,"1.21.11")
            self.assertEqual(target.read_bytes(),b"user customized")
    def test_wrong_version(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):p.install_pack(d,"1.20.1")
            self.assertFalse((Path(d)/"resourcepacks").exists())

if __name__=="__main__":unittest.main()
