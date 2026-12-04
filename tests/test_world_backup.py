import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from world_backup import create_world_backup, restore_world_backup, list_worlds, list_world_backups, inspect_world_backup, BackupError


class WorldBackupTests(unittest.TestCase):
    def test_backup_restore_roundtrip(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            game = root / "game"
            world = game / "saves" / "My World"
            (world / "region").mkdir(parents=True)
            (world / "level.dat").write_bytes(b"level")
            (world / "region" / "r.0.0.mca").write_bytes(b"region")
            self.assertEqual(list_worlds(game)[0]["name"], "My World")
            archive = root / "backup.zip"
            create_world_backup(game, "My World", archive)
            import shutil
            shutil.rmtree(world)
            shutil_target = restore_world_backup(game, archive)
            self.assertEqual((shutil_target / "level.dat").read_bytes(), b"level")

    def test_backup_inventory_includes_verified_hash(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            game = root / "game"
            world = game / "saves" / "World"
            world.mkdir(parents=True)
            (world / "level.dat").write_bytes(b"level")
            archive = root / "World.zip"
            create_world_backup(game, "World", archive)
            info = inspect_world_backup(archive)
            self.assertEqual(info["file_count"], 1)
            self.assertEqual(len(info["sha256"]), 64)
            self.assertEqual(list_world_backups(root)[0]["path"], str(archive))

    def test_backup_inventory_skips_corrupt_archives(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "broken.zip").write_bytes(b"not a zip")
            self.assertEqual(list_world_backups(root), [])

    def test_restore_never_overwrites_existing_world(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            game = root / "game"
            world = game / "saves" / "World"
            world.mkdir(parents=True)
            (world / "level.dat").write_bytes(b"original")
            archive = root / "backup.zip"
            create_world_backup(game, "World", archive)
            with self.assertRaises(BackupError):
                restore_world_backup(game, archive)
            self.assertEqual((world / "level.dat").read_bytes(), b"original")

    def test_rejects_symlinked_saves_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            game = root / "game"
            outside = root / "outside"
            outside.mkdir()
            (outside / "World").mkdir()
            game.mkdir()
            try:
                (game / "saves").symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks unavailable")
            with self.assertRaises(BackupError):
                create_world_backup(game, "World", root / "backup.zip")

    def test_rejects_zip_slip(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "bad.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("../escape.txt", "bad")
            with self.assertRaises(BackupError):
                restore_world_backup(root / "game", archive)

    def test_rejects_windows_junction_inside_world_tree(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            game = root / "game"
            world = game / "saves" / "World"
            world.mkdir(parents=True)
            junction = world / "linked-directory"
            junction.mkdir()
            (junction / "outside.txt").write_text("outside", encoding="utf-8")
            from world_backup import _is_reparse_point as original_check

            def mark_junction(path):
                return Path(path).resolve() == junction.resolve() or original_check(Path(path))

            with patch("world_backup._is_reparse_point", side_effect=mark_junction):
                with self.assertRaises(BackupError):
                    create_world_backup(game, "World", root / "backup.zip")

    def test_rejects_symlinked_world_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            game = root / "game"
            world = game / "saves" / "World"
            world.mkdir(parents=True)
            outside = root / "private.txt"
            outside.write_text("private", encoding="utf-8")
            link = world / "leak.txt"
            try:
                link.symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks unavailable")
            with self.assertRaises(BackupError):
                create_world_backup(game, "World", root / "backup.zip")


if __name__ == "__main__":
    unittest.main()
