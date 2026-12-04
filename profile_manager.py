"""Named game installations for SPARKY LAUNCHER.

This module manages metadata and safe profile archives. It deliberately does not
change the active game directory until the launcher UI/engine explicitly selects
an installation, avoiding accidental migration of existing worlds.
"""
from __future__ import annotations
import json
import os
import re
import shutil
import stat
import tempfile
import zipfile
import uuid
from pathlib import Path

from config import GAME_DIR

PROFILE_ROOT = Path(GAME_DIR) / "profiles"
PROFILE_INDEX = PROFILE_ROOT / "profiles.json"
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
LOADERS = {"vanilla", "fabric", "forge", "neoforge", "quilt"}
MAX_PROFILE_FILES = 10000
MAX_PROFILE_BYTES = 2 * 1024**3
MAX_PROFILE_FILE_BYTES = 512 * 1024**2


def _is_reparse_point(path: Path) -> bool:
    """Detect symlinks and Windows junctions without following them."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return path.is_symlink() or bool(
        getattr(info, "st_file_attributes", 0) &
        getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    )


def _ensure_profile_root() -> None:
    if _is_reparse_point(PROFILE_ROOT):
        raise ValueError("Небезопасная папка игровых сборок")
    PROFILE_ROOT.mkdir(parents=True, exist_ok=True)
    if _is_reparse_point(PROFILE_ROOT):
        raise ValueError("Небезопасная папка игровых сборок")


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "-", str(value).strip().lower()).strip("-_")
    if not SLUG_RE.fullmatch(slug):
        raise ValueError("Название сборки должно содержать 1–32 символа: a-z, 0-9, _ или -")
    return slug


def _read_index() -> dict:
    _ensure_profile_root()
    try:
        data = json.loads(PROFILE_INDEX.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and isinstance(data.get("profiles"), dict) else {"profiles": {}}
    except (OSError, json.JSONDecodeError, TypeError):
        return {"profiles": {}}


def list_profiles() -> list[dict]:
    data = _read_index()["profiles"]
    result = []
    for slug, item in data.items():
        if not SLUG_RE.fullmatch(slug) or not isinstance(item, dict):
            continue
        result.append({"id": slug, **item, "game_dir": str(PROFILE_ROOT / slug / ".minecraft")})
    return sorted(result, key=lambda p: p.get("name", p["id"]).casefold())


def create_profile(name: str, minecraft_version: str, loader: str = "vanilla", ram_gb: int = 4, java_path: str = "") -> dict:
    slug = _slug(name)
    if loader not in LOADERS:
        raise ValueError("Неизвестный загрузчик Minecraft")
    if not re.fullmatch(r"\d{1,2}\.\d{1,2}(?:\.\d{1,3})?", str(minecraft_version)):
        raise ValueError("Некорректная версия Minecraft")
    ram = max(2, min(int(ram_gb), 16))
    index = _read_index()
    if slug in index["profiles"]:
        raise FileExistsError("Сборка с таким именем уже существует")
    folder = PROFILE_ROOT / slug
    if _is_reparse_point(folder):
        raise ValueError("Небезопасный путь игровой сборки")
    (folder / ".minecraft").mkdir(parents=True, exist_ok=False)
    item = {"name": str(name).strip()[:48], "minecraft_version": minecraft_version,
            "loader": loader, "ram_gb": ram, "java_path": str(java_path or ""), "created_at": __import__("datetime").datetime.now().isoformat(timespec="seconds")}
    index["profiles"][slug] = item
    try:
        _write_index(index)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return {"id": slug, **item, "game_dir": str(folder / ".minecraft")}


def _write_index(data: dict) -> None:
    _ensure_profile_root()
    fd, tmp = tempfile.mkstemp(prefix="profiles-", suffix=".tmp", dir=PROFILE_ROOT)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        if _is_reparse_point(PROFILE_INDEX):
            raise ValueError("Небезопасный файл индекса игровых сборок")
        Path(tmp).replace(PROFILE_INDEX)
    finally:
        Path(tmp).unlink(missing_ok=True)


def delete_profile(profile_id: str, *, permanent: bool = False) -> None:
    slug = _slug(profile_id)
    index = _read_index()
    if slug not in index["profiles"]:
        raise KeyError("Сборка не найдена")
    if _is_reparse_point(PROFILE_ROOT / slug):
        raise ValueError("Папка сборки является ссылкой или junction")
    target = (PROFILE_ROOT / slug).resolve()
    if target.parent != PROFILE_ROOT.resolve() or not target.is_dir():
        raise ValueError("Недопустимый путь сборки")
    trash = PROFILE_ROOT / "_trash"
    if _is_reparse_point(trash):
        raise ValueError("Небезопасная папка резервных копий")
    trash.mkdir(exist_ok=True)
    if trash.resolve().parent != PROFILE_ROOT.resolve():
        raise ValueError("Небезопасная папка резервных копий")
    staged = trash / f"{slug}-{uuid.uuid4().hex}"
    target.rename(staged)
    del index["profiles"][slug]
    try:
        _write_index(index)
    except Exception:
        staged.rename(target)
        raise
    if permanent:
        shutil.rmtree(staged)


def export_profile(profile_id: str, destination: str) -> None:
    slug = _slug(profile_id)
    profile = next((p for p in list_profiles() if p["id"] == slug), None)
    if not profile:
        raise KeyError("Сборка не найдена")
    root = PROFILE_ROOT / slug
    game = root / ".minecraft"
    if _is_reparse_point(root) or _is_reparse_point(game) or not game.is_dir():
        raise ValueError("Игровая папка сборки отсутствует или небезопасна")
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if _is_reparse_point(destination):
        raise ValueError("Нельзя сохранять архив через ссылку или junction")
    fd, temporary = tempfile.mkstemp(prefix="sparky-profile-", suffix=".part", dir=destination.parent)
    os.close(fd)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("sparky-profile.json", json.dumps(
                {k: profile[k] for k in ("name", "minecraft_version", "loader", "ram_gb", "java_path")},
                ensure_ascii=False, indent=2,
            ))
            count = 0
            total = 0
            for path in game.rglob("*"):
                if _is_reparse_point(path):
                    raise ValueError(f"Символические ссылки и junctions нельзя экспортировать: {path.name}")
                if path.is_file():
                    resolved = path.resolve()
                    if game.resolve() not in resolved.parents:
                        raise ValueError("Обнаружен файл за пределами игровой папки")
                    size = path.stat().st_size
                    count += 1
                    total += size
                    if count > MAX_PROFILE_FILES or total > MAX_PROFILE_BYTES or size > MAX_PROFILE_FILE_BYTES:
                        raise ValueError("Сборка превышает ограничения экспорта")
                    archive.write(path, (Path(".minecraft") / path.relative_to(game)).as_posix())
        with zipfile.ZipFile(temporary, "r") as archive:
            if archive.testzip():
                raise ValueError("Проверка созданного архива не пройдена")
        os.replace(temporary, destination)
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise


def import_profile(source: str, new_name: str | None = None) -> dict:
    with zipfile.ZipFile(source, "r") as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if not infos or len(names) > MAX_PROFILE_FILES or sum(i.file_size for i in infos) > MAX_PROFILE_BYTES:
            raise ValueError("Архив слишком большой или пустой")
        if any(i.file_size > MAX_PROFILE_FILE_BYTES for i in infos):
            raise ValueError("Файл внутри архива превышает допустимый размер")
        try:
            if archive.testzip():
                raise ValueError("Архив повреждён: проверка CRC не пройдена")
        except (OSError, zipfile.BadZipFile) as exc:
            raise ValueError("Архив повреждён или недоступен") from exc
        if len(names) != len(set(n.casefold().rstrip("/") for n in names)):
            raise ValueError("Архив содержит повторяющиеся имена файлов")
        for info in infos:
            # ZIP paths are POSIX-style by specification, but reject backslashes too:
            # on Windows they are path separators and can otherwise bypass POSIX checks.
            normalized_name = info.filename.replace("\\", "/")
            path = Path(normalized_name)
            unix_mode = (info.external_attr >> 16) & 0xFFFF
            if info.flag_bits & 0x1:
                raise ValueError("Зашифрованные ZIP-архивы не поддерживаются")
            if unix_mode and __import__("stat").S_ISLNK(unix_mode):
                raise ValueError("Символические ссылки в архиве запрещены")
            if path.is_absolute() or ".." in path.parts or (path.parts and ":" in path.parts[0]):
                raise ValueError("Архив содержит небезопасный путь")
            for part in normalized_name.rstrip("/").split("/"):
                if (not part or part.endswith((" ", ".")) or any(c in part for c in ':<>|?*"')
                        or any(ord(c) < 32 for c in part)
                        or part.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}):
                    raise ValueError("Недопустимое имя файла Windows")
            if normalized_name != info.filename:
                raise ValueError("Обратные косые черты в путях ZIP запрещены")
            if not (info.filename == "sparky-profile.json" or info.filename.startswith(".minecraft/")):
                raise ValueError("В архиве обнаружен неизвестный путь")
            if info.file_size > 512 * 1024**2 or (info.compress_size == 0 and info.file_size > 0):
                raise ValueError("Файл внутри архива превышает допустимый размер")
            if info.compress_size and info.file_size / info.compress_size > 200:
                raise ValueError("Подозрительно высокая степень сжатия файла")
        if "sparky-profile.json" not in names:
            raise ValueError("Это не архив профиля SPARKY")
        meta = json.loads(archive.read("sparky-profile.json").decode("utf-8"))
        if not isinstance(meta, dict):
            raise ValueError("Повреждены метаданные игровой сборки")
        created = create_profile(new_name or meta.get("name", "Imported"), meta.get("minecraft_version", "1.21.11"), meta.get("loader", "vanilla"), meta.get("ram_gb", 4), "")
        try:
            target_path = Path(created["game_dir"])
            if _is_reparse_point(target_path.parent) or _is_reparse_point(target_path):
                raise ValueError("Небезопасная папка для импорта сборки")
            target = target_path.resolve()
            for info in archive.infolist():
                if not info.filename.startswith(".minecraft/") or info.is_dir():
                    continue
                out = (target / Path(*Path(info.filename).parts[1:])).resolve()
                if target not in out.parents:
                    raise ValueError("Недопустимый путь в архиве")
                out.parent.mkdir(parents=True, exist_ok=True)
                if _is_reparse_point(out.parent) or out.exists() or _is_reparse_point(out):
                    raise ValueError("Путь импорта уже существует или небезопасен")
                with archive.open(info) as src, out.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
        except Exception:
            delete_profile(created["id"], permanent=True)
            raise
        return created


def verify_profile(profile_id: str) -> dict:
    """Check profile metadata and expected Minecraft directories without modifying files."""
    slug = _slug(profile_id)
    profile = next((item for item in list_profiles() if item["id"] == slug), None)
    if not profile:
        raise KeyError("Сборка не найдена")
    game_input = Path(profile["game_dir"])
    if _is_reparse_point(PROFILE_ROOT / slug) or _is_reparse_point(game_input):
        raise ValueError("Игровая папка сборки является ссылкой или junction")
    game = game_input.resolve()
    required = ["versions", "libraries", "assets"]
    present = {name: (game / name).is_dir() for name in required}
    missing = [name for name, exists in present.items() if not exists]
    return {
        "profile_id": slug,
        "ok": not missing,
        "game_dir": str(game),
        "directories": present,
        "missing": missing,
        "message": "Структура игровой папки выглядит корректно." if not missing else "Не найдены каталоги: " + ", ".join(missing),
    }


def ensure_server_profile(address: str, minecraft_version: str, loader: str, ram_gb: int = 4) -> dict:
    """Reuse a dedicated installation without changing existing user profiles."""
    from server_version import server_profile_id
    slug = server_profile_id(address, minecraft_version, loader)
    _ensure_profile_root()
    root = PROFILE_ROOT.resolve()
    folder = PROFILE_ROOT / slug
    game = folder / ".minecraft"
    if _is_reparse_point(folder) or _is_reparse_point(game) or folder.resolve().parent != root or game.resolve().parent != root / slug:
        raise ValueError("Небезопасная папка серверной сборки")
    existing = next((p for p in list_profiles() if p["id"] == slug), None)
    if existing is None:
        existing = create_profile(slug, minecraft_version, loader, ram_gb)
    if existing.get("minecraft_version") != minecraft_version or existing.get("loader") != loader:
        raise ValueError("Конфликт настроек серверной сборки")
    if not game.is_dir() or Path(existing["game_dir"]).resolve() != game.resolve():
        raise ValueError("Папка серверной сборки отсутствует или повреждена")
    return existing


def update_profile_settings(profile_id: str, *, ram_gb: int | None = None,
                            java_path: str | None = None) -> dict:
    """Safely update per-installation RAM and optional Java executable path."""
    slug = _slug(profile_id)
    index = _read_index()
    item = index["profiles"].get(slug)
    if not isinstance(item, dict):
        raise KeyError("Сборка не найдена")
    if ram_gb is not None:
        try:
            ram = int(ram_gb)
        except (TypeError, ValueError) as exc:
            raise ValueError("Некорректное количество ОЗУ") from exc
        if not 2 <= ram <= 16:
            raise ValueError("Для сборки можно выделить от 2 до 16 ГБ ОЗУ")
        item["ram_gb"] = ram
    if java_path is not None:
        candidate = str(java_path).strip()
        if candidate:
            java = Path(candidate).expanduser()
            if _is_reparse_point(java) or not java.is_file():
                raise ValueError("Указанный Java runtime не найден или небезопасен")
            item["java_path"] = str(java.resolve())
        else:
            item["java_path"] = ""
    index["profiles"][slug] = item
    _write_index(index)
    return {"id": slug, **item, "game_dir": str(PROFILE_ROOT / slug / ".minecraft")}


def clone_profile(profile_id: str, new_name: str) -> dict:
    """Create an independent staged copy; publish it only after every file is copied."""
    slug = _slug(profile_id)
    source_profile = next((item for item in list_profiles() if item["id"] == slug), None)
    if not source_profile:
        raise KeyError("Исходная сборка не найдена")
    new_slug = _slug(new_name)
    index = _read_index()
    if new_slug in index["profiles"]:
        raise FileExistsError("Сборка с таким именем уже существует")
    source_root = PROFILE_ROOT / slug
    source_game = source_root / ".minecraft"
    if (_is_reparse_point(source_root) or _is_reparse_point(source_game)
            or not source_game.is_dir()):
        raise ValueError("Исходная игровая папка отсутствует или небезопасна")
    destination_root = PROFILE_ROOT / new_slug
    if _is_reparse_point(destination_root) or destination_root.exists():
        raise FileExistsError("Папка для новой сборки уже существует")

    count = 0
    total = 0
    for current, dirs, files in os.walk(source_game, topdown=True, followlinks=False):
        current_path = Path(current)
        safe_dirs = []
        for name in dirs:
            child = current_path / name
            if _is_reparse_point(child):
                raise ValueError("Клонирование остановлено: найдена ссылка или junction")
            safe_dirs.append(name)
        dirs[:] = safe_dirs
        for name in files:
            child = current_path / name
            if _is_reparse_point(child) or not child.is_file():
                raise ValueError("Клонирование остановлено: найден небезопасный файл")
            size = child.stat().st_size
            count += 1
            total += size
            if count > MAX_PROFILE_FILES or total > MAX_PROFILE_BYTES or size > MAX_PROFILE_FILE_BYTES:
                raise ValueError("Сборка превышает ограничения клонирования")

    staging_root = PROFILE_ROOT / f".clone-{uuid.uuid4().hex}"
    staging_game = staging_root / ".minecraft"
    staging_game.mkdir(parents=True, exist_ok=False)
    published = False
    try:
        for current, dirs, files in os.walk(source_game, topdown=True, followlinks=False):
            current_path = Path(current)
            relative = current_path.relative_to(source_game)
            target_dir = staging_game / relative
            for name in dirs:
                child = current_path / name
                if _is_reparse_point(child):
                    raise ValueError("Клонирование остановлено: найдена ссылка или junction")
                (target_dir / name).mkdir(exist_ok=True)
            for name in files:
                source = current_path / name
                if _is_reparse_point(source) or not source.is_file():
                    raise ValueError("Клонирование остановлено: найден небезопасный файл")
                target = target_dir / name
                if target.exists() or _is_reparse_point(target):
                    raise ValueError("Целевой файл уже существует или небезопасен")
                shutil.copy2(source, target)

        metadata = {
            "name": str(new_name).strip()[:48],
            "minecraft_version": source_profile["minecraft_version"],
            "loader": source_profile["loader"],
            "ram_gb": source_profile.get("ram_gb", 4),
            "java_path": source_profile.get("java_path", ""),
            "created_at": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
            "cloned_from": slug,
        }
        if _is_reparse_point(destination_root) or destination_root.exists():
            raise FileExistsError("Папка для новой сборки появилась во время клонирования")
        staging_root.rename(destination_root)
        published = True
        index["profiles"][new_slug] = metadata
        _write_index(index)
    except Exception:
        shutil.rmtree(staging_root, ignore_errors=True)
        if published:
            shutil.rmtree(destination_root, ignore_errors=True)
        raise
    return {"id": new_slug, **metadata, "game_dir": str(destination_root / ".minecraft")}

