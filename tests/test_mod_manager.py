import json
import tempfile
import unittest
import zipfile
import hashlib
from pathlib import Path
from unittest.mock import patch
from mod_manager import ModManagerError, audit_mods, inspect_mod_package, install_mod, remove_mod


class ModManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.game = self.root / "game"
        self.game.mkdir()
        (self.game / "mods").mkdir()
        self.source = self.root / "sample.jar"

    def make_mod(self, path=None, loader="fabric", metadata=None):
        path = path or self.source
        marker = {"fabric": "fabric.mod.json", "quilt": "quilt.mod.json",
                  "forge": "META-INF/mods.toml", "neoforge": "META-INF/neoforge.mods.toml"}[loader]
        with zipfile.ZipFile(path, "w") as archive:
            if loader in ("fabric", "quilt"):
                archive.writestr(marker, json.dumps(metadata or {"id": "sample", "depends": {"minecraft": "*"}}))
            else:
                archive.writestr(marker, "modLoader=javafml")
        return path

    def test_inspect_valid_fabric_jar(self):
        self.make_mod()
        info = inspect_mod_package(self.source, "fabric")
        self.assertEqual(info["mod_id"], "sample")
        self.assertEqual(len(info["sha256"]), 64)

    def test_reject_wrong_loader(self):
        self.make_mod(loader="forge")
        with self.assertRaises(ModManagerError): inspect_mod_package(self.source, "fabric")

    def test_install_and_remove(self):
        self.make_mod()
        result = install_mod(self.source, self.game, "fabric")
        installed = self.game / "mods" / "sample.jar"
        self.assertTrue(installed.is_file())
        self.assertEqual(result["sha256"], hashlib.sha256(installed.read_bytes()).hexdigest())
        self.assertTrue(remove_mod(self.game, "sample.jar"))
        self.assertFalse(installed.exists())
        self.assertFalse(remove_mod(self.game, "sample.jar"))

    def test_duplicate_install_requires_explicit_replace(self):
        self.make_mod()
        install_mod(self.source, self.game, "fabric")
        with self.assertRaises(FileExistsError): install_mod(self.source, self.game, "fabric")
        self.assertTrue((self.game / "mods" / "sample.jar").exists())

    def test_reject_corrupt_jar(self):
        self.source.write_bytes(b"not a zip")
        with self.assertRaises(ModManagerError): inspect_mod_package(self.source, "fabric")

    def test_audit_reports_missing_dependency(self):
        self.make_mod(path=self.game / "mods" / "sample.jar",
                       metadata={"id": "sample", "depends": {"minecraft": "*", "missing-lib": "*"}})
        report = audit_mods(self.game, "fabric")
        self.assertEqual(report["status"], "attention")
        self.assertTrue(any("missing-lib" in reason for _, reason in report["issues"]))

    def test_audit_reports_declared_mod_conflicts(self):
        self.make_mod(
            path=self.game / "mods" / "alpha.jar",
            metadata={"id": "alpha", "depends": {"minecraft": "*"}, "conflicts": {"beta": "*"}},
        )
        self.make_mod(
            path=self.game / "mods" / "beta.jar",
            metadata={"id": "beta", "depends": {"minecraft": "*"}},
        )
        report = audit_mods(self.game, "fabric")
        self.assertTrue(any("конфликтует" in reason.lower() and "beta" in reason
                            for _, reason in report["issues"]))

    def test_audit_reports_declared_breaks_relationships(self):
        self.make_mod(
            path=self.game / "mods" / "alpha.jar",
            metadata={"id": "alpha", "depends": {"minecraft": "*"}, "breaks": {"beta": ">=2.0.0"}},
        )
        self.make_mod(
            path=self.game / "mods" / "beta.jar",
            metadata={"id": "beta", "version": "1.0.0", "depends": {"minecraft": "*"}},
        )
        report = audit_mods(self.game, "fabric")
        self.assertTrue(any("не поддерживает" in reason.lower() and "beta" in reason
                            for _, reason in report["issues"]))

    def test_remove_rejects_path_traversal(self):
        with self.assertRaises(ModManagerError): remove_mod(self.game, "../important.jar")

    def test_remove_rejects_non_jar(self):
        with self.assertRaises(ModManagerError): remove_mod(self.game, "options.txt")

    def test_audit_cache_reuses_unchanged_mod_inventory(self):
        self.make_mod(path=self.game / "mods" / "sample.jar")
        import mod_manager
        mod_manager._AUDIT_CACHE.clear()
        with patch("mod_manager.inspect_mod_package", wraps=mod_manager.inspect_mod_package) as inspect:
            first = audit_mods(self.game, "fabric")
            second = audit_mods(self.game, "fabric")
        self.assertEqual(inspect.call_count, 1)
        self.assertEqual(first, second)

    def test_audit_cache_invalidates_when_mod_changes(self):
        self.make_mod(path=self.game / "mods" / "sample.jar")
        import mod_manager
        mod_manager._AUDIT_CACHE.clear()
        audit_mods(self.game, "fabric")
        path = self.game / "mods" / "sample.jar"
        self.make_mod(path=path, metadata={"id": "changed", "depends": {"minecraft": "*"}})
        report = audit_mods(self.game, "fabric")
        self.assertEqual(report["mods"][0]["mod_id"], "changed")


if __name__ == "__main__":
    unittest.main()
