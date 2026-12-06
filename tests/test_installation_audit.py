import json
import tempfile
import unittest
from pathlib import Path
from installation_audit import audit_installation


class InstallationAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.version = "1.21.11"
        self.directory = self.root / "versions" / self.version
        self.directory.mkdir(parents=True)
        (self.directory / (self.version + ".jar")).write_bytes(b"jar")

    def write_metadata(self, data):
        (self.directory / (self.version + ".json")).write_text(json.dumps(data), encoding="utf-8")

    def test_valid_installation(self):
        self.write_metadata({"libraries": []})
        self.assertEqual(audit_installation(self.root, self.version), [])

    def test_missing_jar(self):
        (self.directory / (self.version + ".jar")).unlink()
        self.write_metadata({"libraries": []})
        self.assertIn("Отсутствует основной JAR-файл версии", audit_installation(self.root, self.version))

    def test_missing_library(self):
        self.write_metadata({"libraries": [{"downloads": {"artifact": {"path": "org/example/lib/1/lib.jar"}}}]})
        self.assertEqual(audit_installation(self.root, self.version), ["Отсутствуют библиотеки: 1"])

    def test_corrupt_json(self):
        (self.directory / (self.version + ".json")).write_text("{bad", encoding="utf-8")
        self.assertIn("повреждён", audit_installation(self.root, self.version)[0])

    def test_rejects_traversal(self):
        with self.assertRaises(ValueError):
            audit_installation(self.root, "../outside")

    def test_rejects_library_path_escape(self):
        self.write_metadata({"libraries": [{"downloads": {"artifact": {"path": "../../outside.jar"}}}]})
        self.assertIn("небезопасный путь", audit_installation(self.root, self.version)[0])

    def test_rejects_version_metadata_symlink_escape(self):
        external = tempfile.TemporaryDirectory()
        self.addCleanup(external.cleanup)
        outside = Path(external.name) / "outside.json"
        outside.write_text(json.dumps({"libraries": []}), encoding="utf-8")
        metadata = self.directory / (self.version + ".json")
        try:
            metadata.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        self.assertIn("Небезопасный путь", audit_installation(self.root, self.version)[0])

    def test_rejects_linked_library_root(self):
        external = tempfile.TemporaryDirectory()
        self.addCleanup(external.cleanup)
        outside = Path(external.name)
        (outside / "test.jar").write_bytes(b"external")
        try:
            (self.root / "libraries").symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        self.write_metadata({"libraries": [{"downloads": {"artifact": {"path": "test.jar"}}}]})
        self.assertIn("небезопасный путь", audit_installation(self.root, self.version)[0])

    def test_rejects_intermediate_library_link_even_inside_profile(self):
        real = self.root / "other"
        real.mkdir()
        (real / "test.jar").write_bytes(b"data")
        libraries = self.root / "libraries"
        libraries.mkdir()
        try:
            (libraries / "redirect").symlink_to(real, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlinks unavailable")
        self.write_metadata({"libraries": [{"downloads": {"artifact": {"path": "redirect/test.jar"}}}]})
        self.assertIn("небезопасный путь", audit_installation(self.root, self.version)[0])

    def test_reparse_version_folder_is_rejected(self):
        from unittest.mock import patch
        self.write_metadata({"libraries": []})
        folder = self.directory.resolve()
        with patch("installation_audit._is_reparse", side_effect=lambda path: path == folder):
            self.assertIn("Небезопасный путь", audit_installation(self.root, self.version)[0])

    def test_inherited_version_without_own_jar(self):
        self.write_metadata({"libraries": []})
        child = self.root / "versions" / "fabric-test"
        child.mkdir()
        (child / "fabric-test.json").write_text(json.dumps({"inheritsFrom": self.version}), encoding="utf-8")
        self.assertEqual(audit_installation(self.root, "fabric-test"), [])

    def test_cycle(self):
        self.write_metadata({"inheritsFrom": self.version})
        self.assertTrue(any("наследование" in issue for issue in audit_installation(self.root, self.version)))

    def test_bad_checksum(self):
        path = self.root / "libraries" / "test.jar"
        path.parent.mkdir()
        path.write_bytes(b"wrong")
        self.write_metadata({"libraries": [{"downloads": {"artifact": {"path": "test.jar", "sha1": "0" * 40}}}]})
        self.assertTrue(any("Контрольная сумма" in issue for issue in audit_installation(self.root, self.version)))

    def test_conditional_library(self):
        self.write_metadata({"libraries": [{"rules": [{"action": "allow", "os": {"name": "osx"}}], "downloads": {"artifact": {"path": "missing.jar"}}}]})
        self.assertEqual(audit_installation(self.root, self.version), [])

    def test_invalid_parent_is_reported(self):
        for parent in (False, 0, [], "", None):
            with self.subTest(parent=parent):
                self.write_metadata({"inheritsFrom": parent})
                self.assertIn("Некорректная родительская версия", audit_installation(self.root, self.version))

    def test_malformed_checksums_are_reported(self):
        library = self.root / "libraries" / "test.jar"
        library.parent.mkdir()
        library.write_bytes(b"library")
        self.write_metadata({"downloads": {"client": {"sha1": "invalid"}}, "libraries": [{"downloads": {"artifact": {"path": "test.jar", "sha1": None}}}]})
        issues = audit_installation(self.root, self.version)
        self.assertIn("Некорректная контрольная сумма основного JAR-файла", issues)
        self.assertIn("Некорректная контрольная сумма библиотеки: test.jar", issues)

    def test_windows_style_unsafe_library_paths_on_every_platform(self):
        for relative in (r"C:\outside.jar", r"..\outside.jar", r"\outside.jar", "lib.jar:stream"):
            with self.subTest(relative=relative):
                self.write_metadata({"libraries": [{"downloads": {"artifact": {"path": relative}}}]})
                self.assertIn("Обнаружен небезопасный путь библиотеки", audit_installation(self.root, self.version))

    def test_deeply_nested_metadata_is_reported_without_crashing(self):
        metadata = self.directory / (self.version + ".json")
        metadata.write_text('{"libraries":' + '[' * 2000 + '0' + ']' * 2000 + '}', encoding="utf-8")
        self.assertEqual(audit_installation(self.root, self.version), ["JSON-файл версии повреждён или недоступен"])

    def test_depth_limit_is_independent_of_json_parser(self):
        from installation_audit import _validate_metadata_depth
        _validate_metadata_depth({"libraries": [], "extra": [None, {"ok": True}]})
        nested = {}
        for _ in range(65):
            nested = {"child": nested}
        with self.assertRaises(ValueError):
            _validate_metadata_depth(nested)

    def test_malformed_library_entries_are_not_silently_ignored(self):
        self.write_metadata({"libraries": [None, [], "not-an-object"]})
        self.assertIn("Некорректные записи библиотек: 3", audit_installation(self.root, self.version))

    def test_duplicate_metadata_keys_are_rejected(self):
        metadata = self.directory / (self.version + ".json")
        metadata.write_text('{"libraries": [], "libraries": []}', encoding="utf-8")
        self.assertEqual(audit_installation(self.root, self.version), ["JSON-файл версии повреждён или недоступен"])

    def test_malformed_download_artifacts_are_reported_but_name_only_is_valid(self):
        self.write_metadata({"libraries": [
            {"name": "example:legacy:1"},
            {"downloads": {"classifiers": {}}},
            {"downloads": None},
            {"downloads": {"artifact": []}},
            {"downloads": {"artifact": {"path": ""}}},
        ]})
        self.assertIn("Некорректные записи библиотек: 3", audit_installation(self.root, self.version))

    def test_declared_sizes_detect_truncated_client_and_library(self):
        library = self.root / "libraries" / "test.jar"
        library.parent.mkdir()
        library.write_bytes(b"abc")
        self.write_metadata({"downloads": {"client": {"size": 4}}, "libraries": [
            {"downloads": {"artifact": {"path": "test.jar", "size": 5}}}
        ]})
        issues = audit_installation(self.root, self.version)
        self.assertIn("Размер файла не совпадает: " + self.version + ".jar", issues)
        self.assertIn("Размер файла не совпадает: test.jar", issues)
        self.write_metadata({"downloads": {"client": {"size": 3}}, "libraries": [
            {"downloads": {"artifact": {"path": "test.jar", "size": 3}}}
        ]})
        self.assertEqual(audit_installation(self.root, self.version), [])
        self.write_metadata({"downloads": {"client": {"size": True}}})
        self.assertIn("Некорректный размер файла: " + self.version + ".jar", audit_installation(self.root, self.version))
