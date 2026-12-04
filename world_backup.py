"""Safe manual backups for Minecraft worlds.

Backups are ZIP archives created only on explicit user request. Restore refuses
to overwrite an existing world and rejects traversal, symlinks and oversized data.
"""
from __future__ import annotations

import os
import hashlib
import re
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

MAX_FILES = 50000
MAX_TOTAL_BYTES = 4 * 1024**3
MAX_FILE_BYTES = 1024**3
WORLD_ID = re.compile(r"^[A-Za-z0-9 _.-]{1,80}$")


class BackupError(ValueError):
    pass


def _is_reparse_point(path: Path) -> bool:
    """Detect symlinks and Windows junction/reparse points without following them."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    attributes = getattr(info, "st_file_attributes", 0)
    flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return path.is_symlink() or bool(attributes & flag)


def _world_path(game_dir: str | Path, world_name: str) -> Path:
    if not isinstance(world_name, str) or not WORLD_ID.fullmatch(world_name) or world_name in {".", ".."}:
        raise BackupError("Некорректное имя мира")
    game_root = Path(game_dir)
    if _is_reparse_point(game_root):
        raise BackupError("Небезопасная папка игрового профиля")
    saves_input = game_root / "saves"
    if _is_reparse_point(saves_input):
        raise BackupError("Небезопасная папка saves")
    saves = saves_input.resolve()
    world = saves / world_name
    if _is_reparse_point(world) or world.resolve().parent != saves:
        raise BackupError("Небезопасный путь игрового мира")
    if not world.is_dir():
        raise BackupError("Мир Minecraft не найден")
    return world


def list_worlds(game_dir: str | Path) -> list[dict]:
    game_root = Path(game_dir)
    saves = game_root / "saves"
    if _is_reparse_point(game_root) or not saves.is_dir() or _is_reparse_point(saves):
        return []
    result = []
    for path in saves.iterdir():
        if path.is_dir() and not _is_reparse_point(path) and WORLD_ID.fullmatch(path.name):
            result.append({"name": path.name, "path": str(path)})
    return sorted(result, key=lambda item: item["name"].casefold())


def create_world_backup(game_dir: str | Path, world_name: str, destination: str | Path) -> Path:
    world = _world_path(game_dir, world_name)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() or _is_reparse_point(destination):
        raise BackupError("Файл резервной копии уже существует")
    entries = []
    total = 0
    for path in world.rglob("*"):
        if _is_reparse_point(path):
            raise BackupError("Символические ссылки и junctions в мире запрещены")
        if path.is_file():
            size = path.stat().st_size
            if size > MAX_FILE_BYTES:
                raise BackupError("Файл мира превышает допустимый размер")
            total += size
            if total > MAX_TOTAL_BYTES or len(entries) >= MAX_FILES:
                raise BackupError("Мир превышает ограничения резервного копирования")
            entries.append(path)
    entries.sort(key=lambda item: item.relative_to(world).as_posix().casefold())
    fd, temp_name = tempfile.mkstemp(prefix="sparky-world-", suffix=".part", dir=destination.parent)
    os.close(fd)
    try:
        with zipfile.ZipFile(temp_name, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
            for path in entries:
                archive.write(path, (Path(world_name) / path.relative_to(world)).as_posix())
        with zipfile.ZipFile(temp_name, "r") as archive:
            bad = archive.testzip()
            if bad:
                raise BackupError("Проверка созданного архива не пройдена")
        os.replace(temp_name, destination)
        return destination
    except Exception:
        Path(temp_name).unlink(missing_ok=True)
        raise



def inspect_world_backup(source: str | Path) -> dict:
    """Verify archive CRC and return a bounded inventory and SHA-256 digest."""
    source = Path(source)
    if _is_reparse_point(source) or not source.is_file():
        raise BackupError("Архив резервной копии не найден или небезопасен")
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    try:
        with zipfile.ZipFile(source, "r") as archive:
            infos = archive.infolist()
            if not infos or len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_TOTAL_BYTES:
                raise BackupError("Архив превышает ограничения")
            bad = archive.testzip()
            if bad:
                raise BackupError("Контроль целостности архива не пройдена")
            files = [{"name": i.filename, "size": i.file_size} for i in infos if not i.is_dir()]
    except (zipfile.BadZipFile, OSError) as exc:
        raise BackupError("Архив повреждён или недоступен") from exc
    return {"path": str(source), "sha256": digest.hexdigest(),
            "file_count": len(files), "total_bytes": sum(item["size"] for item in files),
            "files": files}


def list_world_backups(folder: str | Path) -> list[dict]:
    """List ZIP backups in a user-selected folder, newest first."""
    root = Path(folder)
    if not root.is_dir() or _is_reparse_point(root):
        return []
    results = []
    for path in root.glob("*.zip"):
        if _is_reparse_point(path) or not path.is_file():
            continue
        try:
            item = inspect_world_backup(path)
            item["modified"] = path.stat().st_mtime
            results.append(item)
        except BackupError:
            continue
    return sorted(results, key=lambda item: item["modified"], reverse=True)


def restore_world_backup(game_dir: str | Path, source: str | Path) -> Path:
    game_root = Path(game_dir)
    saves = game_root / "saves"
    if _is_reparse_point(game_root) or _is_reparse_point(saves):
        raise BackupError("Небезопасная папка saves")
    saves.mkdir(parents=True, exist_ok=True)
    source = Path(source)
    if _is_reparse_point(source) or not source.is_file():
        raise BackupError("Архив резервной копии не найден или небезопасен")
    with zipfile.ZipFile(source, "r") as archive:
        infos = archive.infolist()
        if not infos or len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_TOTAL_BYTES:
            raise BackupError("Архив превышает ограничения")
        names = [i.filename for i in infos]
        if len(names) != len(set(names)):
            raise BackupError("В архиве повторяются пути")
        bad = archive.testzip()
        if bad:
            raise BackupError("Контроль целостности архива не пройдена")
        root_name = None
        for info in infos:
            raw = info.filename
            path = PurePosixPath(raw)
            mode = (info.external_attr >> 16) & 0xFFFF
            if (path.is_absolute() or "\\" in raw or ":" in raw
                    or ".." in path.parts or not path.parts
                    or any(part.endswith((" ", ".")) for part in path.parts)):
                raise BackupError("В архиве обнаружен небезопасный путь")
            if mode and __import__("stat").S_ISLNK(mode):
                raise BackupError("Символические ссылки в архиве запрещены")
            if info.file_size > MAX_FILE_BYTES or (info.compress_size == 0 and info.file_size):
                raise BackupError("Файл в архиве превышает допустимый размер")
            if info.compress_size and info.file_size / info.compress_size > 200:
                raise BackupError("Подозрительная степень сжатия")
            if root_name is None:
                root_name = path.parts[0]
            if path.parts[0] != root_name or not WORLD_ID.fullmatch(root_name):
                raise BackupError("Архив должен содержать один игровой мир")
        target = saves / root_name
        if target.exists() or _is_reparse_point(target):
            raise BackupError("Мир с таким именем уже существует; перезапись запрещена")
        temp = Path(tempfile.mkdtemp(prefix=".sparky-restore-", dir=saves))
        try:
            for info in infos:
                relative = PurePosixPath(info.filename)
                out = temp.joinpath(*relative.parts)
                if temp.resolve() not in out.resolve().parents and out.resolve() != temp.resolve():
                    raise BackupError("Недопустимый путь в архиве")
                if info.is_dir():
                    out.mkdir(parents=True, exist_ok=True)
                else:
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(info) as src, out.open("xb") as dst:
                        shutil.copyfileobj(src, dst)
            restored = temp / root_name
            if not restored.is_dir():
                raise BackupError("Архив не содержит папку мира")
            restored.rename(target)
            return target
        finally:
            shutil.rmtree(temp, ignore_errors=True)
