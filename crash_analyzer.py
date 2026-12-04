"""Offline, bounded Minecraft crash-log classifier. No network or file mutations."""
from pathlib import Path

MAX_BYTES = 2 * 1024 * 1024
SIGNALS = (
    (("outofmemoryerror", "java heap space", "gc overhead limit exceeded"), "memory",
     "Недостаточно памяти Java. Уменьшите графическую нагрузку и проверьте выделенную ОЗУ."),
    (("unsupportedclassversionerror", "class file version", "unsupportedclassversion"), "java",
     "Несовместимая версия Java. Проверьте требования выбранной версии Minecraft и модлоадера."),
    (("mod resolution failed", "missing or unsupported mandatory dependencies", "incompatible mod set"), "mods",
     "Конфликт или отсутствующая зависимость мода. Проверьте версии модов и загрузчика."),
    (("opengl", "pixel format", "glfw error", "failed to create window"), "graphics",
     "Ошибка графической подсистемы. Обновите драйвер видеокарты и проверьте поддержку OpenGL."),
    (("invalid or corrupt jarfile", "zip end header not found", "zipexception"), "files",
     "Возможен повреждённый JAR/ZIP-файл. Запустите проверку целостности клиента."),
    (("failed to download", "connection timed out", "unknownhostexception", "connection refused", "connectexception"), "network",
     "Ошибка загрузки или сети. Проверьте соединение и повторите попытку."),
    (("mixin apply failed", "mixinapplyerror", "injection failure"), "mixins",
     "Ошибка Mixin: проверьте совместимость версий модов, Fabric/Forge и Minecraft."),
    (("noclassdeffounderror", "classnotfoundexception"), "dependencies",
     "Не найден класс Java. Возможна отсутствующая библиотека или зависимость мода."),
    (("rendering overlay", "tessellator", "shader compilation"), "graphics",
     "Ошибка рендеринга или шейдера. Отключите дополнительные шейдеры и проверьте моды графики."),
    (("out of disk space", "no space left on device", "disk full"), "disk",
     "Недостаточно места на диске. Освободите место и повторите запуск."),
    (("accessdeniedexception", "access is denied", "permission denied"), "permissions",
     "Нет доступа к файлам игры. Проверьте права на папку Minecraft."),
    (("failed to load config", "malformed json", "jsonparseexception"), "config",
     "Возможна ошибка файла конфигурации. Сделайте резервную копию и проверьте конфигурации модов."),
)


def analyze_crash_text(text):
    if not isinstance(text, str):
        raise TypeError("Ожидается текстовый crash-report")
    sample = text[-MAX_BYTES:].lower()
    findings = []
    seen = set()
    for needles, category, advice in SIGNALS:
        if category not in seen and any(needle in sample for needle in needles):
            findings.append({"category": category, "advice": advice})
            seen.add(category)
    if not findings:
        findings.append({"category": "unknown", "advice":
                         "Однозначная причина не определена. Сохраните полный отчёт для ручного анализа."})
    return findings


def analyze_launch_log(log_path):
    """Classify a bounded tail of this launch's output without copying secrets."""
    path = Path(log_path)
    try:
        if path.is_symlink() or not path.is_file():
            raise OSError("log unavailable")
        with path.open("rb") as stream:
            stream.seek(max(0, path.stat().st_size - MAX_BYTES))
            text = stream.read(MAX_BYTES).decode("utf-8", errors="replace")
        return analyze_crash_text(text)
    except OSError:
        return [{"category": "unknown", "advice": "Не удалось прочитать журнал запуска."}]


def analyze_latest_crash(game_dir):
    folder = Path(game_dir) / "crash-reports"
    if not folder.is_dir():
        return None, [{"category": "unknown", "advice": "Папка crash-reports не найдена."}]
    candidates = []
    try:
        for path in folder.glob("*.txt"):
            try:
                if not path.is_symlink() and path.is_file():
                    candidates.append((path.stat().st_mtime, path))
            except OSError:
                continue
    except OSError:
        pass
    if not candidates:
        return None, [{"category": "unknown", "advice": "Crash-report не найден."}]
    latest = max(candidates, key=lambda item: item[0])[1]
    try:
        if latest.stat().st_size > 20 * 1024 * 1024:
            return latest.name, [{"category": "unknown", "advice": "Crash-report слишком большой для автоматического анализа."}]
        with latest.open("rb") as stream:
            stream.seek(max(0, latest.stat().st_size - MAX_BYTES))
            text = stream.read(MAX_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return latest.name, [{"category": "unknown", "advice": "Не удалось прочитать crash-report."}]
    return latest.name, analyze_crash_text(text)
