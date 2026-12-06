import json
from pathlib import Path
import tempfile
import unittest

from ice_pack import PACK_NAME, LEGACY_PACK_NAME
from sparky_ui_pack import remember_pack_digest, set_pack_active


class SparkyUiPackTests(unittest.TestCase):
    def test_digest_records_preserve_other_profiles_and_current_config(self):
        from unittest.mock import Mock
        target = Path("profile-a") / "resourcepacks" / PACK_NAME
        config = {"active_nick": "Player", "sparky_pack_digests": {"other": "a" * 64}}
        save = Mock()
        remember_pack_digest(config, target, "b" * 64, save)
        self.assertEqual(config["sparky_pack_digests"], {"other": "a" * 64, str(target): "b" * 64})
        self.assertEqual(save.call_args.args[0], config)
        remember_pack_digest(config, target, "b" * 64, save)
        save.assert_called_once()

    def test_failed_config_write_leaves_previous_digest_unchanged(self):
        from unittest.mock import Mock
        target = Path("profile-a") / "resourcepacks" / PACK_NAME
        config = {"sparky_pack_digests": {str(target): "a" * 64}}
        with self.assertRaises(OSError):
            remember_pack_digest(config, target, "b" * 64, Mock(side_effect=OSError("disk full")))
        self.assertEqual(config["sparky_pack_digests"], {str(target): "a" * 64})

    def test_invalid_digest_is_not_recorded(self):
        from unittest.mock import Mock
        config = {}
        save = Mock()
        with self.assertRaises(ValueError):
            remember_pack_digest(config, Path(PACK_NAME), "invalid", save)
        self.assertEqual(config, {})
        save.assert_not_called()

    def test_generated_pack_identity_supports_next_update_and_preserves_backup(self):
        import hashlib
        from unittest.mock import patch, Mock
        import ice_pack
        with tempfile.TemporaryDirectory() as d:
            config = {}
            save = Mock()
            with patch.object(ice_pack, "build_pack", return_value=b"first generated pack"):
                target, digest = ice_pack.install_pack_verified(d, ice_pack.GAME_VERSION)
                remember_pack_digest(config, target, digest, save)
                self.assertEqual(digest, hashlib.sha256(b"first generated pack").hexdigest())
                self.assertEqual(ice_pack.install_pack_verified(d, ice_pack.GAME_VERSION), (target, digest))
            with patch.object(ice_pack, "build_pack", return_value=b"second generated pack"):
                new_target, new_digest = ice_pack.install_pack_verified(
                    d, ice_pack.GAME_VERSION,
                    expected_previous_sha256=config["sparky_pack_digests"][str(target)])
                remember_pack_digest(config, new_target, new_digest, save)
            self.assertEqual(new_target.read_bytes(), b"second generated pack")
            self.assertEqual((target.parent / (PACK_NAME + "." + digest + ".bak")).read_bytes(), b"first generated pack")
            self.assertEqual(config["sparky_pack_digests"][str(target)], hashlib.sha256(b"second generated pack").hexdigest())
            new_target.write_bytes(b"custom user pack")
            with patch.object(ice_pack, "build_pack", return_value=b"third generated pack"):
                with self.assertRaises(FileExistsError):
                    ice_pack.install_pack_verified(d, ice_pack.GAME_VERSION, expected_previous_sha256=new_digest)
            self.assertEqual(new_target.read_bytes(), b"custom user pack")

    def test_preserve_other_packs_and_settings(self):
        with tempfile.TemporaryDirectory() as d:
            options = Path(d) / "options.txt"
            original = b'gamma:0.5\r\nresourcePacks:["vanilla","file/custom.zip"]\r\n'
            options.write_bytes(original)
            set_pack_active(d, True)
            self.assertEqual(json.loads(options.read_text(encoding="utf-8").splitlines()[1].split(":",1)[1]),
                             ["vanilla","file/custom.zip","file/"+PACK_NAME])
            before = options.read_bytes()
            set_pack_active(d, True)
            self.assertEqual(options.read_bytes(), before)
            set_pack_active(d, False)
            self.assertEqual(options.read_bytes(), original)

    def test_invalid_is_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            options = Path(d) / "options.txt"
            options.write_bytes(b"resourcePacks:bad")
            with self.assertRaises(ValueError):
                set_pack_active(d, True)
            self.assertEqual(options.read_bytes(), b"resourcePacks:bad")

    def test_disable_missing_does_not_create_options(self):
        with tempfile.TemporaryDirectory() as d:
            set_pack_active(d, False)
            self.assertFalse((Path(d)/"options.txt").exists())

    def test_repeated_launch_preserves_player_pack_priority_and_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            options = Path(d) / "options.txt"
            packs = ["vanilla", "file/" + PACK_NAME, "file/custom.zip"]
            original = ("gamma:0.5\r\nresourcePacks:" + json.dumps(packs) + "\r\n").encode()
            options.write_bytes(original)
            set_pack_active(d, True)
            self.assertEqual(options.read_bytes(), original)

    def test_duplicate_sparky_entries_keep_first_position(self):
        with tempfile.TemporaryDirectory() as d:
            options = Path(d) / "options.txt"
            sparky = "file/" + PACK_NAME
            packs = ["vanilla", sparky, "file/custom.zip", sparky, "file/other.zip"]
            options.write_text("resourcePacks:" + json.dumps(packs), encoding="utf-8")
            set_pack_active(d, True)
            self.assertEqual(json.loads(options.read_text(encoding="utf-8").split(":", 1)[1]),
                             ["vanilla", sparky, "file/custom.zip", "file/other.zip"])
            set_pack_active(d, False)
            self.assertEqual(json.loads(options.read_text(encoding="utf-8").split(":", 1)[1]),
                             ["vanilla", "file/custom.zip", "file/other.zip"])

    def test_duplicate_resource_pack_lines_are_rejected_without_writing(self):
        with tempfile.TemporaryDirectory() as d:
            options = Path(d) / "options.txt"
            original = b'resourcePacks:["vanilla"]\nresourcePacks:["vanilla"]\n'
            options.write_bytes(original)
            with self.assertRaises(ValueError):
                set_pack_active(d, True)
            self.assertEqual(options.read_bytes(), original)

    def test_unicode_separator_in_pack_name_is_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            options = Path(d) / "options.txt"
            packs = ["vanilla", "file/custom\u2028name.zip"]
            original = ("resourcePacks:" + json.dumps(packs, ensure_ascii=False, separators=(",", ":")) + "\r\n").encode("utf-8")
            options.write_bytes(original)
            set_pack_active(d, True)
            self.assertEqual(json.loads(options.read_text(encoding="utf-8").split(":", 1)[1]), packs + ["file/" + PACK_NAME])
            set_pack_active(d, False)
            self.assertEqual(options.read_bytes(), original)

    def test_new_entry_preserves_crlf_style(self):
        with tempfile.TemporaryDirectory() as d:
            options = Path(d) / "options.txt"
            options.write_bytes(b"gamma:0.5\r\n")
            set_pack_active(d, True)
            self.assertEqual(options.read_bytes().count(b"\r\n"), 2)

    def test_first_activation_does_not_overwrite_concurrent_options(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            options = root / "options.txt"
            def concurrent_creation(source, target):
                options.write_bytes(b"gamma:0.9\\n")
                raise FileExistsError("Concurrent Minecraft options creation")
            with patch("sparky_ui_pack.os.link", side_effect=concurrent_creation):
                with self.assertRaises(FileExistsError):
                    set_pack_active(root, True)
            self.assertEqual(options.read_bytes(), b"gamma:0.9\\n")
            self.assertFalse(list(root.glob(".sparky-options-*")))

    def test_oversized_options_are_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            options = Path(d) / "options.txt"
            original = b"x" * (4 * 1024 * 1024 + 1)
            options.write_bytes(original)
            with self.assertRaises(ValueError):
                set_pack_active(d, True)
            self.assertEqual(options.read_bytes(), original)

    def test_legacy_migration_preserves_file_priority_and_profile_records(self):
        import hashlib
        from unittest.mock import Mock, patch
        import ice_pack
        from sparky_ui_pack import recorded_legacy_digest
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            folder = root / "resourcepacks"
            folder.mkdir()
            legacy = folder / LEGACY_PACK_NAME
            original = b"trusted legacy pack"
            legacy.write_bytes(original)
            old_hash = hashlib.sha256(original).hexdigest()
            config = {"sparky_pack_digests": {str(legacy): old_hash, "other": "a" * 64}}
            options = root / "options.txt"
            packs = ["vanilla", "file/before.zip", "file/" + LEGACY_PACK_NAME, "file/after.zip"]
            options.write_bytes(("gamma:0.5\\r\\nresourcePacks:" + json.dumps(packs) + "\\r\\n").encode("utf-8").replace(b"\\r\\n", b"\r\n"))
            with patch.object(ice_pack, "build_pack", return_value=b"new visual pack"):
                target, digest = ice_pack.install_pack_verified(root, ice_pack.GAME_VERSION)
            remember_pack_digest(config, target, digest, Mock())
            expected = recorded_legacy_digest(root, config["sparky_pack_digests"])
            set_pack_active(root, True, expected_legacy_sha256=expected)
            self.assertEqual(json.loads(options.read_text(encoding="utf-8").splitlines()[1].split(":", 1)[1]), ["vanilla", "file/before.zip", "file/" + PACK_NAME, "file/after.zip"])
            self.assertEqual(legacy.read_bytes(), original)
            self.assertEqual(config["sparky_pack_digests"][str(legacy)], old_hash)
            self.assertEqual(config["sparky_pack_digests"]["other"], "a" * 64)
            before = options.read_bytes()
            set_pack_active(root, True, expected_legacy_sha256=expected)
            self.assertEqual(options.read_bytes(), before)
            set_pack_active(root, False, expected_legacy_sha256=expected)
            self.assertEqual(json.loads(options.read_text(encoding="utf-8").splitlines()[1].split(":", 1)[1]), ["vanilla", "file/before.zip", "file/after.zip"])
            self.assertEqual(legacy.read_bytes(), original)

    def test_unknown_legacy_pack_keeps_options_and_file_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            folder = root / "resourcepacks"
            folder.mkdir()
            legacy = folder / LEGACY_PACK_NAME
            legacy.write_bytes(b"custom file")
            options = root / "options.txt"
            original = ("resourcePacks:" + json.dumps(["vanilla", "file/" + LEGACY_PACK_NAME])).encode("utf-8")
            options.write_bytes(original)
            for enabled in (True, False):
                with self.assertRaises(FileExistsError):
                    set_pack_active(root, enabled, expected_legacy_sha256="0" * 64)
                self.assertEqual(options.read_bytes(), original)
                self.assertEqual(legacy.read_bytes(), b"custom file")

    def test_missing_legacy_entry_migrates_in_place_without_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            options = Path(d) / "options.txt"
            packs = ["vanilla", "file/" + LEGACY_PACK_NAME, "file/custom.zip", "file/" + PACK_NAME]
            options.write_text("resourcePacks:" + json.dumps(packs), encoding="utf-8")
            set_pack_active(d, True)
            self.assertEqual(json.loads(options.read_text(encoding="utf-8").split(":", 1)[1]), ["vanilla", "file/" + PACK_NAME, "file/custom.zip"])

    def test_preflight_refuses_unknown_legacy_before_any_write(self):
        from sparky_ui_pack import validate_legacy_activation
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            folder = root / "resourcepacks"
            folder.mkdir()
            legacy = folder / LEGACY_PACK_NAME
            legacy.write_bytes(b"custom file")
            options = root / "options.txt"
            original = ("resourcePacks:" + json.dumps(["vanilla", "file/" + LEGACY_PACK_NAME])).encode("utf-8")
            options.write_bytes(original)
            with self.assertRaises(FileExistsError):
                validate_legacy_activation(root, "0" * 64)
            self.assertEqual(list(folder.iterdir()), [legacy])
            self.assertEqual(options.read_bytes(), original)
            self.assertEqual(legacy.read_bytes(), b"custom file")

    def test_migration_creates_exact_options_backup_once(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            options = root / "options.txt"
            original = ('gamma:0.5\r\nresourcePacks:' + json.dumps(["vanilla", "file/" + LEGACY_PACK_NAME, "file/other.zip"]) + '\r\n').encode("utf-8")
            options.write_bytes(original)
            backup = root / ("options.txt.sparky-visual-" + hashlib.sha256(original).hexdigest() + ".bak")
            set_pack_active(root, True)
            self.assertEqual(backup.read_bytes(), original)
            first = options.read_bytes()
            set_pack_active(root, True)
            self.assertEqual(options.read_bytes(), first)
            self.assertEqual(list(root.glob("options.txt.sparky-visual-*.bak")), [backup])

    def test_conflicting_migration_backup_preserves_options(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            options = root / "options.txt"
            original = ("resourcePacks:" + json.dumps(["vanilla", "file/" + LEGACY_PACK_NAME])).encode("utf-8")
            options.write_bytes(original)
            backup = root / ("options.txt.sparky-visual-" + hashlib.sha256(original).hexdigest() + ".bak")
            backup.write_bytes(b"existing unrelated file")
            with self.assertRaises(FileExistsError):
                set_pack_active(root, True)
            self.assertEqual(options.read_bytes(), original)
            self.assertEqual(backup.read_bytes(), b"existing unrelated file")
            self.assertFalse(list(root.glob(".sparky-options-*")))
