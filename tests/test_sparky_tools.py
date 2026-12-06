import hashlib
from pathlib import Path
import tempfile
import unittest
from sparky_tools import boost_plan, inspect_file

class SparkyToolsTests(unittest.TestCase):
    def test_boost(self):
        for memory,distance in [(2048,6),(2559,6),(2560,8),(5119,8),(5120,12)]:
            plan=boost_plan(memory)
            self.assertEqual(plan["render_distance"],distance)
            self.assertLessEqual(plan["simulation_distance"],distance)
    def test_repair(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            target=root/"client.jar"
            target.write_bytes(b"fixture")
            expected=hashlib.sha1(b"fixture").hexdigest()
            self.assertEqual(inspect_file(root,"client.jar",expected),"ok")
            self.assertEqual(inspect_file(root,"client.jar","0"*40),"corrupt")
            self.assertEqual(inspect_file(root,"missing.jar",expected),"missing")
            with self.assertRaises(ValueError):
                inspect_file(root,"../outside",expected)
            self.assertEqual(target.read_bytes(),b"fixture")

    def test_invalid_memory(self):
        for value in (True, -1, float("nan"), float("inf"), "4096", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                boost_plan(value)

    def test_extended_boost_reserves_system_memory(self):
        from sparky_tools import extended_boost_plan
        plan=extended_boost_plan(8192,16384,8)
        self.assertEqual(plan["recommended_ram_mib"],4608)
        self.assertEqual(plan["system_reserve_mib"],3276)
        self.assertEqual(plan["fps_limit"],60)
        self.assertEqual(plan["clouds"],"fast")
        self.assertIsNone(extended_boost_plan(1800,4096,4)["recommended_ram_mib"])

    def test_boost_recommendations_never_exceed_launch_budget(self):
        from memory_manager import calculate_ram, MIB
        from sparky_tools import extended_boost_plan
        for total in (4096, 8192, 16384, 32768, 65536):
            for available in range(1536, total + 1, 512):
                plan = extended_boost_plan(available, total, 8)
                recommended = plan["recommended_ram_mib"]
                if recommended is not None:
                    _, allocated = calculate_ram(recommended / 1024, available * MIB, total * MIB)
                    self.assertGreaterEqual(allocated, recommended)
                    self.assertLessEqual(recommended + plan["system_reserve_mib"], available)

    def test_extended_boost_caps_low_core_system(self):
        from sparky_tools import extended_boost_plan
        plan=extended_boost_plan(6144,8192,4)
        self.assertLessEqual(plan["render_distance"],8)
        self.assertLessEqual(plan["simulation_distance"],4)
        self.assertEqual(plan["clouds"],"off")

    def test_extended_boost_rejects_invalid_hardware(self):
        from sparky_tools import extended_boost_plan
        for args in ((4096,0,4),(4096,2048,4),(4096,8192,0),(4096,8192,True),
                     (True,8192,4),(4096,float("nan"),4)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                extended_boost_plan(*args)

    def test_manifest_audit_is_read_only(self):
        from sparky_tools import audit_manifest
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"ok.jar").write_bytes(b"fixture")
            (root/"bad.jar").write_bytes(b"changed")
            digest=hashlib.sha1(b"fixture").hexdigest()
            report=audit_manifest(root, {"ok.jar":digest,"bad.jar":digest,
                "missing.jar":digest,"../outside.jar":digest,"invalid.jar":"bad-hash"})
            self.assertEqual(report["ok"],["ok.jar"])
            self.assertEqual(report["corrupt"],["bad.jar"])
            self.assertEqual(report["missing"],["missing.jar"])
            self.assertEqual(report["invalid"],["../outside.jar","invalid.jar"])
            self.assertEqual((root/"bad.jar").read_bytes(),b"changed")
            self.assertFalse((root/"missing.jar").exists())

    def test_low_memory_boost_matches_small_pc_budget(self):
        from sparky_tools import extended_boost_plan
        self.assertEqual(extended_boost_plan(2560,8192,4)["recommended_ram_mib"],1536)
        self.assertIsNone(extended_boost_plan(2559,8192,4)["recommended_ram_mib"])

    def test_boost_report_is_copyable_and_advisory(self):
        from sparky_tools import extended_boost_plan, format_boost_report
        plan=extended_boost_plan(6144,8192,4)
        report=format_boost_report(6144,8192,4,plan)
        self.assertIn("Память Minecraft: 4096 МиБ",report)
        self.assertIn("Дальность прорисовки: 8 чанков",report)
        self.assertIn("Применяйте их вручную",report)
        self.assertGreaterEqual(len(report.splitlines()),10)
        self.assertNotIn("\\n",report)

    def test_repair_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            target=root/"real.jar"
            target.write_bytes(b"fixture")
            link=root/"alias.jar"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks unavailable")
            with self.assertRaises(ValueError):
                inspect_file(root,"alias.jar",hashlib.sha1(b"fixture").hexdigest())

    def test_repair_rejects_empty_relative_path(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                inspect_file(d,"","0"*40)

    def test_repair_rejects_linked_parent_even_inside_profile(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            real=root/"real"
            real.mkdir()
            (real/"client.jar").write_bytes(b"fixture")
            alias=root/"alias"
            try:
                alias.symlink_to(real, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks unavailable")
            with self.assertRaises(ValueError):
                inspect_file(root,"alias/client.jar",hashlib.sha1(b"fixture").hexdigest())

    def test_boost_reports_insufficient_budget(self):
        from sparky_tools import extended_boost_plan, format_boost_report
        plan=extended_boost_plan(1800,4096,4)
        self.assertIn("недостаточно свободной памяти",format_boost_report(1800,4096,4,plan))
        plan=extended_boost_plan(2400,4096,4)
        self.assertIn("Внимание:",format_boost_report(2400,4096,4,plan))

    def test_boost_rejects_impossible_telemetry(self):
        from sparky_tools import extended_boost_plan
        for memory in (10**1000, 1e308):
            with self.subTest(memory=type(memory)):
                with self.assertRaises(ValueError):
                    boost_plan(memory)
                with self.assertRaises(ValueError):
                    extended_boost_plan(4096, memory, 4)

    def test_repair_rejects_windows_paths_on_all_platforms(self):
        with tempfile.TemporaryDirectory() as d:
            for relative in (r"C:\\outside.jar", r"..\\outside.jar", "file.jar:stream", r"\\outside.jar"):
                with self.subTest(relative=relative), self.assertRaises(ValueError):
                    inspect_file(d, relative, "0"*40)

    def test_boost_reports_free_memory_shortfall(self):
        from sparky_tools import extended_boost_plan, format_boost_report
        plan = extended_boost_plan(1800, 4096, 4)
        self.assertEqual(plan["free_memory_shortfall_mib"], 760)
        self.assertIn("760 МиБ", format_boost_report(1800, 4096, 4, plan))
        self.assertEqual(extended_boost_plan(6144, 8192, 4)["free_memory_shortfall_mib"], 0)

    def test_boost_distinguishes_physical_memory_limit(self):
        from sparky_tools import extended_boost_plan, format_boost_report
        plan = extended_boost_plan(2560, 2560, 4)
        self.assertIsNone(plan["recommended_ram_mib"])
        self.assertTrue(plan["physical_memory_limited"])
        self.assertIn("Общий объём ОЗУ", format_boost_report(2560, 2560, 4, plan))

    def test_boost_reports_actual_launch_memory_gate_separately(self):
        from sparky_tools import extended_boost_plan, format_boost_report
        plan = extended_boost_plan(2560, 16384, 4)
        self.assertEqual(plan["launch_memory_shortfall_mib"], 0)
        self.assertIsNone(plan["recommended_ram_mib"])
        self.assertIn("Порог проверки памяти Launcher: пройден", format_boost_report(2560, 16384, 4, plan))
        plan = extended_boost_plan(2500, 8192, 4)
        self.assertEqual(plan["launch_memory_shortfall_mib"], 60)

    def test_boost_launch_ceiling_matches_allocator(self):
        from memory_manager import calculate_ram, MIB
        from sparky_tools import extended_boost_plan, format_boost_report
        for free, total in ((2560, 16384), (6144, 8192), (32768, 65536)):
            plan = extended_boost_plan(free, total, 4)
            self.assertEqual(plan["launch_heap_ceiling_mib"], calculate_ram(16, free * MIB, total * MIB)[1])
            self.assertIn("Верхняя граница памяти Java", format_boost_report(free, total, 4, plan))
        self.assertIsNone(extended_boost_plan(2400, 8192, 4)["launch_heap_ceiling_mib"])

if __name__=="__main__":
    unittest.main()
