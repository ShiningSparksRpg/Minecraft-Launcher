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
        self.assertEqual(actual, 3072)

    def test_insufficient_memory_with_system_reserve(self):
        with self.assertRaises(RuntimeError):
            calculate_ram(4, int(2.4 * GIB), 16 * GIB)

    def test_diagnostic_reports_exact_shortfall(self):
        with self.assertRaises(InsufficientMemoryError) as caught:
            calculate_ram(4, 2400 * 1024**2, 8 * GIB)
        err = caught.exception
        self.assertEqual(err.available_mib, 2400)
        self.assertEqual(err.reserve_mib, 1024)
        self.assertEqual(err.minimum_mib, 1536)
        self.assertEqual(err.shortfall_mib, 160)
        self.assertIn("160 МБ", str(err))

    def test_visible_memory_status_matches_guard(self):
        for available in (2, 2.5, 3, 4, 8):
            status = memory_status(available * GIB, 8 * GIB)
            if status["shortfall_mib"]:
                with self.assertRaises(InsufficientMemoryError) as caught:
                    calculate_ram(4, available * GIB, 8 * GIB)
                self.assertEqual(status["shortfall_mib"], caught.exception.shortfall_mib)
            else:
                self.assertGreaterEqual(calculate_ram(4, available * GIB, 8 * GIB)[1], 1536)

    def test_reported_laptop_memory_can_launch(self):
        for total in (int(7.7 * GIB), 8 * GIB):
            available = int(3.3 * GIB)
            self.assertEqual(calculate_ram(4, available, total), (4096, 2304))
            self.assertEqual(memory_status(available, total)['shortfall_mib'], 0)

    def test_reserve_grows_gradually(self):
        from memory_manager import memory_limits
        previous = 1024
        for total in range(8192, 16385):
            _, reserve = memory_limits(8 * GIB, total * 1024**2)
            self.assertGreaterEqual(reserve, previous)
            self.assertLessEqual(reserve - previous, 1)
            previous = reserve

    def test_launch_at_two_and_half_gib_available(self):
        for total in (4, 7.7, 8, 16, 32):
            available = int(2.5 * GIB)
            self.assertEqual(calculate_ram(4, available, int(total * GIB)), (4096, 1536))
            status = memory_status(available, int(total * GIB))
            self.assertEqual(status['shortfall_mib'], 0)
            self.assertTrue(status['low_memory_mode'])
            with self.assertRaises(InsufficientMemoryError):
                calculate_ram(4, available - 1024**2, int(total * GIB))

    def test_normal_heap_returns_when_memory_is_available(self):
        self.assertEqual(calculate_ram(4, 3 * GIB, 8 * GIB), (4096, 2048))
        self.assertFalse(memory_status(3 * GIB, 8 * GIB)['low_memory_mode'])

    def test_exact_budget_boundary(self):
        reserve = 1024
        self.assertEqual(calculate_ram(4, (1536 + reserve) * 1024**2, 8 * GIB), (4096, 1536))


    def test_invalid_available_telemetry_blocks_launch(self):
        for value in (None, True, float("nan"), float("inf"), -1, 10**1000):
            with self.subTest(value=type(value)):
                self.assertEqual(memory_status(value)["available_mib"], 0)
                with self.assertRaises(InsufficientMemoryError):
                    calculate_ram(4, value)

    def test_available_memory_is_capped_by_physical_total(self):
        self.assertEqual(memory_status(12 * GIB, 4 * GIB)["available_mib"], 4096)
        self.assertEqual(calculate_ram(8, 12 * GIB, 4 * GIB), (8192, 3072))

if __name__ == "__main__":
    unittest.main()
