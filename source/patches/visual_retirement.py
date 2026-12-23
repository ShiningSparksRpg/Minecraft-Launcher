"""Retire only known launcher-owned files when their instance is next launched."""
import hashlib
from pathlib import Path
import tempfile

from recovery_manager import _is_reparse
from sparky_ui_pack import PACK_NAME, set_pack_active

MOD = "sparky-ui-managed.jar"
MOD_HASHES = {"c108f69a47a99bd6007ee9a699b5df4d57eab7049d5a87a3835857773355af86"}
PACK_HASHES = {
    "46891c6c51aeca38d38e30f5ae56ed72252a40e627a9093c3d7812dacabbba26",
    "0629ac860965ebc13581c0bb375ae8f2098fc06f3e7acc4e0da0e6f9c1a1075c",
    "daa278efa3ffc94ed9432eceacffcb4c2d4c3a90da4ae865d4cdf93062e8bcea",
    "125ddfef6bac5b38cf679bdc4c7a1251a2d32f3f04630e0fdc161783f0545637",
}


def _regular(path):
    return not _is_reparse(path.parent) and not _is_reparse(path) and path.is_file()


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def retire_visual(game_dir, config):
    root = Path(game_dir)
    if _is_reparse(root):
        return
    root = root.resolve()
    pack = root / "resourcepacks" / PACK_NAME
    mod = root / "mods" / MOD
    options = root / "options.txt"
    known = PACK_HASHES.copy()
    records = config.get("sparky_pack_digests")
    if isinstance(records, dict) and isinstance(records.get(str(pack)), str):
        known.add(records[str(pack)])
    targets = {}
    for path, hashes in ((pack, known), (mod, MOD_HASHES)):
        if _regular(path) and (digest := _digest(path)) in hashes:
            targets[path] = digest
    if not targets:
        return
    if pack in targets and (_is_reparse(options) or (options.exists() and not options.is_file())):
        raise ValueError("Небезопасный путь к настройкам Minecraft")
    backup = Path(tempfile.mkdtemp(prefix="sparky-visual-backup-", dir=root))
    # Keep the original mod and pack outside both auto-load directories.
    if pack in targets and options.is_file():
        original = options.read_bytes()
        snapshot = backup / options.name
        snapshot.write_bytes(original)
        if snapshot.read_bytes() != original or options.read_bytes() != original:
            raise OSError("Не удалось проверить резервную копию настроек")
    for path, digest in targets.items():
        dest = backup / path.name
        if not _regular(path) or _digest(path) != digest:
            raise OSError("Файл оформления изменился. Повтори запуск")
        path.rename(dest)
        try:
            if not _regular(dest) or _digest(dest) != digest:
                raise OSError("Не удалось проверить резервную копию оформления")
            if path == pack:
                set_pack_active(root, False)
        except Exception:
            if not path.exists() and not _is_reparse(path):
                dest.rename(path)
            raise
    return backup
