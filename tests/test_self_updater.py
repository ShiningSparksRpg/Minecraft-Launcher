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
        self.assertIn("/DIR=\"\' + $installDir + \'\"", script)
        self.assertIn("Start-Process -FilePath $executable", script)

    def test_handoff_script_records_start_failure_and_success(self):
        script = build_installer_handoff_script(
            Path("C:/Temp/SparkyLauncherUpdates/Setup.exe"),
            Path("C:/Program Files/Sparky Launcher/SparkyLauncher.exe"),
            Path("C:/Program Files/Sparky Launcher"),
            1234,
        )
        self.assertIn("$success = $false", script)
        self.assertIn("Helper started:", script)
        self.assertIn("Installer completed successfully:", script)
        self.assertIn("Downloaded installer is missing", script)
        self.assertIn("Launcher installation directory is missing", script)
        self.assertIn("SparkyLauncher.exe is missing", script)
        self.assertIn("Update failed:", script)
        self.assertIn("Helper finished. Success=", script)
        self.assertIn("Launcher restarted:", script)
        self.assertIn("Launcher restart failed", script)
        self.assertIn("Launcher executable not found; restart skipped:", script)

    def test_handoff_uses_explicit_powershell_path_and_persistent_log(self):
        source = Path(__file__).resolve().parents[1] / "self_updater.py"
        code = source.read_text(encoding="utf-8")
        self.assertIn('shutil.which("powershell.exe")', code)
        self.assertIn('log_path = folder / "update.log"', code)
        self.assertIn("stdin=subprocess.DEVNULL, stdout=log_stream,", code)
        self.assertIn("stderr=subprocess.STDOUT", code)
        self.assertIn("HANDOFF ERROR:", code)
    def test_handoff_uses_valid_python_newline_literals(self):
        source = Path(__file__).resolve().parents[1] / "self_updater.py"
        code = source.read_text(encoding="utf-8")
        self.assertIn(r'newline="\n"', code)
        self.assertNotIn(r'newline="\\n"', code)
        self.assertIn(r'line = f"[{time.strftime', code)
        self.assertNotIn(r'message}\\n"', code)

    def test_handoff_has_persistent_diagnostics_and_hidden_process_start(self):
        source = Path(__file__).resolve().parents[1] / "self_updater.py"
        code = source.read_text(encoding="utf-8")
        self.assertIn('persistent = Path(local_app_data) / "SparkyLauncher" / "logs" / "update-handoff.log"', code)
        self.assertIn('write_log("Python handoff entered")', code)
        self.assertIn('write_log(f"PowerShell helper started; pid={process.pid}")', code)
        self.assertIn("subprocess.STARTF_USESHOWWINDOW", code)

    def test_handoff_writes_real_newlines_for_powershell_script_and_log(self):
        source = Path(__file__).resolve().parents[1] / "self_updater.py"
        code = source.read_text(encoding="utf-8")
        self.assertIn(r'newline="\n"', code)
        self.assertNotIn(r'newline="\\n"', code)
        self.assertIn(r'log_stream.write("PowerShell output follows\n")', code)
        self.assertNotIn(r'log_stream.write("PowerShell output follows\\n")', code)

    def test_update_check_reports_success_and_failure_to_user(self):
        source = Path(__file__).resolve().parents[1] / "main.py"
        code = source.read_text(encoding="utf-8")
        self.assertIn("Не удалось проверить обновления", code)
        self.assertIn("Проверка обновлений завершена", code)
        self.assertIn("update-check.log", code)
        self.assertNotIn(r'\\n\\n', code)

    def test_download_uses_verified_package_primitive_and_versioned_path(self):
        from unittest.mock import patch
        from self_updater import download_launcher_installer
        release = {"version": "1.2.3", "url": "https://sparky-monitoring.ru/launcher/releases/1.2.3/setup.exe",
                   "size": 10, "sha256": "a" * 64}
        with patch("self_updater.download_verified_package", side_effect=lambda r, p, h: Path(p)) as download:
            result = download_launcher_installer(release, {"sparky-monitoring.ru"})
        self.assertEqual(result.name, "SparkyLauncher-Setup-1.2.3.exe")
        self.assertEqual(download.call_args.args[2], {"sparky-monitoring.ru"})

    def test_download_rejects_path_injection_in_version(self):
        from self_updater import download_launcher_installer
        with self.assertRaises(ValueError):
            download_launcher_installer({"version": "../evil"}, {"sparky-monitoring.ru"})

    def test_handoff_rejects_non_windows_execution(self):
        from unittest.mock import patch
        from self_updater import hand_off_to_installer
        with patch("self_updater.os.name", "posix"):
            with self.assertRaises(OSError):
                hand_off_to_installer("setup.exe", "launcher.exe", ".")

    def test_handoff_rejects_invalid_process_id(self):
        for pid in (0, -1, True, "123"):
            with self.subTest(pid=pid), self.assertRaises(ValueError):
                build_installer_handoff_script("setup.exe", "SparkyLauncher.exe", ".", pid)


    def test_handoff_script_signals_ready_and_resets_pyinstaller_environment(self):
        script = build_installer_handoff_script(
            Path("C:/Temp/Setup.exe"), Path("C:/Program Files/Sparky Launcher/SparkyLauncher.exe"),
            Path("C:/Program Files/Sparky Launcher"), 1234,
            ready_marker=Path("C:/Temp/helper.ready"),
        )
        self.assertIn("Set-Content -LiteralPath $readyMarker", script)
        self.assertIn("$env:PYINSTALLER_RESET_ENVIRONMENT = '1'", script)
        self.assertIn("Get-ChildItem Env:_PYI_*", script)
        self.assertIn("update-powershell.log", script)

    def test_handoff_test_mode_skips_installer_and_relaunch(self):
        script = build_installer_handoff_script(
            Path("C:/Temp/Setup.exe"), Path("C:/Temp/SparkyLauncher.exe"),
            Path("C:/Temp"), 1234, ready_marker=Path("C:/Temp/ready.flag"), test_mode=True,
        )
        self.assertIn("$testMode = $true", script)
        self.assertIn("TEST MODE completed:", script)



    def test_handoff_script_signals_ready_and_resets_pyinstaller_environment(self):
        script = build_installer_handoff_script(
            Path("C:/Temp/Setup.exe"), Path("C:/Program Files/Sparky Launcher/SparkyLauncher.exe"),
            Path("C:/Program Files/Sparky Launcher"), 1234,
            ready_marker=Path("C:/Temp/helper.ready"),
        )
        self.assertIn("Set-Content -LiteralPath $readyMarker", script)
        self.assertIn("$env:PYINSTALLER_RESET_ENVIRONMENT = '1'", script)
        self.assertIn("Get-ChildItem Env:_PYI_*", script)
        self.assertIn("update-powershell.log", script)

    def test_handoff_test_mode_skips_installer_and_relaunch(self):
        script = build_installer_handoff_script(
            Path("C:/Temp/Setup.exe"), Path("C:/Temp/SparkyLauncher.exe"),
            Path("C:/Temp"), 1234, ready_marker=Path("C:/Temp/ready.flag"), test_mode=True,
        )
        self.assertIn("$testMode = $true", script)
        self.assertIn("TEST MODE completed:", script)



    def test_handoff_script_signals_ready_and_resets_pyinstaller_environment(self):
        script = build_installer_handoff_script(
            Path("C:/Temp/Setup.exe"), Path("C:/Program Files/Sparky Launcher/SparkyLauncher.exe"),
            Path("C:/Program Files/Sparky Launcher"), 1234,
            ready_marker=Path("C:/Temp/helper.ready"),
        )
        self.assertIn("Set-Content -LiteralPath $readyMarker", script)
        self.assertIn("$env:PYINSTALLER_RESET_ENVIRONMENT = '1'", script)
        self.assertIn("Get-ChildItem Env:_PYI_*", script)
        self.assertIn("update-powershell.log", script)

    def test_handoff_test_mode_skips_installer_and_relaunch(self):
        script = build_installer_handoff_script(
            Path("C:/Temp/Setup.exe"), Path("C:/Temp/SparkyLauncher.exe"),
            Path("C:/Temp"), 1234, ready_marker=Path("C:/Temp/ready.flag"), test_mode=True,
        )
        self.assertIn("$testMode = $true", script)
        self.assertIn("TEST MODE completed:", script)

if __name__ == "__main__":
    unittest.main()
