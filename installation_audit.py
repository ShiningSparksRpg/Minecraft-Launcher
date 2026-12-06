"""Read-only Minecraft installation audit. Never deletes or downloads files."""
import json
import hashlib
import re
from pathlib import Path, PureWindowsPath
from recovery_manager import _is_reparse


def _audit_path(root, relative):
    """Reject linked paths before reading any client files."""
    windows = PureWindowsPath(relative)
    relative = Path(relative)
    if (not relative.parts or relative.is_absolute() or relative.drive or ".." in relative.parts
            or windows.drive or windows.root or ".." in windows.parts
            or any(":" in part for part in windows.parts)):
        raise ValueError("Unsafe relative path")
    path = root
    for part in relative.parts:
        path = path / part
        if _is_reparse(path):
            raise ValueError("Unsafe symlink or junction")
    if not path.resolve().is_relative_to(root):
        raise ValueError("Path escapes profile")
    return path


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON metadata key")
        result[key] = value
    return result


def _validate_metadata_depth(value, max_depth=64):
    """Bound nesting independently of Python's JSON parser recursion limit."""
    sentinel = object()
    stack = [(iter((value,)), 0)]
    while stack:
        items, depth = stack[-1]
        item = next(items, sentinel)
        if item is sentinel:
            stack.pop()
            continue
        if isinstance(item, (dict, list)):
            if depth >= max_depth:
                raise ValueError("JSON metadata exceeds nesting limit")
            stack.append((iter(item.values() if isinstance(item, dict) else item), depth + 1))


def _check_declared_size(path, descriptor, issues):
    if not isinstance(descriptor, dict) or "size" not in descriptor:
        return
    size = descriptor["size"]
    if type(size) is not int or size < 0:
        issues.append("Некорректный размер файла: " + path.name)
        return
    try:
        if path.stat().st_size != size:
            issues.append("Размер файла не совпадает: " + path.name)
    except OSError:
        issues.append("Не удалось проверить размер файла: " + path.name)


def audit_installation(game_dir, version_id, _seen=None):
    seen = set() if _seen is None else _seen
    if not isinstance(version_id, str) or not re.fullmatch(r"[A-Za-z0-9_.+-]{1,200}", version_id) or version_id in {".", ".."}:
        raise ValueError("Некорректный идентификатор версии Minecraft")
    if version_id in seen or len(seen) >= 16:
        return ["Циклическое или слишком глубокое наследование версии"]
    seen.add(version_id)
    selected = Path(game_dir)
    if _is_reparse(selected):
        return ["Небезопасный путь игровой папки"]
    root = selected.resolve()
    version_relative = Path("versions") / version_id
    try:
        metadata_path = _audit_path(root, version_relative / (version_id + ".json"))
        jar_path = _audit_path(root, version_relative / (version_id + ".jar"))
    except (ValueError, OSError, RuntimeError):
        return ["Небезопасный путь файла версии"]
    issues = []
    if not metadata_path.is_file():
        return ["Отсутствует JSON-файл версии: " + metadata_path.name]
    try:
        with metadata_path.open("rb") as stream:
            raw = stream.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            return ["JSON-файл версии слишком большой для проверки"]
        metadata = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json_object)
        _validate_metadata_depth(metadata)
    except (OSError, UnicodeError, ValueError, RecursionError):
        return ["JSON-файл версии повреждён или недоступен"]
    if not isinstance(metadata, dict):
        return ["Некорректный JSON версии"]
    parent = metadata.get("inheritsFrom")
    if "inheritsFrom" in metadata and (not isinstance(parent, str) or not parent):
        issues.append("Некорректная родительская версия")
        parent = None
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
        _check_declared_size(jar_path, client, issues)
        expected = client.get("sha1") if isinstance(client, dict) else None
        if isinstance(client, dict) and "sha1" in client and not (isinstance(expected, str) and re.fullmatch(r"[a-fA-F0-9]{40}", expected)):
            issues.append("Некорректная контрольная сумма основного JAR-файла")
        elif isinstance(expected, str) and re.fullmatch(r"[a-fA-F0-9]{40}", expected):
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
    malformed = 0
    for library in libraries:
        if not isinstance(library, dict):
            malformed += 1
            continue
        # Conditional libraries may belong to another OS or feature set.
        if library.get("rules"):
            continue
        downloads = library.get("downloads", {})
        if not isinstance(downloads, dict):
            malformed += 1
            continue
        if "artifact" not in downloads:
            # Older name-only and classifier-only library entries can be valid.
            continue
        artifact = downloads["artifact"]
        relative = artifact.get("path") if isinstance(artifact, dict) else None
        if not isinstance(relative, str) or not relative:
            malformed += 1
            continue
        try:
            relative_path = Path(relative)
            windows = PureWindowsPath(relative)
            if (not relative_path.parts or relative_path.is_absolute() or relative_path.drive or ".." in relative_path.parts
                    or windows.drive or windows.root or ".." in windows.parts
                    or any(":" in part for part in windows.parts)):
                raise ValueError("Unsafe library path")
            candidate = _audit_path(root, Path("libraries") / relative_path)
        except (ValueError, OSError, RuntimeError):
            issues.append("Обнаружен небезопасный путь библиотеки")
            continue
        if not candidate.is_file():
            missing += 1
            continue
        _check_declared_size(candidate, artifact, issues)
        expected = artifact.get("sha1")
        if "sha1" in artifact and not (isinstance(expected, str) and re.fullmatch(r"[a-fA-F0-9]{40}", expected)):
            issues.append("Некорректная контрольная сумма библиотеки: " + candidate.name)
        elif isinstance(expected, str) and re.fullmatch(r"[a-fA-F0-9]{40}", expected):
            try:
                with candidate.open("rb") as stream:
                    actual = hashlib.file_digest(stream, "sha1").hexdigest()
                if actual != expected.lower():
                    issues.append("Контрольная сумма библиотеки не совпадает: " + candidate.name)
            except OSError:
                issues.append("Не удалось прочитать библиотеку: " + candidate.name)
    if malformed:
        issues.append(f"Некорректные записи библиотек: {malformed}")
    if missing:
        issues.append(f"Отсутствуют библиотеки: {missing}")
    return issues
