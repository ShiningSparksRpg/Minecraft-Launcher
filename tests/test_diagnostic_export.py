import unittest
from diagnostic_export import redact_text, export_support_bundle
import tempfile
import zipfile
from pathlib import Path

class DiagnosticRedactionTests(unittest.TestCase):
    def test_redacts_tokens_and_home_path(self):
        value = redact_text('access_token=abc123 Bearer xyz.secret /home/test/game', '/home/test')
        self.assertNotIn('abc123', value)
        self.assertNotIn('xyz.secret', value)
        self.assertNotIn('/home/test', value)
        self.assertIn('[REDACTED]', value)


    def test_redacts_account_identifiers(self):
        value = redact_text("client_id=abc123 xuid:98765 user_id=player42")
        self.assertNotIn("abc123", value)
        self.assertNotIn("98765", value)
        self.assertNotIn("player42", value)

    def test_exports_bounded_support_bundle(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            log = root / "latest.log"
            log.write_text("access_token=secret Bearer token123", encoding="utf-8")
            output = export_support_bundle(root / "support.zip", "diagnostics", [log], temp)
            with zipfile.ZipFile(output) as archive:
                names = archive.namelist()
                self.assertIn("support/diagnostics.txt", names)
                content = archive.read("support/log-1.txt").decode("utf-8")
                self.assertNotIn("secret", content)
                self.assertNotIn("token123", content)


    def test_skips_symlinked_log(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            outside = root / "outside.log"
            outside.write_text("access_token=secret", encoding="utf-8")
            link = root / "linked.log"
            try:
                link.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks unavailable")
            output = export_support_bundle(root / "bundle.zip", "report", [link])
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(archive.namelist(), ["support/diagnostics.txt", "support/README.txt"])

    def test_rejects_symlink_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "target.zip"
            target.write_bytes(b"keep")
            link = root / "link.zip"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks unavailable")
            with self.assertRaises(ValueError):
                export_support_bundle(link, "report")
            self.assertEqual(target.read_bytes(), b"keep")

if __name__ == '__main__':
    unittest.main()
