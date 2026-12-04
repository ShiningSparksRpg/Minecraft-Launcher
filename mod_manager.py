"""Safe local mod management for isolated Minecraft installations.

This module never downloads or executes mods. It validates local JAR archives,
installs by atomic copy, and removes only an explicitly selected JAR in the
selected profile's mods directory.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path

from mod_diagnostics import inspect_mods

MAX_MOD_BYTES = 250 * 1024 * 1024
MAX_JAR_ENTRIES = 100000
MAX_EXPANDED_JAR_BYTES = 1024 * 1024 * 1024
_AUDIT_CACHE: dict[tuple, dict] = {}
MAX_AUDIT_CACHE_ENTRIES = 24
LOADERS = {"fabric", "forge", "neoforge", "quilt"}


class ModManagerError(ValueError):
    """Raised when a mod cannot be safely inspected or changed."""


def _is_reparse(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return path.is_symlink() or bool(
        getattr(info, "st_file_attributes", 0) &
        getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    )


def _mods_dir(game_dir: str | Path, create: bool = False) -> Path:
    root = Path(game_dir).expanduser()
    if _is_reparse(root):
        raise ModManagerError("Игровая папка является ссылкой или junction")
    root.mkdir(parents=True, exist_ok=True)
    folder = root / "mods"
    if _is_reparse(folder):
        raise ModManagerError("Папка mods является ссылкой или junction")
    if create:
        folder.mkdir(exist_ok=True)
    if folder.exists() and not folder.is_dir():
        raise ModManagerError("Путь mods не является папкой")
    return folder


def inspect_mod_package(source: str | Path, loader: str) -> dict:
    """Validate a local JAR and report loader metadata without executing it."""
    if loader not in LOADERS:
        raise ModManagerError("Неизвестный модлоадер")
    path = Path(source)
    if _is_reparse(path) or not path.is_file():
        raise ModManagerError("Файл мода отсутствует или является ссылкой")
    size = path.stat().st_size
    if not 1 <= size <= MAX_MOD_BYTES:
        raise ModManagerError("Недопустимый размер файла мода")
    try:
        with zipfile.ZipFile(path, "r") as archive:
            entries = archive.infolist()
            if not entries or len(entries) > MAX_JAR_ENTRIES:
                raise ModManagerError("JAR повреждён или содержит слишком много записей")
            names = [entry.filename for entry in entries]
            if len(names) != len(set(names)):
                raise ModManagerError("В JAR повторяются имена файлов")
            if any(entry.file_size > MAX_MOD_BYTES or
                   (entry.compress_size and entry.file_size / entry.compress_size > 200)
                   for entry in entries):
                raise ModManagerError("В JAR обнаружен подозрительный размер или степень сжатия")
            if sum(entry.file_size for entry in entries) > MAX_EXPANDED_JAR_BYTES:
                raise ModManagerError("Распакованный JAR превышает допустимый размер")
            for entry in entries:
                mode = (entry.external_attr >> 16) & 0xFFFF
                if stat.S_ISLNK(mode):
                    raise ModManagerError("Символические ссылки внутри JAR запрещены")
            if archive.testzip():
                raise ModManagerError("JAR повреждён")
            markers = {
                "fabric": "fabric.mod.json",
                "quilt": "quilt.mod.json",
                "forge": "META-INF/mods.toml",
                "neoforge": "META-INF/neoforge.mods.toml",
            }
            detected = [kind for kind, marker in markers.items() if marker in names]
            if detected and loader not in detected and not (loader == "quilt" and "fabric" in detected):
                raise ModManagerError("JAR не содержит метаданные выбранного загрузчика")
            metadata = {}
            marker = markers.get(loader)
            if loader == "fabric" and marker in names:
                info = archive.getinfo(marker)
                if info.file_size > 256 * 1024:
                    raise ModManagerError("Метаданные мода слишком велики")
                metadata = json.loads(archive.read(info).decode("utf-8"))
                if not isinstance(metadata, dict) or not isinstance(metadata.get("id"), str):
                    raise ModManagerError("Некорректные метаданные Fabric-мода")
            return {
                "file": path.name,
                "size": size,
                "sha256": _sha256(path),
                "detected_loaders": detected,
                "mod_id": metadata.get("id", ""),
                "depends": metadata.get("depends", {}) if isinstance(metadata.get("depends", {}), dict) else {},
            }
    except (OSError, zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError, RuntimeError) as exc:
        if isinstance(exc, ModManagerError):
            raise
        raise ModManagerError("Не удалось прочитать JAR или его метаданные") from exc


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def install_mod(source: str | Path, game_dir: str | Path, loader: str,
                *, allow_replace: bool = False) -> dict:
    """Install a validated local mod atomically; overwrite requires opt-in."""
    source = Path(source)
    info = inspect_mod_package(source, loader)
    folder = _mods_dir(game_dir, create=True)
    destination = folder / source.name
    if _is_reparse(destination):
        raise ModManagerError("Целевой файл мода является ссылкой или junction")
    if destination.exists() and not allow_replace:
        raise FileExistsError("Мод с таким именем уже установлен")
    fd, temporary = tempfile.mkstemp(prefix=".sparky-mod-", suffix=".part", dir=folder)
    try:
        with os.fdopen(fd, "wb") as output, source.open("rb") as input_file:
            shutil.copyfileobj(input_file, output, 1024 * 1024)
            output.flush()
            os.fsync(output.fileno())
        staged = Path(temporary)
        if _sha256(staged) != info["sha256"]:
            raise ModManagerError("Контрольная сумма мода изменилась во время копирования")
        os.replace(staged, destination)
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise
    return {**info, "installed_path": str(destination)}


def remove_mod(game_dir: str | Path, filename: str) -> bool:
    """Remove a single selected JAR; no recursive or wildcard deletion."""
    if not isinstance(filename, str) or Path(filename).name != filename or not filename.lower().endswith(".jar"):
        raise ModManagerError("Можно удалить только один JAR-файл из папки mods")
    folder = _mods_dir(game_dir)
    target = folder / filename
    if _is_reparse(target):
        raise ModManagerError("Нельзя удалять ссылку или junction")
    if not target.exists():
        return False
    if not target.is_file() or target.parent.resolve() != folder.resolve():
        raise ModManagerError("Недопустимый путь мода")
    target.unlink()
    return True


def audit_mods(game_dir: str | Path, loader: str) -> dict:
    """Return read-only findings, reusing an audit while the JAR inventory is unchanged."""
    if loader not in LOADERS:
        raise ModManagerError("Неизвестный модлоадер")
    folder = _mods_dir(game_dir)
    if not folder.is_dir():
        return {"mods": [], "issues": [], "status": "empty"}
    paths = sorted(folder.glob("*.jar"), key=lambda item: item.name.casefold())
    signature = tuple(
        (path.name.casefold(), path.stat().st_size, path.stat().st_mtime_ns)
        for path in paths if not _is_reparse(path) and path.is_file()
    )
    cache_key = (str(folder.resolve()), loader, signature)
    cached = _AUDIT_CACHE.get(cache_key)
    if cached is not None:
        return copy.deepcopy(cached)
    mods = []
    issues = list(inspect_mods(game_dir, loader))
    for path in paths:
        if _is_reparse(path) or not path.is_file():
            issues.append((path.name, "Файл является ссылкой или недоступен"))
            continue
        try:
            mods.append(inspect_mod_package(path, loader))
        except ModManagerError as exc:
            issues.append((path.name, str(exc)))
    report = {
        "mods": mods,
        "issues": issues,
        "status": "ok" if not issues else "attention",
        "minecraft_version_check": "not_available_from_jar_metadata",
    }
    if len(_AUDIT_CACHE) >= MAX_AUDIT_CACHE_ENTRIES:
        _AUDIT_CACHE.pop(next(iter(_AUDIT_CACHE)))
    _AUDIT_CACHE[cache_key] = copy.deepcopy(report)
    return report
