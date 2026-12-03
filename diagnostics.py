"""Local diagnostic report; never includes access tokens or account secrets."""
import os
import platform
import shutil
from datetime import datetime
from pathlib import Path

import psutil

from config import GAME_DIR, GAME_VERSION, MODLOADER, APP_VERSION
from java_runtime import inspect_java


def build_diagnostic_report():
    java_info = inspect_java(21)
    memory = psutil.virtual_memory()
    disk = shutil.disk_usage(GAME_DIR if os.path.isdir(GAME_DIR) else str(Path.home()))
    lines = [
        "SPARKY LAUNCHER — Диагностический отчёт",
        f"Создан: {datetime.now().astimezone().isoformat(timespec='seconds')}",
        "",
        f"ОС: {platform.platform()}",
        f"Архитектура: {platform.machine()}",
        f"Python: {platform.python_version()}",
        f"Лаунчер: {APP_VERSION}",
        f"Minecraft: {GAME_VERSION}",
        f"Загрузчик: {MODLOADER}",
        f"Папка игры: {GAME_DIR}",
        f"Java 21+: {'найдена' if java_info['ok'] else 'не найдена/несовместима'}",
        f"Версия Java: {java_info['major'] if java_info['major'] else '—'}",
        f"Путь Java: {java_info['path'] if java_info['path'] else '—'}",
        f"Проверка Java: {java_info['message']}",
        f"ОЗУ всего: {memory.total // (1024 ** 3)} ГБ",
        f"ОЗУ свободно: {memory.available // (1024 ** 3)} ГБ",
        f"Свободно на диске: {disk.free // (1024 ** 3)} ГБ",
        "",
        "Безопасность: токены авторизации и содержимое конфигурации в отчёт не включаются.",
    ]
    crash_dir = Path(GAME_DIR) / "crash-reports"
    latest = max(crash_dir.glob("*.txt"), key=lambda p: p.stat().st_mtime, default=None) if crash_dir.exists() else None
    lines.append(f"Последний crash-report: {latest.name if latest else 'не найден'}")
    return "\n".join(lines) + "\n"
