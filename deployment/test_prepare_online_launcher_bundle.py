from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile, ZipInfo

from prepare_online_launcher_bundle import FILES, build

class BundleTests(unittest.TestCase):
    def test_packs_only_known_files_with_checksums(self):
        with tempfile.TemporaryDirectory() as work:
            source, out = Path(work) / "qa.zip", Path(work) / "release.zip"
            with ZipFile(source, "w") as archive:
                for path in FILES:
                    archive.writestr(path, b"MZfixture")
            build(source, out)
            with ZipFile(out) as archive:
                self.assertEqual(set(archive.namelist()), set(FILES.values()) | {"release-meta.json", "SHA256SUMS"})
                for filename in FILES.values():
                    self.assertEqual(archive.read(filename), b"MZfixture")
                    self.assertIn(filename.encode(), archive.read("SHA256SUMS"))
            with self.assertRaises(ValueError):
                build(source, out)

    def test_refuses_unexpected_or_link_members(self):
        with tempfile.TemporaryDirectory() as work:
            source, out = Path(work) / "qa.zip", Path(work) / "release.zip"
            for extra in [True, False]:
                with ZipFile(source, "w") as archive:
                    for idx, path in enumerate(FILES):
                        entry = ZipInfo(path)
                        if not extra and idx == 0:
                            entry.create_system = 3
                            entry.external_attr = 0o120777 << 16
                        archive.writestr(entry, b"MZfixture")
                    if extra:
                        archive.writestr("../outside", b"fixture")
                with self.assertRaises(ValueError):
                    build(source, out)
                self.assertFalse(out.exists())

if __name__ == "__main__":
    unittest.main()
