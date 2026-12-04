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

if __name__=="__main__":
    unittest.main()
