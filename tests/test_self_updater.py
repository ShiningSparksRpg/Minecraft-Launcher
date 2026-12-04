import unittest
from pathlib import Path

from self_updater import build_installer_handoff_script, _ps_quote


class SelfUpdaterTests(unittest.TestCase):
    def test_powershell_quotes_apostrophes_in_paths(self):
        self.assertEqual(_ps_quote("C:/Users/O'Brien/Sparky"), "'C:/Users/O''Brien/Sparky'")

    def test_handoff_waits_for_current_launcher_then_installs_to_same_folder(self):
        script = build_installer_handoff_script(
            Path("C:/Program Files/Sparky Launcher/Setup.exe"),
            Path("C:/Program Files/Sparky Launcher/SparkyLauncher.exe"),
            Path("C:/Program Files/Sparky Launcher"),
            1234,
        )
        self.assertIn("$processIdToWait = 1234", script)
        self.assertIn("Get-Process -Id $processIdToWait", script)
        self.assertIn("Start-Sleep -Milliseconds 400", script)
        self.assertIn("/VERYSILENT", script)
        self.assertIn("/SUPPRESSMSGBOXES", script)
        self.assertIn("/DIR=", script)
        self.assertIn("Start-Process -FilePath $executable", script)

    def test_handoff_rejects_invalid_process_id(self):
        for pid in (0, -1, True, "123"):
            with self.subTest(pid=pid), self.assertRaises(ValueError):
                build_installer_handoff_script("setup.exe", "SparkyLauncher.exe", ".", pid)


if __name__ == "__main__":
    unittest.main()
