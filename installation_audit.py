"""Read-only Minecraft installation audit. Never deletes or downloads files."""
import json
import hashlib
import re
from pathlib import Path


def audit_installation(game_dir, version_id, _seen=None):
    seen = set() if _seen is None else _seen
    if not isinstance(version_id, str) or not re.fullmatch(r"[A-Za-z0-9_.+-]{1,200}", version_id) or version_id in {".", ".."}:
        raise ValueError("Некорректный идентификатор версии Minecraft")
    if version_id in seen or len(seen) >= 16:
        return ["Циклическое или слишком глубокое наследование версии"]
    seen.add(version_id)
    root = Path(game_dir).resolve()
    if not isinstance(version_id, str) or not version_id or Path(version_id).name != version_id:
        raise ValueError("Некорректный идентификатор версии Minecraft")
    version_dir = (root / "versions" / version_id).resolve()
    if root not in version_dir.parents:
        raise ValueError("Путь версии выходит за пределы папки игры")
    metadata_path = version_dir / (version_id + ".json")
    jar_path = version_dir / (version_id + ".jar")
    issues = []
    if any(not p.resolve().is_relative_to(root) for p in (metadata_path, jar_path)):
        return ["Небезопасный путь файла версии"]
    if not metadata_path.is_file():
        return ["Отсутствует JSON-файл версии: " + metadata_path.name]
    try:
        if metadata_path.stat().st_size > 4 * 1024 * 1024:
            return ["JSON-файл версии слишком большой для проверки"]
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ["JSON-файл версии повреждён или недоступен"]
    if not isinstance(metadata, dict):
        return ["Некорректный JSON версии"]
    parent = metadata.get("inheritsFrom")
    if parent:
        try:
            issues.extend(audit_installation(root, parent, seen))
        except ValueError:
            issues.append("Некорректная родительская версия")
    if not parent and not jar_path.is_file():
        issues.append("Отсутствует основной JAR-файл версии")
    elif not parent:
        downloads = metadata.get("downloads")
        client = downloads.get("client") if isinstance(downloads, dict) else None
        expected = client.get("sha1") if isinstance(client, dict) else None
        if isinstance(expected, str) and re.fullmatch(r"[a-fA-F0-9]{40}", expected):
            try:
                with jar_path.open("rb") as stream:
                    actual = hashlib.file_digest(stream, "sha1").hexdigest()
                if actual != expected.lower():
                    issues.append("Контрольная сумма основного JAR-файла не совпадает")
            except OSError:
                issues.append("Не удалось прочитать основной JAR-файл")
    libraries = metadata.get("libraries", [])
    if not isinstance(libraries, list):
        issues.append("Некорректный список библиотек в JSON версии")
        return issues
    missing = 0
    for library in libraries:
        if not isinstance(library, dict):
            continue
        # Conditional libraries may belong to another OS or feature set.
        if library.get("rules"):
            continue
        downloads = library.get("downloads", {})
        artifact = downloads.get("artifact", {}) if isinstance(downloads, dict) else {}
        relative = artifact.get("path") if isinstance(artifact, dict) else None
        if not isinstance(relative, str) or not relative:
            continue
        candidate = (root / "libraries" / relative).resolve()
        library_root = (root / "libraries").resolve()
        if library_root not in candidate.parents:
            issues.append("Обнаружен небезопасный путь библиотеки")
            continue
        if not candidate.is_file():
            missing += 1
            continue
        expected = artifact.get("sha1")
        if isinstance(expected, str) and re.fullmatch(r"[a-fA-F0-9]{40}", expected):
            try:
                with candidate.open("rb") as stream:
                    actual = hashlib.file_digest(stream, "sha1").hexdigest()
                if actual != expected.lower():
                    issues.append("Контрольная сумма библиотеки не совпадает: " + candidate.name)
            except OSError:
                issues.append("Не удалось прочитать библиотеку: " + candidate.name)
    if missing:
        issues.append(f"Отсутствуют библиотеки: {missing}")
    return issues
