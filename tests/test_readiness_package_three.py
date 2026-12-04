"""Regression coverage for Java metadata, archive budgets and server identity."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from runtime_install import read_java_spec
from mod_manager import inspect_mod_package, ModManagerError
from performance_advisor import diagnose_fps
import server_catalog


class ReadinessPackageThreeTests(unittest.TestCase):
    def test_java_metadata_overrides_fallback_without_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            metadata = Path(tmp) / "versions" / "1.21.11" / "1.21.11.json"
            metadata.parent.mkdir(parents=True)
            metadata.write_text(json.dumps({"javaVersion": {
                "component": "java-runtime-test", "majorVersion": 25
            }}), encoding="utf-8")
            self.assertEqual(read_java_spec("1.21.11", tmp), ("java-runtime-test", 25))
            with self.assertRaises(ValueError):
                read_java_spec("../escape", tmp)

    def test_equivalent_server_address_cannot_be_added_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(server_catalog, "STORE", Path(tmp) / "favorites.json"):
                server_catalog.add_server("Test", "play.example.net")
                with self.assertRaises(ValueError):
                    server_catalog.add_server("Duplicate", "PLAY.example.net.:25565")
                self.assertEqual(len(server_catalog.list_servers()), 1)

    def test_expansion_limit_checked_before_crc(self):
        with tempfile.TemporaryDirectory() as tmp:
            jar = Path(tmp) / "sample.jar"
            with zipfile.ZipFile(jar, "w") as archive:
                archive.writestr("fabric.mod.json", '{"id":"sample"}')
            with patch("mod_manager.MAX_EXPANDED_JAR_BYTES", 1), \
                 patch("mod_manager.zipfile.ZipFile.testzip") as crc:
                with self.assertRaises(ModManagerError):
                    inspect_mod_package(jar, "fabric")
                crc.assert_not_called()

    def test_large_log_tail_is_scanned(self):
        gib = 1024**3
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "logs"
            folder.mkdir()
            with (folder / "latest.log").open("wb") as stream:
                stream.seek(9 * 1024**2)
                stream.write(b"\nOutOfMemoryError\n")
            result = diagnose_fps(tmp, total_ram_bytes=8*gib, available_ram_bytes=4*gib,
                                  cpu_cores=4, cpu_percent=10)
            self.assertIn("out_of_memory", {item["code"] for item in result["log_signals"]})
            self.assertIsNone(result["measured_fps"])
