import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from sparky_ui_install import MOD_FILENAME, install_client_mod, disable_client_mod


class SparkyUiInstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.game = self.root / "game"
        self.game.mkdir()
        self.source = self.root / "source.jar"
        self.make_jar("0.1.0")
        self.target = self.game / "mods" / MOD_FILENAME

    def make_jar(self, version, environment="client"):
        with zipfile.ZipFile(self.source,"w") as archive:
            archive.writestr("fabric.mod.json", json.dumps({
                "id":"sparky_ui","environment":environment,
                "version":version,"depends":{"minecraft":"1.21.11"}}))
        self.sha = hashlib.sha256(self.source.read_bytes()).hexdigest()

    def install(self, **kw):
        return install_client_mod(self.game,"1.21.11","fabric",self.source,self.sha,**kw)

    def test_install_disable_reinstall(self):
        self.assertEqual(self.install(),self.target)
        other = self.target.parent / "other.jar"
        other.write_bytes(b"other")
        disable_client_mod(self.game,self.sha)
        self.assertFalse(self.target.exists())
        self.assertEqual(other.read_bytes(),b"other")
        self.assertEqual(self.install().read_bytes(), self.source.read_bytes())

    def test_update_only_known_previous(self):
        self.install()
        old = self.sha
        previous = self.target.read_bytes()
        self.make_jar("0.2.0")
        with self.assertRaises(FileExistsError):
            self.install()
        self.install(previous_sha256=old)
        self.assertEqual(self.target.read_bytes(), self.source.read_bytes())
        self.assertEqual(self.target.with_name(MOD_FILENAME+"."+old+".bak").read_bytes(),previous)

    def test_reject_wrong_version_loader_and_digest(self):
        for version,loader,sha in (("1.21.10","fabric",self.sha),("1.21.11","vanilla",self.sha),("1.21.11","fabric","0"*64)):
            with self.assertRaises(ValueError):
                install_client_mod(self.game,version,loader,self.source,sha)
        self.assertFalse(self.target.exists())

    def test_reject_server_mod(self):
        self.make_jar("0.1.0","server")
        with self.assertRaises(ValueError):
            self.install()
        self.assertFalse(self.target.exists())
