"""Read-only Minecraft installation audit. Never deletes or downloads files."""
import json
from pathlib import Path


def audit_installation(game_dir, version_id):
    root = Path(game_dir).resolve()
    if not isinstance(version_id, str) or not version_id or Path(version_id).name != version_id:
        raise ValueError("Некорректный идентификатор версии Minecraft")
    version_dir = (root / "versions" / version_id).resolve()
    if root not in version_dir.parents:
        raise ValueError("Путь версии выходит за пределы папки игры")
    metadata_path = version_dir / (version_id + ".json")
    jar_path = version_dir / (version_id + ".jar")
    issues = []
    if not metadata_path.is_file():
        return ["Отсутствует JSON-файл версии: " + metadata_path.name]
    try:
        if metadata_path.stat().st_size > 4 * 1024 * 1024:
            return ["JSON-файл версии слишком большой для проверки"]
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ["JSON-файл версии повреждён или недоступен"]
    if not jar_path.is_file():
        issues.append("Отсутствует основной JAR-файл версии")
    libraries = metadata.get("libraries", [])
    if not isinstance(libraries, list):
        issues.append("Некорректный список библиотек в JSON версии")
        return issues
    missing = 0
    for library in libraries:
        if not isinstance(library, dict):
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
    if missing:
        issues.append(f"Отсутствуют библиотеки: {missing}")
    return issues
