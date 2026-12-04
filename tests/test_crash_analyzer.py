import tempfile
import unittest
from pathlib import Path
from crash_analyzer import analyze_crash_text, analyze_latest_crash


class CrashAnalyzerTests(unittest.TestCase):
    def test_memory_error(self):
        self.assertEqual(analyze_crash_text("java.lang.OutOfMemoryError: Java heap space")[0]["category"], "memory")

    def test_java_version_error(self):
        self.assertEqual(analyze_crash_text("UnsupportedClassVersionError")[0]["category"], "java")

    def test_mod_conflict(self):
        self.assertEqual(analyze_crash_text("Mod resolution failed")[0]["category"], "mods")

    def test_graphics_error(self):
        self.assertEqual(analyze_crash_text("GLFW error: failed to create window")[0]["category"], "graphics")

    def test_mixin_failure(self):
        self.assertEqual(analyze_crash_text("Mixin apply failed")[0]["category"], "mixins")

    def test_missing_java_class(self):
        self.assertEqual(analyze_crash_text("java.lang.NoClassDefFoundError")[0]["category"], "dependencies")

    def test_shader_failure(self):
        self.assertEqual(analyze_crash_text("shader compilation failed")[0]["category"], "graphics")

    def test_config_parse_failure(self):
        self.assertEqual(analyze_crash_text("JsonParseException malformed JSON")[0]["category"], "config")

    def test_unknown_is_honest(self):
        self.assertEqual(analyze_crash_text("some unrelated stack trace")[0]["category"], "unknown")

    def test_rejects_non_text(self):
        with self.assertRaises(TypeError):
            analyze_crash_text(None)

    def test_latest_report_is_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "crash-reports"
            folder.mkdir()
            report = folder / "crash.txt"
            report.write_text("java.lang.OutOfMemoryError", encoding="utf-8")
            before = report.read_bytes()
            name, findings = analyze_latest_crash(temp)
            self.assertEqual(name, "crash.txt")
            self.assertEqual(findings[0]["category"], "memory")
            self.assertEqual(report.read_bytes(), before)
