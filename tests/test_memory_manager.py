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


    def test_keeps_twenty_percent_system_memory_free(self):
        total = 16 * GIB
        available = 12 * GIB
        requested, actual = calculate_ram(10, available, total)
        self.assertEqual(requested, 10240)
        self.assertEqual(actual, 8192)

    def test_low_free_memory_uses_safe_reserve(self):
        total = 8 * GIB
        available = int(3.5 * GIB)
        requested, actual = calculate_ram(4, available, total)
        self.assertEqual(requested, 4096)
        self.assertEqual(actual, 2816)

    def test_insufficient_memory_with_system_reserve(self):
        with self.assertRaises(RuntimeError):
            calculate_ram(4, int(2.4 * GIB), 16 * GIB)

if __name__ == "__main__":
    unittest.main()
