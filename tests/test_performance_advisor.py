import unittest

from performance_advisor import recommend_performance_profile


GIB = 1024 ** 3


class PerformanceAdvisorTests(unittest.TestCase):
    def test_low_end_pc_gets_conservative_profile(self):
        result = recommend_performance_profile(4 * GIB, 3 * GIB, 2, GIB)
        self.assertEqual(result["profile"], "low")
        self.assertEqual(result["settings"]["render_distance"], 6)
        self.assertGreaterEqual(result["allocated_ram_mb"], 2048)

    def test_powerful_pc_gets_quality_profile(self):
        result = recommend_performance_profile(32 * GIB, 24 * GIB, 12, 8 * GIB)
        self.assertEqual(result["profile"], "quality")
        self.assertEqual(result["settings"]["render_distance"], 16)

    def test_midrange_pc_gets_balanced_profile(self):
        result = recommend_performance_profile(16 * GIB, 10 * GIB, 6, 4 * GIB)
        self.assertEqual(result["profile"], "balanced")

    def test_low_available_memory_returns_warning(self):
        result = recommend_performance_profile(8 * GIB, GIB, 4, 2 * GIB)
        self.assertEqual(result["allocated_ram_mb"], 0)
        self.assertTrue(result["warning"])

    def test_low_memory_mode_warns_without_blocking(self):
        result = recommend_performance_profile(8 * GIB, int(2.5 * GIB), 4)
        self.assertEqual(result['allocated_ram_mb'], 1536)
        self.assertTrue(result['warning'])

    def test_rejects_invalid_hardware(self):
        with self.assertRaises(ValueError):
            recommend_performance_profile(0, GIB, 4)

    def test_advisor_is_read_only(self):
        result = recommend_performance_profile(16 * GIB, 10 * GIB, 8)
        self.assertTrue(any("не изменяют" in note for note in result["notes"]))


    def test_fps_diagnostics_reports_log_symptoms_without_fake_fps(self):
        import tempfile
        from pathlib import Path
        from performance_advisor import diagnose_fps
        with tempfile.TemporaryDirectory() as temp:
            log_dir = Path(temp) / "logs"
            log_dir.mkdir()
            (log_dir / "latest.log").write_text(
                "java.lang.OutOfMemoryError\\nCan't keep up!\\nOpenGL warning",
                encoding="utf-8",
            )
            report = diagnose_fps(
                temp, total_ram_bytes=8 * GIB, available_ram_bytes=GIB,
                cpu_cores=4, cpu_percent=91,
            )
        self.assertIsNone(report["measured_fps"])
        self.assertTrue(report["log_signals"])
        codes = {item["code"] for item in report["findings"]}
        self.assertIn("low_available_ram", codes)
        self.assertIn("cpu_pressure", codes)
        self.assertIn("out_of_memory", codes)
        self.assertIn("server_tick_lag", codes)
        self.assertIn("opengl_error", codes)



if __name__ == "__main__":
    unittest.main()
