import unittest
from java_runtime import required_java_for_version


class JavaRequirementTests(unittest.TestCase):
    def test_release_boundaries(self):
        for version, major in [
            ("1.8.9", 8), ("1.16.5", 8), ("1.17", 16),
            ("1.17.1", 16), ("1.18", 17), ("1.20.4", 17),
            ("1.20.5", 21), ("1.21.11", 21),
        ]:
            with self.subTest(version=version):
                self.assertEqual(required_java_for_version(version), major)

    def test_invalid_versions(self):
        for version in ("", "latest", "1.20-1.21", None):
            with self.subTest(version=version):
                with self.assertRaises(ValueError):
                    required_java_for_version(version)
