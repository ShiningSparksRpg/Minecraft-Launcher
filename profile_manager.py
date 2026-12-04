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
import tempfile
import zipfile
import uuid
from pathlib import Path

from config import GAME_DIR

PROFILE_ROOT = Path(GAME_DIR) / "profiles"
PROFILE_INDEX = PROFILE_ROOT / "profiles.json"
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
LOADERS = {"vanilla", "fabric", "forge", "neoforge", "quilt"}


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "-", str(value).strip().lower()).strip("-_")
    if not SLUG_RE.fullmatch(slug):
        raise ValueError("Название сборки должно содержать 1–32 символа: a-z, 0-9, _ или -")
    return slug


def _read_index() -> dict:
    PROFILE_ROOT.mkdir(parents=True, exist_ok=True)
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
    (folder / ".minecraft").mkdir(parents=True, exist_ok=False)
    item = {"name": str(name).strip()[:48], "minecraft_version": minecraft_version,
            "loader": loader, "ram_gb": ram, "java_path": str(java_path or ""), "created_at": __import__("datetime").datetime.now().isoformat(timespec="seconds")}
    index["profiles"][slug] = item
    _write_index(index)
    return {"id": slug, **item, "game_dir": str(folder / ".minecraft")}


def _write_index(data: dict) -> None:
    PROFILE_ROOT.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="profiles-", suffix=".tmp", dir=PROFILE_ROOT)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
        Path(tmp).replace(PROFILE_INDEX)
    finally:
        Path(tmp).unlink(missing_ok=True)


def delete_profile(profile_id: str, *, permanent: bool = False) -> None:
    slug = _slug(profile_id)
    index = _read_index()
    if slug not in index["profiles"]:
        raise KeyError("Сборка не найдена")
    # Restrict deletion to a direct child of PROFILE_ROOT.
    target = (PROFILE_ROOT / slug).resolve()
    if target.parent != PROFILE_ROOT.resolve():
        raise ValueError("Недопустимый путь сборки")
    if permanent:
        shutil.rmtree(target)
    else:
        trash = PROFILE_ROOT / "_trash"
        trash.mkdir(exist_ok=True)
        if trash.is_symlink() or trash.resolve().parent != PROFILE_ROOT.resolve():
            raise ValueError("Небезопасная папка резервных копий")
        target.rename(trash / f"{slug}-{uuid.uuid4().hex}")
    del index["profiles"][slug]
    _write_index(index)


def export_profile(profile_id: str, destination: str) -> None:
    slug = _slug(profile_id)
    profile = next((p for p in list_profiles() if p["id"] == slug), None)
    if not profile:
        raise KeyError("Сборка не найдена")
    root = PROFILE_ROOT / slug
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("sparky-profile.json", json.dumps({k: profile[k] for k in ("name", "minecraft_version", "loader", "ram_gb", "java_path")}, ensure_ascii=False, indent=2))
        game = root / ".minecraft"
        if game.exists():
            for path in game.rglob("*"):
                # Never follow symlinks while exporting a profile: a crafted local
                # symlink must not cause files outside the game directory to leak.
                if path.is_symlink():
                    raise ValueError(f"Символические ссылки нельзя экспортировать: {path.name}")
                if path.is_file():
                    resolved = path.resolve()
                    if game.resolve() not in resolved.parents:
                        raise ValueError("Обнаружен файл за пределами игровой папки")
                    archive.write(path, (Path(".minecraft") / path.relative_to(game)).as_posix())


def import_profile(source: str, new_name: str | None = None) -> dict:
    with zipfile.ZipFile(source, "r") as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if len(names) > 10000 or sum(i.file_size for i in infos) > 2 * 1024**3:
            raise ValueError("Архив слишком большой")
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
            target = Path(created["game_dir"]).resolve()
            for info in archive.infolist():
                if not info.filename.startswith(".minecraft/") or info.is_dir():
                    continue
                out = (target / Path(*Path(info.filename).parts[1:])).resolve()
                if target not in out.parents:
                    raise ValueError("Недопустимый путь в архиве")
                out.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as src, out.open("wb") as dst:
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
    game = Path(profile["game_dir"]).resolve()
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
    root = PROFILE_ROOT.resolve()
    folder = PROFILE_ROOT / slug
    game = folder / ".minecraft"
    if folder.is_symlink() or game.is_symlink() or folder.resolve().parent != root or game.resolve().parent != root / slug:
        raise ValueError("Небезопасная папка серверной сборки")
    existing = next((p for p in list_profiles() if p["id"] == slug), None)
    if existing is None:
        existing = create_profile(slug, minecraft_version, loader, ram_gb)
    if existing.get("minecraft_version") != minecraft_version or existing.get("loader") != loader:
        raise ValueError("Конфликт настроек серверной сборки")
    if not game.is_dir() or Path(existing["game_dir"]).resolve() != game.resolve():
        raise ValueError("Папка серверной сборки отсутствует или повреждена")
    return existing
