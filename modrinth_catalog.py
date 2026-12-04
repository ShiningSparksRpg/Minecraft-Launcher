"""Safe Modrinth catalog, compatible-version selection and one-click .mrpack install.

Only Modrinth's public API and its official CDN are trusted. Downloads are
verified before any target files are changed. Mods are data archives and are
never executed by the launcher.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

import requests

API = "https://api.modrinth.com/v2"
API_HOST = "api.modrinth.com"
CDN_HOST = "cdn.modrinth.com"
LOADERS = {"fabric", "forge", "neoforge", "quilt"}
MAX_RESULTS = 30
MAX_MODPACK_FILES = 1000
MAX_MODPACK_BYTES = 1024 * 1024 * 1024
MAX_SINGLE_FILE = 250 * 1024 * 1024
MAX_INDEX_BYTES = 2 * 1024 * 1024
USER_AGENT = "SparkyLauncher/1.0.1 (modrinth integration)"
_SEARCH_CACHE: dict[tuple, tuple[float, list[dict]]] = {}
SEARCH_CACHE_TTL = 60.0
MAX_SEARCH_CACHE = 32


class ModrinthError(ValueError):
    """Invalid, incompatible or unsafe Modrinth content."""


def _get_json(url: str, *, params=None) -> object:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != API_HOST or parsed.username or parsed.password:
        raise ModrinthError("Запрос заблокирован: недоверенный адрес Modrinth API")
    try:
        response = requests.get(url, params=params, timeout=(8, 25),
                                headers={"User-Agent": USER_AGENT},
                                allow_redirects=False)
        if response.status_code != 200:
            raise ModrinthError(f"Modrinth API вернул HTTP {response.status_code}")
        if len(response.content) > MAX_INDEX_BYTES:
            raise ModrinthError("Ответ каталога слишком большой")
        return response.json()
    except requests.RequestException as exc:
        raise ModrinthError(f"Не удалось подключиться к каталогу модов: {exc}") from exc
    except (ValueError, json.JSONDecodeError) as exc:
        raise ModrinthError("Каталог вернул некорректный JSON") from exc


def _compatible(version: dict, minecraft_version: str, loader: str) -> bool:
    return (
        isinstance(version, dict)
        and minecraft_version in version.get("game_versions", [])
        and loader in version.get("loaders", [])
    )


def search_mods(query: str, minecraft_version: str, loader: str,
                limit: int = 20) -> list[dict]:
    """Search only projects that publish a version for the selected profile."""
    query = str(query).strip()
    if not query or len(query) > 100:
        raise ModrinthError("Введите название мода (до 100 символов)")
    if loader not in LOADERS:
        raise ModrinthError("Каталог модов доступен для Fabric, Forge, NeoForge и Quilt")
    if not re.fullmatch(r"\d{1,2}\.\d{1,2}(?:\.\d{1,3})?", str(minecraft_version)):
        raise ModrinthError("Некорректная версия Minecraft")
    limit = max(1, min(int(limit), MAX_RESULTS))
    cache_key = (query.casefold(), minecraft_version, loader, limit)
    cached = _SEARCH_CACHE.get(cache_key)
    now = time.monotonic()
    if cached and now - cached[0] <= SEARCH_CACHE_TTL:
        return copy.deepcopy(cached[1])
    params = {
        "query": query,
        "limit": limit,
        "facets": json.dumps([["project_type:mod"], [f"versions:{minecraft_version}"]]),
    }
    data = _get_json(f"{API}/search", params=params)
    hits = data.get("hits", []) if isinstance(data, dict) else []
    results = []
    for hit in hits:
        if not isinstance(hit, dict) or hit.get("project_type") != "mod":
            continue
        loaders = hit.get("loaders", [])
        game_versions = hit.get("versions", [])
        if loaders and loader not in loaders and not (loader == "quilt" and "fabric" in loaders):
            continue
        if game_versions and minecraft_version not in game_versions:
            continue
        results.append({
            "project_id": hit.get("project_id"),
            "slug": hit.get("slug", ""),
            "title": hit.get("title", hit.get("slug", "Mod")),
            "description": str(hit.get("description", ""))[:240],
            "downloads": int(hit.get("downloads", 0) or 0),
            "icon_url": hit.get("icon_url"),
            "compatible": True,
        })
    if len(_SEARCH_CACHE) >= MAX_SEARCH_CACHE:
        expired = [key for key, value in _SEARCH_CACHE.items() if now - value[0] > SEARCH_CACHE_TTL]
        for key in expired:
            _SEARCH_CACHE.pop(key, None)
        if len(_SEARCH_CACHE) >= MAX_SEARCH_CACHE:
            _SEARCH_CACHE.pop(next(iter(_SEARCH_CACHE)))
    _SEARCH_CACHE[cache_key] = (now, copy.deepcopy(results))
    return results


def compatible_versions(project_id: str, minecraft_version: str, loader: str) -> list[dict]:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", str(project_id)):
        raise ModrinthError("Некорректный идентификатор проекта")
    if loader not in LOADERS:
        raise ModrinthError("Неизвестный загрузчик")
    data = _get_json(f"{API}/project/{project_id}/version", params={
        "game_versions": json.dumps([minecraft_version]),
        "loaders": json.dumps([loader]),
    })
    if not isinstance(data, list):
        raise ModrinthError("Некорректный список версий мода")
    return [v for v in data if _compatible(v, minecraft_version, loader)]


def _select_jar(version: dict) -> dict:
    files = version.get("files", [])
    candidates = [
        f for f in files if isinstance(f, dict)
        and isinstance(f.get("filename"), str)
        and f["filename"].lower().endswith(".jar")
        and isinstance(f.get("url"), str)
        and isinstance(f.get("hashes"), dict)
        and (f["hashes"].get("sha512") or f["hashes"].get("sha1"))
    ]
    if not candidates:
        raise ModrinthError("У совместимой версии нет проверяемого JAR-файла")
    return next((f for f in candidates if f.get("primary")), candidates[0])


def _is_reparse(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return path.is_symlink() or bool(
        getattr(info, "st_file_attributes", 0) &
        getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    )


def _safe_rel(value: str) -> PurePosixPath:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise ModrinthError("В модпаке обнаружен некорректный путь")
    raw_parts = value.split("/")
    path = PurePosixPath(value)
    if (path.is_absolute() or not raw_parts
            or any(part in ("", ".", "..") for part in raw_parts)
            or any(part in ("", ".", "..") for part in path.parts)):
        raise ModrinthError("Модпак пытается выйти за пределы игровой папки")
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
    for part in path.parts:
        if (part.endswith((" ", ".")) or any(c in part for c in '<>:"|?*')
                or any(ord(c) < 32 for c in part)
                or part.split(".")[0].upper() in reserved):
            raise ModrinthError("Модпак содержит недопустимое имя файла Windows")
    return path


def _download_verified(url: str, hashes: dict, max_bytes: int = MAX_SINGLE_FILE) -> bytes:
    parsed = urlparse(url if isinstance(url, str) else "")
    if (parsed.scheme != "https" or parsed.hostname != CDN_HOST
            or parsed.username or parsed.password or parsed.fragment):
        raise ModrinthError("Загрузка разрешена только с официального CDN Modrinth")
    expected = {}
    for algorithm in ("sha512", "sha1"):
        value = hashes.get(algorithm) if isinstance(hashes, dict) else None
        if value:
            if not re.fullmatch(r"[a-fA-F0-9]{%s}" % (128 if algorithm == "sha512" else 40), str(value)):
                raise ModrinthError("Некорректная контрольная сумма файла")
            expected[algorithm] = str(value).lower()
    if not expected:
        raise ModrinthError("Файл не содержит SHA-512 или SHA-1")
    digesters = {name: hashlib.new(name) for name in expected}
    data = bytearray()
    try:
        with requests.get(url, timeout=(10, 60), headers={"User-Agent": USER_AGENT},
                          stream=True, allow_redirects=False) as response:
            if response.status_code != 200:
                raise ModrinthError(f"CDN Modrinth вернул HTTP {response.status_code}")
            length = response.headers.get("Content-Length")
            if length and (not length.isdigit() or int(length) > max_bytes):
                raise ModrinthError("Файл превышает допустимый размер")
            for chunk in response.iter_content(1024 * 256):
                if not chunk:
                    continue
                data.extend(chunk)
                if len(data) > max_bytes:
                    raise ModrinthError("Файл превышает допустимый размер")
                for digester in digesters.values():
                    digester.update(chunk)
    except requests.RequestException as exc:
        raise ModrinthError(f"Не удалось загрузить файл Modrinth: {exc}") from exc
    if any(digesters[name].hexdigest() != value for name, value in expected.items()):
        raise ModrinthError("SHA-512/SHA-1 не совпадает: файл отклонён")
    return bytes(data)


def _resolve_version(version: dict, minecraft_version: str, loader: str,
                    visited_projects: set[str], visited_versions: set[str],
                    planned: dict[str, tuple[dict, bytes]]) -> None:
    version_id = version.get("id")
    if isinstance(version_id, str):
        if version_id in visited_versions:
            return
        visited_versions.add(version_id)
    for dependency in version.get("dependencies", []):
        if not isinstance(dependency, dict) or dependency.get("dependency_type") != "required":
            continue
        dep_project = dependency.get("project_id")
        if dep_project:
            _resolve_project(dep_project, minecraft_version, loader, visited_projects, visited_versions, planned)
        elif dependency.get("version_id"):
            dep_version_id = dependency["version_id"]
            if not isinstance(dep_version_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", dep_version_id):
                raise ModrinthError("Некорректный ID обязательной версии")
            dep_version = _get_json(f"{API}/version/{dep_version_id}")
            if not _compatible(dep_version, minecraft_version, loader):
                raise ModrinthError("Обязательная зависимость несовместима с выбранной сборкой")
            _resolve_version(dep_version, minecraft_version, loader, visited_projects, visited_versions, planned)
        else:
            raise ModrinthError("У обязательной зависимости отсутствует идентификатор")
    _add_version_file(version, planned)


def _resolve_project(project_id: str, minecraft_version: str, loader: str,
                     visited_projects: set[str], visited_versions: set[str],
                     planned: dict[str, tuple[dict, bytes]]) -> None:
    if not isinstance(project_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", project_id):
        raise ModrinthError("Некорректный идентификатор обязательного проекта")
    if project_id in visited_projects:
        return
    if len(visited_projects) >= 50:
        raise ModrinthError("Слишком много обязательных зависимостей")
    visited_projects.add(project_id)
    versions = compatible_versions(project_id, minecraft_version, loader)
    if not versions:
        raise ModrinthError(f"Для обязательной зависимости {project_id} нет совместимой версии")
    _resolve_version(versions[0], minecraft_version, loader, visited_projects, visited_versions, planned)


def _add_version_file(version: dict, planned: dict[str, tuple[dict, bytes]]) -> None:
    file_info = _select_jar(version)
    name = Path(file_info["filename"]).name
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,180}\.jar", name, re.I):
        raise ModrinthError("Некорректное имя JAR в каталоге")
    key = name.casefold()
    if key in planned:
        if planned[key][0]["hashes"] != file_info["hashes"]:
            raise ModrinthError("Две зависимости используют одинаковое имя файла с разным содержимым")
        return
    data = _download_verified(file_info["url"], file_info["hashes"])
    planned[key] = ({"filename": name, "hashes": file_info["hashes"]}, data)


def install_catalog_mod(project_id: str, game_dir: str | Path,
                        minecraft_version: str, loader: str) -> dict:
    """Install a compatible Modrinth project and its required dependencies atomically."""
    if loader not in LOADERS:
        raise ModrinthError("Неизвестный загрузчик")
    planned: dict[str, tuple[dict, bytes]] = {}
    _resolve_project(project_id, minecraft_version, loader, set(), set(), planned)
    return _commit_files(game_dir, {f"mods/{item['filename']}": data for item, data in planned.values()})


def _commit_files(game_dir: str | Path, files: dict[str, bytes]) -> dict:
    root = Path(game_dir).expanduser()
    if _is_reparse(root) or not root.is_dir():
        raise ModrinthError("Игровая папка отсутствует или небезопасна")
    targets = []
    total = sum(len(data) for data in files.values())
    if len(files) > MAX_MODPACK_FILES or total > MAX_MODPACK_BYTES:
        raise ModrinthError("Пакет превышает ограничения установки")
    normalized_paths = set()
    for relative, data in files.items():
        rel = _safe_rel(relative)
        key = rel.as_posix().casefold()
        if any(key == old or key.startswith(old + "/") or old.startswith(key + "/")
               for old in normalized_paths):
            raise ModrinthError("Пакет содержит повторяющиеся или конфликтующие пути")
        normalized_paths.add(key)
        target = root.joinpath(*rel.parts)
        cursor = root
        for part in rel.parts[:-1]:
            cursor = cursor / part
            if _is_reparse(cursor) or (cursor.exists() and not cursor.is_dir()):
                raise ModrinthError("Целевой путь содержит ссылку или не является папкой")
        if _is_reparse(target) or (target.exists() and not target.is_file()):
            raise ModrinthError("Целевой файл является ссылкой или каталогом")
        if target.exists():
            raise FileExistsError(f"Файл уже существует, перезапись запрещена: {target.name}")
        targets.append((target, data))
    staged = []
    installed = []
    try:
        for target, data in targets:
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, temp = tempfile.mkstemp(prefix=".sparky-download-", suffix=".part", dir=target.parent)
            staged.append((Path(temp), target))
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        for temp, target in staged:
            if target.exists() or _is_reparse(target):
                raise FileExistsError(f"Файл появился во время установки: {target.name}")
            os.replace(temp, target)
            installed.append(target)
    except Exception:
        for target in reversed(installed):
            target.unlink(missing_ok=True)
        raise
    finally:
        for temp, _ in staged:
            temp.unlink(missing_ok=True)
    return {"installed_files": len(installed), "bytes": total, "files": [p.name for p in installed]}


def install_modrinth_modpack(archive_path: str | Path, game_dir: str | Path,
                             minecraft_version: str, loader: str) -> dict:
    """Install required files and safe overrides from a Modrinth .mrpack archive."""
    if loader not in LOADERS:
        raise ModrinthError("Выбранный загрузчик не поддерживается")
    archive_path = Path(archive_path)
    if archive_path.is_symlink() or not archive_path.is_file():
        raise ModrinthError("Файл модпака отсутствует или небезопасен")
    if archive_path.stat().st_size > MAX_MODPACK_BYTES:
        raise ModrinthError("Архив модпака слишком большой")
    planned: dict[str, bytes] = {}
    try:
        with zipfile.ZipFile(archive_path, "r") as archive:
            infos = archive.infolist()
            if not infos or len(infos) > MAX_MODPACK_FILES * 3:
                raise ModrinthError("Модпак повреждён или содержит слишком много файлов")
            names = [item.filename for item in infos]
            if len({name.casefold() for name in names}) != len(names):
                raise ModrinthError("В модпаке есть повторяющиеся пути с учётом регистра Windows")
            unpacked_size = sum(item.file_size for item in infos)
            if unpacked_size > MAX_MODPACK_BYTES:
                raise ModrinthError("Распакованный архив модпака превышает допустимый размер")
            for info in infos:
                _safe_rel(info.filename.rstrip("/"))
                mode = (info.external_attr >> 16) & 0xFFFF
                if (stat.S_ISLNK(mode) or info.file_size > MAX_SINGLE_FILE
                        or (info.compress_size == 0 and info.file_size > 0)
                        or (info.compress_size and info.file_size / info.compress_size > 200)):
                    raise ModrinthError("В модпаке обнаружена ссылка или подозрительно большой файл")
            if archive.testzip():
                raise ModrinthError("Модпак повреждён: проверка CRC не пройдена")
            if "modrinth.index.json" not in names:
                raise ModrinthError("Это не Modrinth-модпак (.mrpack)")
            raw = archive.read("modrinth.index.json")
            if len(raw) > MAX_INDEX_BYTES:
                raise ModrinthError("Индекс модпака слишком большой")
            index = json.loads(raw.decode("utf-8"))
            if not isinstance(index, dict) or index.get("formatVersion") != 1 or index.get("game") != "minecraft":
                raise ModrinthError("Неподдерживаемый формат Modrinth-модпака")
            dependencies = index.get("dependencies", {})
            if not isinstance(dependencies, dict) or dependencies.get("minecraft") != minecraft_version:
                raise ModrinthError("Модпак предназначен для другой версии Minecraft")
            pack_loaders = dependencies.get("fabric-loader") and {"fabric"} or set()
            pack_loaders |= {"forge"} if dependencies.get("forge") else set()
            pack_loaders |= {"neoforge"} if dependencies.get("neoforge") else set()
            pack_loaders |= {"quilt"} if dependencies.get("quilt-loader") else set()
            if pack_loaders and loader not in pack_loaders:
                raise ModrinthError("Модпак несовместим с выбранным загрузчиком")
            entries = index.get("files", [])
            if not isinstance(entries, list) or len(entries) > MAX_MODPACK_FILES:
                raise ModrinthError("Некорректный список файлов модпака")
            total = 0
            for item in entries:
                if not isinstance(item, dict):
                    raise ModrinthError("Некорректная запись файла модпака")
                env = item.get("env", {})
                if not isinstance(env, dict):
                    raise ModrinthError("Некорректные параметры окружения файла модпака")
                if env.get("client") in {"unsupported", "optional"}:
                    continue
                relative = _safe_rel(item.get("path"))
                downloads = item.get("downloads", [])
                hashes = item.get("hashes", {})
                if not isinstance(downloads, list) or not downloads or not isinstance(downloads[0], str) or not isinstance(hashes, dict):
                    raise ModrinthError("Файл модпака не содержит адреса или контрольной суммы")
                data = _download_verified(downloads[0], hashes)
                total += len(data)
                if total > MAX_MODPACK_BYTES:
                    raise ModrinthError("Распакованный модпак превышает допустимый размер")
                planned[relative.as_posix()] = data
            # Apply common overrides first, then client-specific overrides on top.
            for override_prefix in ("overrides/", "client-overrides/"):
                for info in infos:
                    if not info.filename.startswith(override_prefix) or info.is_dir():
                        continue
                    relative = _safe_rel(info.filename[len(override_prefix):])
                    data = archive.read(info)
                    total += len(data)
                    if total > MAX_MODPACK_BYTES:
                        raise ModrinthError("Распакованный модпак превышает допустимый размер")
                    planned[relative.as_posix()] = data
        if not planned:
            raise ModrinthError("Модпак не содержит клиентских файлов")
        return _commit_files(game_dir, planned)
    except (OSError, zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError, KeyError) as exc:
        if isinstance(exc, ModrinthError):
            raise
        raise ModrinthError("Не удалось прочитать или установить Modrinth-модпак") from exc
