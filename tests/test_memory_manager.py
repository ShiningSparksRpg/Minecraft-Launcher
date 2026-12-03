import unittest
from memory_manager import calculate_ram

GIB = 1024 ** 3

class MemoryTests(unittest.TestCase):

    def test_fractional_memory(self):
        requested, actual = calculate_ram(3, int(3.63 * GIB))
        self.assertEqual(requested, 3072)
        self.assertEqual(actual, 2688)

    def test_requested_memory(self):
        self.assertEqual(
            calculate_ram(3, 5 * GIB),
            (3072, 3072)
        )

    def test_low_memory(self):
        with self.assertRaises(RuntimeError):
            calculate_ram(3, 2 * GIB)

    def test_maximum_memory(self):
        self.assertEqual(
            calculate_ram(32, 64 * GIB),
            (16384, 16384)
        )

    def test_invalid_setting(self):
        self.assertEqual(
            calculate_ram(None, 8 * GIB),
            (4096, 4096)
        )

if __name__ == "__main__":
    unittest.main()
