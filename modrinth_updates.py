"""Safe update tracking for mods installed from the Modrinth catalog.

Only files recorded by Sparky Launcher are eligible for automatic updates.
A local SHA-256 check prevents overwriting user-edited or replaced JAR files.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path

import modrinth_catalog as catalog

MANIFEST_NAME = ".sparky-modrinth-installed.json"
MAX_TRACKED_PROJECTS = 500


class ModrinthUpdateError(ValueError):
    """An update cannot be applied safely."""


def _is_reparse(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return path.is_symlink() or bool(
        getattr(info, "st_file_attributes", 0) &
        getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    )


def _root(game_dir: str | Path) -> Path:
    root = Path(game_dir).expanduser()
    if _is_reparse(root) or not root.is_dir():
        raise ModrinthUpdateError("Игровая папка отсутствует или небезопасна")
    return root


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _manifest_path(root: Path) -> Path:
    path = root / MANIFEST_NAME
    if _is_reparse(path) or (path.exists() and not path.is_file()):
        raise ModrinthUpdateError("Файл списка Modrinth-модов небезопасен")
    return path


def _read_manifest(root: Path) -> dict:
    path = _manifest_path(root)
    if not path.exists():
        return {"schema": 1, "projects": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ModrinthUpdateError("Не удалось прочитать список установленных Modrinth-модов") from exc
    if not isinstance(data, dict) or data.get("schema") != 1 or not isinstance(data.get("projects"), dict):
        raise ModrinthUpdateError("Список Modrinth-модов имеет неподдерживаемый формат")
    if len(data["projects"]) > MAX_TRACKED_PROJECTS:
        raise ModrinthUpdateError("В списке слишком много Modrinth-проектов")
    return data


def _write_manifest(root: Path, data: dict) -> None:
    destination = _manifest_path(root)
    fd, temporary = tempfile.mkstemp(prefix=".sparky-modrinth-", suffix=".tmp", dir=root)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        if _is_reparse(destination):
            raise ModrinthUpdateError("Файл списка Modrinth-модов стал небезопасным")
        os.replace(temporary, destination)
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise


def record_modrinth_install(game_dir: str | Path, project_id: str, title: str,
                            minecraft_version: str, loader: str,
                            installed_files: list[str]) -> dict:
    """Track only the primary JAR from a successful catalog installation."""
    root = _root(game_dir)
    if loader not in catalog.LOADERS or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", str(project_id)):
        raise ModrinthUpdateError("Некорректный Modrinth-проект или загрузчик")
    versions = catalog.compatible_versions(project_id, minecraft_version, loader)
    if not versions:
        raise ModrinthUpdateError("Не удалось определить установленную версию Modrinth-мода")
    version = max(versions, key=lambda item: str(item.get("date_published", "")))
    file_info = catalog._select_jar(version)
    filename = Path(file_info["filename"]).name
    if filename not in installed_files or not re.fullmatch(r"[A-Za-z0-9_.-]{1,180}\.jar", filename, re.I):
        raise ModrinthUpdateError("Основной JAR проекта не найден среди установленных файлов")
    target = root / "mods" / filename
    mods = root / "mods"
    if _is_reparse(mods) or _is_reparse(target) or not target.is_file():
        raise ModrinthUpdateError("Установленный JAR отсутствует или небезопасен")
    data = _read_manifest(root)
    data["projects"][project_id] = {
        "title": str(title)[:120],
        "minecraft_version": minecraft_version,
        "loader": loader,
        "version_id": str(version.get("id", "")),
        "filename": filename,
        "sha256": _sha256(target),
    }
    _write_manifest(root, data)
    return data["projects"][project_id]


def check_modrinth_updates(game_dir: str | Path) -> list[dict]:
    """Check tracked projects without changing any local files."""
    root = _root(game_dir)
    manifest = _read_manifest(root)
    results = []
    for project_id, item in sorted(manifest["projects"].items()):
        if not isinstance(item, dict):
            continue
        filename = item.get("filename", "")
        if not isinstance(filename, str) or Path(filename).name != filename or not filename.lower().endswith(".jar"):
            results.append({"project_id": project_id, "title": item.get("title", project_id), "status": "invalid_record"})
            continue
        target = root / "mods" / filename
        if _is_reparse(root / "mods") or _is_reparse(target) or not target.is_file():
            results.append({"project_id": project_id, "title": item.get("title", project_id), "status": "missing"})
            continue
        if _sha256(target) != item.get("sha256"):
            results.append({"project_id": project_id, "title": item.get("title", project_id), "status": "modified"})
            continue
        versions = catalog.compatible_versions(project_id, item["minecraft_version"], item["loader"])
        if not versions:
            results.append({"project_id": project_id, "title": item.get("title", project_id), "status": "no_compatible_release"})
            continue
        latest = max(versions, key=lambda version: str(version.get("date_published", "")))
        latest_id = str(latest.get("id", ""))
        results.append({
            "project_id": project_id,
            "title": item.get("title", project_id),
            "status": "update_available" if latest_id and latest_id != item.get("version_id") else "up_to_date",
            "current_version": item.get("version_id", ""),
            "latest_version": latest_id,
            "filename": filename,
        })
    return results


def update_modrinth_project(game_dir: str | Path, project_id: str) -> dict:
    """Update one tracked JAR atomically; refuse local edits and filename changes."""
    root = _root(game_dir)
    manifest = _read_manifest(root)
    item = manifest["projects"].get(project_id)
    if not isinstance(item, dict):
        raise ModrinthUpdateError("Этот мод не установлен через каталог Sparky")
    filename = item.get("filename", "")
    if not isinstance(filename, str) or Path(filename).name != filename or not re.fullmatch(r"[A-Za-z0-9_.-]{1,180}\.jar", filename, re.I):
        raise ModrinthUpdateError("В списке Modrinth-модов обнаружено небезопасное имя файла")
    mods = root / "mods"
    target = mods / filename
    if _is_reparse(mods) or _is_reparse(target) or not target.is_file():
        raise ModrinthUpdateError("Установленный JAR отсутствует или небезопасен")
    if _sha256(target) != item.get("sha256"):
        raise ModrinthUpdateError("Файл мода изменён вручную. Автообновление отменено, чтобы сохранить ваши изменения.")
    versions = catalog.compatible_versions(project_id, item["minecraft_version"], item["loader"])
    if not versions:
        raise ModrinthUpdateError("Для выбранной версии Minecraft нет совместимого обновления")
    latest = max(versions, key=lambda version: str(version.get("date_published", "")))
    latest_id = str(latest.get("id", ""))
    if not latest_id or latest_id == item.get("version_id"):
        return {"updated": False, "filename": target.name}
    file_info = catalog._select_jar(latest)
    filename = Path(file_info["filename"]).name
    if filename != target.name:
        raise ModrinthUpdateError("Modrinth изменил имя JAR. Для безопасности выполните ручную переустановку мода.")
    payload = catalog._download_verified(file_info["url"], file_info["hashes"])
    fd, temporary = tempfile.mkstemp(prefix=".sparky-mod-update-", suffix=".part", dir=mods)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        if _is_reparse(target) or not target.is_file() or _sha256(target) != item.get("sha256"):
            raise ModrinthUpdateError("Файл мода изменился во время обновления")
        os.replace(temporary, target)
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise
    item["version_id"] = latest_id
    item["sha256"] = _sha256(target)
    manifest["projects"][project_id] = item
    _write_manifest(root, manifest)
    return {"updated": True, "filename": target.name, "version_id": latest_id, "bytes": len(payload)}
