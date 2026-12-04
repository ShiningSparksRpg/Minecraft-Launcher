import tempfile
import unittest
from pathlib import Path

from backup_scheduler import (
    BackupScheduleError, configure_schedule, normalize_schedule, run_due_backups,
)


class BackupSchedulerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.game = Path(self.temp.name) / "game"
        world = self.game / "saves" / "My World"
        world.mkdir(parents=True)
        (world / "level.dat").write_bytes(b"level-data")

    def test_schedule_configuration_validates_intervals(self):
        settings = configure_schedule({}, enabled=True, interval_hours=12, now=1000)
        self.assertTrue(settings["enabled"])
        self.assertEqual(settings["next_run"], 44200)
        with self.assertRaises(BackupScheduleError):
            configure_schedule({}, enabled=True, interval_hours=1, now=1000)

    def test_due_backup_creates_verified_archive_and_advances_schedule(self):
        settings = configure_schedule({}, enabled=True, interval_hours=24, now=0)
        result = run_due_backups(self.game, settings, now=90000)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(result["backups"]), 1)
        self.assertTrue(Path(result["backups"][0]).is_file())
        self.assertEqual(result["schedule"]["next_run"], 90000 + 24 * 3600)

    def test_backup_is_deferred_while_game_is_running(self):
        settings = configure_schedule({}, enabled=True, interval_hours=6, now=0)
        result = run_due_backups(self.game, settings, now=50000, game_running=True)
        self.assertEqual(result["status"], "deferred_game_running")
        self.assertEqual(result["schedule"]["next_run"], settings["next_run"])
        self.assertFalse((self.game / "backups").exists())

    def test_not_due_does_not_touch_world(self):
        settings = configure_schedule({}, enabled=True, interval_hours=24, now=50000)
        result = run_due_backups(self.game, settings, now=60000)
        self.assertEqual(result["status"], "not_due")
        self.assertFalse((self.game / "backups").exists())

    def test_retention_keeps_latest_seven_backups_per_world(self):
        settings = configure_schedule({}, enabled=True, interval_hours=6, now=0)
        for day in range(1, 10):
            result = run_due_backups(self.game, settings, now=day * 86400)
            settings = result["schedule"]
        files = list((self.game / "backups" / "automatic").glob("sparky-auto-my-world-*.zip"))
        self.assertEqual(len(files), 7)
        self.assertTrue(any("19700110-000000" in path.name for path in files))

    def test_disabled_schedule_never_creates_backups(self):
        result = run_due_backups(self.game, {"enabled": False}, now=100000)
        self.assertEqual(result["status"], "disabled")
        self.assertFalse((self.game / "backups").exists())


if __name__ == "__main__":
    unittest.main()
