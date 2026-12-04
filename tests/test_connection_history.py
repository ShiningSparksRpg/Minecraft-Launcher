import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from connection_history import (
    has_confirmed_connection,
    load_connection_history,
    record_confirmed_connection,
)


class ConnectionHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.log = self.root / "latest.log"
        self.history = self.root / "history.json"

    def record(self, address="play.example.net"):
        return record_confirmed_connection(
            self.history, address=address, nickname="Player",
            version="1.21.11", loader="fabric", log_path=self.log,
        )

    def test_launch_or_process_start_is_not_a_connection(self):
        self.log.write_text(
            "[Launcher] Minecraft started successfully\n"
            "[Render thread/INFO]: Connecting to play.example.net, 25565\n",
            encoding="utf-8",
        )
        self.assertFalse(has_confirmed_connection(self.log, "Player"))
        self.assertFalse(self.record())
        self.assertFalse(self.history.exists())

    def test_another_players_join_is_not_a_connection(self):
        self.log.write_text(
            "[Render thread/INFO]: [CHAT] OtherPlayer joined the game\n",
            encoding="utf-8",
        )
        self.assertFalse(has_confirmed_connection(self.log, "Player"))
        self.assertFalse(self.record())

    def test_explicit_active_player_join_is_recorded(self):
        self.log.write_text(
            "[Render thread/INFO]: [CHAT] Player joined the game\n",
            encoding="utf-8",
        )
        fixed = datetime(2026, 12, 4, tzinfo=timezone.utc)
        self.assertTrue(record_confirmed_connection(
            self.history, address="play.example.net:25565", nickname="Player",
            version="1.21.11", loader="fabric", log_path=self.log, now=fixed,
        ))
        rows = load_connection_history(self.history)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["address"], "play.example.net:25565")
        self.assertEqual(rows[0]["connected_at"], fixed.isoformat())

    def test_history_is_capped(self):
        self.log.write_text("[CHAT] Player joined the game", encoding="utf-8")
        for index in range(105):
            self.record(f"server{index}.example")
        rows = load_connection_history(self.history)
        self.assertEqual(len(rows), 100)
        self.assertEqual(rows[0]["address"], "server104.example")

    def test_corrupt_history_is_recovered(self):
        self.log.write_text("[CHAT] Player joined the game", encoding="utf-8")
        self.history.write_text("{broken", encoding="utf-8")
        self.assertTrue(self.record())
        self.assertEqual(len(json.loads(self.history.read_text(encoding="utf-8"))), 1)

    def test_invalid_nickname_cannot_confirm_a_connection(self):
        self.log.write_text("[CHAT] Player joined the game", encoding="utf-8")
        self.assertFalse(has_confirmed_connection(self.log, "bad nickname"))

    def test_symlink_log_is_not_trusted(self):
        self.log.write_text("[CHAT] Player joined the game", encoding="utf-8")
        link = self.root / "linked.log"
        try:
            link.symlink_to(self.log)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks unavailable")
        self.assertFalse(has_confirmed_connection(link, "Player"))


if __name__ == "__main__":
    unittest.main()
