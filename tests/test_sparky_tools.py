import hashlib
from pathlib import Path
import tempfile
import unittest
from sparky_tools import boost_plan, inspect_file

class SparkyToolsTests(unittest.TestCase):
    def test_boost(self):
        for memory,distance in [(2048,6),(2559,6),(2560,8),(5119,8),(5120,12)]:
            plan=boost_plan(memory)
            self.assertEqual(plan["render_distance"],distance)
            self.assertLessEqual(plan["simulation_distance"],distance)
    def test_repair(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            target=root/"client.jar"
            target.write_bytes(b"fixture")
            expected=hashlib.sha1(b"fixture").hexdigest()
            self.assertEqual(inspect_file(root,"client.jar",expected),"ok")
            self.assertEqual(inspect_file(root,"client.jar","0"*40),"corrupt")
            self.assertEqual(inspect_file(root,"missing.jar",expected),"missing")
            with self.assertRaises(ValueError):
                inspect_file(root,"../outside",expected)
            self.assertEqual(target.read_bytes(),b"fixture")

    def test_invalid_memory(self):
        for value in (True, -1, float("nan"), float("inf"), "4096", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                boost_plan(value)

    def test_manifest_audit_is_read_only(self):
        from sparky_tools import audit_manifest
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"ok.jar").write_bytes(b"fixture")
            (root/"bad.jar").write_bytes(b"changed")
            digest=hashlib.sha1(b"fixture").hexdigest()
            report=audit_manifest(root, {"ok.jar":digest,"bad.jar":digest,
                "missing.jar":digest,"../outside.jar":digest,"invalid.jar":"bad-hash"})
            self.assertEqual(report["ok"],["ok.jar"])
            self.assertEqual(report["corrupt"],["bad.jar"])
            self.assertEqual(report["missing"],["missing.jar"])
            self.assertEqual(report["invalid"],["../outside.jar","invalid.jar"])
            self.assertEqual((root/"bad.jar").read_bytes(),b"changed")
            self.assertFalse((root/"missing.jar").exists())

if __name__=="__main__":
    unittest.main()
