"""Safe Modrinth add-on and local resource-pack management for SPARKY LAUNCHER."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import requests

from config import GAME_DIR, GAME_VERSION

API = "https://api.modrinth.com/v2"
USER_AGENT = "SparkyLauncher/0.9.0 (Windows; Minecraft launcher)"
_ALLOWED_HOSTS = {"cdn.modrinth.com", "github.com", "objects.githubusercontent.com"}
_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{2,64}$")


def _game_dir() -> Path:
    return Path(GAME_DIR).resolve()


def _is_reparse_point(path: Path) -> bool:
    """Detect symlinks and Windows reparse points without following the target."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    attributes = getattr(info, "st_file_attributes", 0)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    return path.is_symlink() or bool(attributes & reparse_flag)


def _mod_dir(game_dir=None) -> Path:
    root = Path(game_dir).expanduser() if game_dir else _game_dir()
    root.mkdir(parents=True, exist_ok=True)
    path = root / "mods"
    if _is_reparse_point(path):
        raise ValueError("Папка модов является символической ссылкой")
    path.mkdir(parents=True, exist_ok=True)
    return path


def _request(url: str, **kwargs):
    headers = dict(kwargs.pop("headers", {}))
    headers["User-Agent"] = USER_AGENT
    return requests.get(url, headers=headers, timeout=(10, 45), **kwargs)


def search_modrinth_mods(query: str = "", loader: str = "fabric", game_version: str = GAME_VERSION, limit: int = 20):
    """Return Modrinth mod projects compatible with selected loader and MC version."""
    loader = loader.lower().strip()
    if loader not in {"fabric", "forge", "neoforge", "quilt"}:
        raise ValueError("Неподдерживаемый загрузчик модов")
    facets = [["project_type:mod"], [f"versions:{game_version}"], [f"categories:{loader}"]]
    response = _request(f"{API}/search", params={"query": query[:100], "facets": json.dumps(facets), "limit": max(1, min(limit, 50))})
    response.raise_for_status()
    data = response.json()
    hits = data.get("hits", [])
    return [{
        "project_id": item.get("project_id"),
        "title": item.get("title", "Без названия"),
        "description": item.get("description", ""),
        "downloads": item.get("downloads", 0),
        "slug": item.get("slug", ""),
        "icon_url": item.get("icon_url", ""),
    } for item in hits if _ID_RE.fullmatch(str(item.get("project_id", "")))]


def install_modrinth_mod(project_id: str, loader: str = "fabric", game_version: str = GAME_VERSION, game_dir=None):
    """Download a compatible mod atomically after verifying its SHA-512 digest."""
    if not _ID_RE.fullmatch(str(project_id)):
        raise ValueError("Некорректный идентификатор проекта Modrinth")
    if loader not in {"fabric", "forge", "neoforge", "quilt"}:
        raise ValueError("Неизвестный загрузчик модов")
    response = _request(f"{API}/project/{project_id}/version", params={"game_versions": json.dumps([game_version]), "loaders": json.dumps([loader])})
    response.raise_for_status()
    versions = response.json()
    selected = next((v for v in versions if loader in v.get("loaders", []) and game_version in v.get("game_versions", [])), None)
    if not selected:
        raise ValueError("Для выбранной версии Minecraft совместимый мод не найден")
    files = selected.get("files", [])
    chosen = next((f for f in files if f.get("primary")), files[0] if files else None)
    if not chosen:
        raise ValueError("У версии мода отсутствует файл")
    filename = chosen.get("filename", "")
    if Path(filename).name != filename or not filename.lower().endswith(".jar"):
        raise ValueError("Недопустимое имя файла мода")
    parsed = urlparse(chosen.get("url", ""))
    if parsed.scheme != "https" or parsed.hostname not in _ALLOWED_HOSTS:
        raise ValueError("Недоверенный адрес загрузки")
    expected = chosen.get("hashes", {}).get("sha512")
    if not expected or not re.fullmatch(r"[a-fA-F0-9]{128}", expected):
        raise ValueError("Modrinth не предоставил корректную SHA-512 контрольную сумму")

    folder = _mod_dir(game_dir)
    destination = folder / filename
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Мод с таким именем уже установлен. Удалите старую версию перед заменой.")
    fd, temp_name = tempfile.mkstemp(prefix=".sparky-mod-", suffix=".part", dir=folder)
    digest = hashlib.sha512()
    try:
        with os.fdopen(fd, "wb") as output:
            with _request(parsed.geturl(), stream=True, allow_redirects=False) as download:
                download.raise_for_status()
                if download.status_code != 200:
                    raise ValueError("Неожиданный ответ сервера загрузки")
                total = 0
                for chunk in download.iter_content(65536):
                    if chunk:
                        total += len(chunk)
                        if total > 300 * 1024 * 1024:
                            raise ValueError("Файл превышает допустимый размер 300 МБ")
                        output.write(chunk)
                        digest.update(chunk)
            output.flush()
            os.fsync(output.fileno())
        if digest.hexdigest().lower() != expected.lower():
            raise ValueError("Контрольная сумма мода не совпадает")
        os.replace(temp_name, destination)
    finally:
        if os.path.exists(temp_name):
            os.remove(temp_name)
    return {"filename": filename, "path": str(destination), "version": selected.get("version_number", "")}


def list_installed_mods(game_dir=None):
    folder = _mod_dir(game_dir)
    result = []
    for path in sorted(folder.glob("*.jar"), key=lambda p: p.name.lower()):
        try:
            if path.is_symlink() or not path.is_file():
                continue
            stat = path.stat()
            result.append({"name": path.name, "size": stat.st_size, "modified": stat.st_mtime})
        except OSError:
            continue
    return result


def remove_installed_mod(filename: str, game_dir=None):
    """Remove only a direct .jar child of the launcher's mods directory."""
    if not filename or Path(filename).name != filename or not filename.lower().endswith(".jar"):
        raise ValueError("Недопустимое имя файла")
    folder = _mod_dir(game_dir)
    target = folder / filename
    if _is_reparse_point(target) or (os.path.lexists(target) and not target.is_file()):
        raise ValueError("Нельзя удалять мод через символическую ссылку или reparse point")
    if target.parent != folder or not target.is_file():
        raise FileNotFoundError("Мод не найден")
    target.unlink()
    return True


def list_resourcepacks(game_dir=None):
    folder = (Path(game_dir).resolve() if game_dir else _game_dir()) / "resourcepacks"
    folder.mkdir(parents=True, exist_ok=True)
    return sorted([p.name for p in folder.iterdir() if p.is_file() and p.suffix.lower() in {".zip", ".mcpack"}], key=str.lower)


def list_shaders(game_dir=None):
    folder = (Path(game_dir).resolve() if game_dir else _game_dir()) / "shaderpacks"
    folder.mkdir(parents=True, exist_ok=True)
    return sorted([p.name for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".zip"], key=str.lower)


def installed_minecraft_versions(game_dir=None):
    """Read installed versions through minecraft-launcher-lib; return safe display records."""
    try:
        import minecraft_launcher_lib as mclib
        records = mclib.utils.get_installed_versions(str(Path(game_dir).resolve() if game_dir else _game_dir()))
        return [{"id": str(item.get("id", "")), "type": str(item.get("type", "custom"))} for item in records if item.get("id")]
    except Exception:
        return []
