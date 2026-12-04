"""Privacy-conscious support bundle export for SPARKY LAUNCHER."""
from __future__ import annotations
import re
import zipfile
from pathlib import Path
from datetime import datetime

_SECRET_PATTERNS = [
    (re.compile(r'(?i)(access[_ -]?token|refresh[_ -]?token|client_secret|password)(\s*[=:]\s*)[^\s,;]+'), r'\1\2[REDACTED]'),
    (re.compile(r'(?i)Bearer\s+[A-Za-z0-9._~+/=-]+'), 'Bearer [REDACTED]'),
    (re.compile(r'(?i)(client[_ -]?id|xuid|user[_ -]?id)(\\s*[=:]\\s*)[^\\s,;]+'), r'\\1\\2[REDACTED]'),
]


def redact_text(text: str, home: str = "") -> str:
    result = text
    for pattern, replacement in _SECRET_PATTERNS:
        result = pattern.sub(replacement, result)
    if home:
        result = result.replace(home, "<USER_HOME>")
    return result


def export_support_bundle(destination: str | Path, report: str, log_files=(), home: str = "") -> Path:
    """Create a small ZIP with sanitized report and bounded recent logs."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_symlink():
        raise ValueError("Нельзя записывать пакет через символическую ссылку")
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("support/diagnostics.txt", redact_text(report, home)[:200_000])
        for index, item in enumerate(log_files[:5], start=1):
            path = Path(item)
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 2 * 1024 * 1024:
                continue
            try:
                content = path.read_text(encoding="utf-8", errors="replace")[-500_000:]
                archive.writestr(f"support/log-{index}.txt", redact_text(content, home))
            except OSError:
                continue
        archive.writestr("support/README.txt", "Отчёт создан локально. Проверьте содержимое перед отправкой в поддержку.\n")
    return destination
