import unittest
from memory_manager import InsufficientMemoryError, calculate_ram, memory_status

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
        self.assertEqual(actual, 8960)

    def test_low_free_memory_uses_safe_reserve(self):
        total = 8 * GIB
        available = int(4 * GIB)
        requested, actual = calculate_ram(4, available, total)
        self.assertEqual(requested, 4096)
        self.assertEqual(actual, 2432)

    def test_insufficient_memory_with_system_reserve(self):
        with self.assertRaises(RuntimeError):
            calculate_ram(4, int(2.4 * GIB), 16 * GIB)

    def test_diagnostic_reports_exact_shortfall(self):
        with self.assertRaises(InsufficientMemoryError) as caught:
            calculate_ram(4, 3 * GIB, 8 * GIB)
        err = caught.exception
        self.assertEqual(err.available_mib, 3072)
        self.assertEqual(err.reserve_mib, 1638)
        self.assertEqual(err.minimum_mib, 2048)
        self.assertEqual(err.shortfall_mib, 614)
        self.assertIn("614 МБ", str(err))

    def test_visible_memory_status_matches_guard(self):
        for available in (2, 3, 4, 8):
            status = memory_status(available * GIB, 8 * GIB)
            if status["shortfall_mib"]:
                with self.assertRaises(InsufficientMemoryError) as caught:
                    calculate_ram(4, available * GIB, 8 * GIB)
                self.assertEqual(status["shortfall_mib"], caught.exception.shortfall_mib)
            else:
                self.assertGreaterEqual(calculate_ram(4, available * GIB, 8 * GIB)[1], 2048)

    def test_exact_budget_boundary(self):
        reserve = int(8192 * 0.20)
        self.assertEqual(calculate_ram(4, (2048 + reserve) * 1024**2, 8 * GIB), (4096, 2048))


if __name__ == "__main__":
    unittest.main()
