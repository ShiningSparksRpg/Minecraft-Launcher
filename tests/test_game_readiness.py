"""Regression checks for the next launcher readiness package."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import game_engine
import server_catalog
from runtime_install import ensure_runtime


class GameReadinessTests(unittest.TestCase):
    def test_existing_runtime_skips_full_game_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            metadata = root / "versions" / "1.21.11" / "1.21.11.json"
            metadata.parent.mkdir(parents=True)
            metadata.write_text(json.dumps({"javaVersion": {
                "component": "java-runtime-delta", "majorVersion": 21
            }}), encoding="utf-8")
            java = root / "java.exe"
            java.touch()
            lib = Mock()
            lib.runtime.get_executable_path.return_value = str(java)
            with patch("runtime_install.java_major", return_value=21):
                self.assertEqual(ensure_runtime("1.21.11", tmp, 21, {"setStatus": Mock()}, lib),
                                 (str(java.resolve()), 21))
            lib.install.install_minecraft_version.assert_not_called()
            lib.runtime.install_jvm_runtime.assert_not_called()

    def test_failed_version_scan_is_retried_without_directory_change(self):
        game_engine._INSTALLED_VERSION_CACHE.clear()
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "versions").mkdir()
            with patch.object(game_engine.mclib.utils, "get_installed_versions",
                              side_effect=[OSError("temporary failure"), [{"id": "1.21.11"}]]) as scan:
                self.assertEqual(game_engine._installed_version_id(tmp, "1.21.11", "vanilla"), "")
                self.assertEqual(game_engine._installed_version_id(tmp, "1.21.11", "vanilla"), "1.21.11")
                self.assertEqual(scan.call_count, 2)

    def test_invalid_server_port_does_not_change_favorites(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "favorites.json"
            with patch.object(server_catalog, "STORE", store):
                for address in ("example.org:0", "example.org:65536"):
                    with self.assertRaises(ValueError):
                        server_catalog.add_server("Test", address)
                self.assertFalse(store.exists())
                self.assertEqual(server_catalog.add_server("Test", "example.org:25565")["address"],
                                 "example.org:25565")


    def test_java_version_probe_rejects_nonzero_exit(self):
        import subprocess
        import java_runtime
        result = subprocess.CompletedProcess(["java", "-version"], 1, "", 'openjdk version "21.0.1"')
        with patch("java_runtime.subprocess.run", return_value=result):
            self.assertIsNone(java_runtime.java_major("java"))

    def test_address_validation(self):
        from server_version import parse_server_address
        self.assertEqual(parse_server_address("Play.Example.Net.:25565"), ("play.example.net", 25565))
        for address in ("-bad.example", "a..example", "example.net..", "example.net:0", "https://example.net"):
            with self.subTest(address=address), self.assertRaises(ValueError):
                parse_server_address(address)

    def test_insufficient_ram_stops_before_java_or_download(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            cb = {key: Mock() for key in ("setStatus", "setProgress", "setMax")}
            finish = Mock()
            with patch.object(game_engine, "GAME_DIR", tmp), \
                 patch.object(game_engine, "_resolve_profile", return_value=("1.21.11", "vanilla", tmp, 4, "")), \
                 patch("psutil.virtual_memory", return_value=SimpleNamespace(available=512*1024**2, total=4*1024**3)), \
                 patch.object(game_engine, "find_java") as find_java, \
                 patch.object(game_engine, "_install_game") as install_game:
                game_engine.run_minecraft({"active_nick": "Player"}, cb, finish)
            find_java.assert_not_called()
            install_game.assert_not_called()
            finish.assert_called_once()
            self.assertIn("Недостаточно свободной памяти", cb["setStatus"].call_args.args[0])

    def test_memory_pressure_after_preparation_blocks_launch(self):
        import sys
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            cb = {key: Mock() for key in ("setStatus", "setProgress", "setMax")}
            finish = Mock()
            enough = SimpleNamespace(available=8*1024**3, total=16*1024**3)
            low = SimpleNamespace(available=1024**3, total=16*1024**3)
            with patch.object(game_engine, "GAME_DIR", tmp), \
                 patch.object(game_engine, "_resolve_profile", return_value=("1.21.11", "vanilla", tmp, 4, "")), \
                 patch.object(game_engine, "find_java", return_value=(sys.executable, 21)), \
                 patch("java_runtime.java_major", return_value=21), \
                 patch.object(game_engine, "_installed_version_id", return_value="1.21.11"), \
                 patch("psutil.virtual_memory", side_effect=[enough, enough, low]), \
                 patch("microsoft_auth.get_valid_minecraft_credentials", return_value={}), \
                 patch.object(game_engine.mclib.command, "get_minecraft_command") as make_command:
                game_engine.run_minecraft({"active_nick": "Player"}, cb, finish)
            make_command.assert_not_called()
            finish.assert_called_once()
            self.assertIn("Недостаточно свободной памяти", cb["setStatus"].call_args.args[0])

    def test_launch_engine_real_child_process_and_confirmed_history(self):
        # Exercise process creation, output collection, exit status and history
        # without downloading Minecraft or requiring a licensed game account.
        import sys
        from types import SimpleNamespace
        from connection_history import load_connection_history
        with tempfile.TemporaryDirectory() as tmp:
            cb = {key: Mock() for key in ("setStatus", "setProgress", "setMax")}
            finish = Mock()
            command = [sys.executable, "-c", "print('[CHAT] Player joined the game')"]
            memory = SimpleNamespace(available=8*1024**3, total=16*1024**3)
            with patch.object(game_engine, "GAME_DIR", tmp), \
                 patch.object(game_engine, "_resolve_profile", return_value=("1.21.11", "vanilla", tmp, 4, "")), \
                 patch.object(game_engine, "find_java", return_value=(sys.executable, 21)), \
                 patch("java_runtime.java_major", return_value=21), \
                 patch.object(game_engine, "_installed_version_id", return_value="1.21.11"), \
                 patch("psutil.virtual_memory", return_value=memory), \
                 patch("microsoft_auth.get_valid_minecraft_credentials", return_value={}), \
                 patch.object(game_engine.mclib.command, "get_minecraft_command", return_value=command) as make_command:
                game_engine.run_minecraft({"active_nick": "Player", "selected_server_host": "play.example.net:25565"}, cb, finish)
            finish.assert_called_once()
            self.assertEqual(cb["setStatus"].call_args.args[0], "Готов к запуску")
            options = make_command.call_args.args[2]
            self.assertEqual(options["quickPlayMultiplayer"], "play.example.net:25565")
            self.assertIn("-Xmx4096M", options["jvmArguments"])
            self.assertIn("-Xms512M", options["jvmArguments"])
            log = Path(tmp) / "logs" / "sparky-launcher-latest.log"
            self.assertIn("Player joined the game", log.read_text(encoding="utf-8"))
            rows = load_connection_history(Path(tmp) / "connection_history.json")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["address"], "play.example.net:25565")
