"""Read-only readiness checks for SPARKY LAUNCHER on Windows and other desktops."""
from __future__ import annotations
import os
import platform
import shutil
import sys
from pathlib import Path

from config import GAME_DIR, get_recommended_ram
from java_runtime import find_java


def run_preflight(required_java: int = 21) -> dict:
    """Return structured local checks; never installs software or changes files."""
    checks = []

    def add(key: str, title: str, ok: bool, detail: str, severity: str = "error"):
        checks.append({"key": key, "title": title, "ok": bool(ok), "detail": str(detail), "severity": severity})

    is_supported_os = sys.platform == "win32" and platform.release() in {"10", "11"}
    add("os", "Операционная система", is_supported_os,
        f"{platform.system()} {platform.release()} ({platform.machine()}); целевая платформа — Windows 10/11",
        "warning")

    py_ok = sys.version_info >= (3, 10)
    add("python", "Версия Python", py_ok, platform.python_version(), "warning")

    game_path = Path(GAME_DIR)
    try:
        game_path.mkdir(parents=True, exist_ok=True)
        import tempfile
        with tempfile.NamedTemporaryFile(dir=game_path, prefix=".sparky-write-", delete=True) as probe:
            probe.write(b"ok")
        writable = True
        path_detail = str(game_path)
    except OSError as exc:
        writable = False
        path_detail = f"{game_path}: {exc}"
    add("game_dir", "Папка игры доступна для записи", writable, path_detail)

    try:
        free_bytes = shutil.disk_usage(game_path if game_path.exists() else Path.home()).free
        free_gb = free_bytes / (1024 ** 3)
        disk_ok = free_gb >= 5
        disk_detail = f"Свободно {free_gb:.1f} ГБ; желательно не менее 5 ГБ"
    except OSError as exc:
        disk_ok, disk_detail = False, str(exc)
    add("disk", "Свободное место", disk_ok, disk_detail, "warning")

    try:
        java_path, java_version = find_java(required_java, required_java)
        java_ok = bool(java_path and java_version and java_version == required_java)
        java_detail = f"Java {java_version}: {java_path}" if java_ok else f"Java {required_java} не найдена"
    except Exception as exc:
        java_ok, java_detail = False, f"Ошибка проверки Java: {exc}"
    add("java", f"Java {required_java}", java_ok, java_detail, "warning")

    try:
        import psutil
        memory_gb = psutil.virtual_memory().total / (1024 ** 3)
        memory_ok = memory_gb >= 4
        memory_detail = f"ОЗУ {memory_gb:.1f} ГБ; рекомендуется от 8 ГБ для комфортной игры"
    except Exception as exc:
        memory_ok, memory_detail = False, f"Не удалось определить ОЗУ: {exc}"
    add("memory", "Оперативная память", memory_ok, memory_detail, "warning")

    errors = sum(1 for item in checks if not item["ok"] and item["severity"] == "error")
    warnings = sum(1 for item in checks if not item["ok"] and item["severity"] == "warning")
    return {
        "ok": errors == 0,
        "ready": errors == 0 and warnings == 0,
        "checks": checks,
        "errors": errors,
        "warnings": warnings,
        "recommended_ram_gb": get_recommended_ram(),
    }
