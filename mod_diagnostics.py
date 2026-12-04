"""Bounded, read-only inspection of local mod archives."""
import json
import zipfile
import stat
from pathlib import Path

MAX_METADATA = 256 * 1024
MAX_ARCHIVE_ENTRIES = 100000


def _is_link(path):
    try:
        info = path.lstat()
        return path.is_symlink() or bool(getattr(info, "st_file_attributes", 0) &
                                         getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))
    except OSError:
        return True


def inspect_mods(game_dir, loader):
    folder = Path(game_dir) / "mods"
    issues = []
    ids = {}
    provided = set()
    dependencies = []
    declared_conflicts = []
    if _is_link(folder) or not folder.is_dir():
        return issues
    for path in sorted(folder.iterdir()):
        if path.suffix.lower() != ".jar" or _is_link(path) or not path.is_file():
            continue
        try:
            with zipfile.ZipFile(path) as archive:
                entries = archive.infolist()
                if len(entries) > MAX_ARCHIVE_ENTRIES:
                    raise ValueError("too many archive entries")
                names = {entry.filename for entry in entries}
                if len(names) != len(entries):
                    issues.append((path.name, "В архиве повторяются имена файлов"))
                    continue
                if any(entry.file_size > 512 * 1024**2 or
                       (entry.compress_size and entry.file_size / entry.compress_size > 200)
                       for entry in entries):
                    issues.append((path.name, "Обнаружен подозрительно большой или сжатый файл"))
                    continue
                markers = {"fabric": "fabric.mod.json", "quilt": "quilt.mod.json",
                           "forge": "META-INF/mods.toml", "neoforge": "META-INF/neoforge.mods.toml"}
                detected = {kind for kind, marker in markers.items() if marker in names}
                compatible = {loader}
                if loader == "quilt":
                    compatible.add("fabric")
                if detected and not detected.intersection(compatible):
                    issues.append((path.name, "Возможная несовместимость загрузчика"))
                if "fabric.mod.json" in names:
                    info = archive.getinfo("fabric.mod.json")
                    if info.file_size > MAX_METADATA:
                        raise ValueError("metadata too large")
                    data = json.loads(archive.read(info))
                    if not isinstance(data, dict):
                        raise ValueError("invalid metadata")
                    mod_id = data.get("id")
                    aliases = data.get("provides", [])
                    if isinstance(aliases, list):
                        provided.update(alias for alias in aliases if isinstance(alias, str))
                    required = data.get("depends", {})
                    conflicts = data.get("conflicts", {})
                    breaks = data.get("breaks", {})
                    if loader == "fabric" and isinstance(required, dict):
                        dependencies.append((path.name, set(required)))
                    if loader == "fabric":
                        if isinstance(conflicts, dict):
                            declared_conflicts.append((path.name, "конфликтует", set(conflicts)))
                        if isinstance(breaks, dict):
                            declared_conflicts.append((path.name, "не поддерживает", set(breaks)))
                    if isinstance(mod_id, str) and mod_id:
                        if mod_id in ids:
                            issues.append((path.name, "Повтор ID мода: " + mod_id))
                        else:
                            ids[mod_id] = path.name
        except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, NotImplementedError):
            issues.append((path.name, "Не удалось прочитать архив или метаданные"))
    if loader == "fabric":
        known = set(ids) | provided | {"minecraft", "java", "fabricloader"}
        for filename, required in dependencies:
            for dependency in sorted(required - known):
                issues.append((filename, "Возможно отсутствует зависимость: " + dependency))
        for filename, relation, targets in declared_conflicts:
            for target in sorted(targets & known):
                if target not in {"minecraft", "java", "fabricloader"}:
                    issues.append((filename, f"Условие «{relation}» для установленного мода {target}; диапазон версии требует проверки"))
    return issues
