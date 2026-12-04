"""Read-only, conservative Minecraft performance profile recommendations."""
from __future__ import annotations

from memory_manager import calculate_ram

PROFILES = {
    "low": {"label": "Слабый ПК", "particles": "minimal", "clouds": "off",
            "entity_distance": 50, "simulation_distance": 4, "render_distance": 6},
    "balanced": {"label": "Сбалансированный", "particles": "decreased", "clouds": "fast",
                 "entity_distance": 75, "simulation_distance": 6, "render_distance": 10},
    "quality": {"label": "Высокое качество", "particles": "all", "clouds": "fancy",
                "entity_distance": 100, "simulation_distance": 8, "render_distance": 16},
}


def recommend_performance_profile(total_ram_bytes: int, available_ram_bytes: int,
                                  cpu_cores: int, gpu_memory_bytes: int | None = None) -> dict:
    """Return suggestions only; never edits options.txt or changes system settings."""
    try:
        total = max(0, int(total_ram_bytes))
        available = max(0, int(available_ram_bytes))
        cores = max(1, min(int(cpu_cores), 256))
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Некорректные характеристики компьютера") from exc

    if total < 2 * 1024**3:
        raise ValueError("Для Minecraft требуется не менее 2 ГБ оперативной памяти")

    gpu_gb = None
    if gpu_memory_bytes is not None:
        try:
            gpu_gb = max(0, int(gpu_memory_bytes)) / 1024**3
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("Некорректная память видеокарты") from exc

    total_gb = total / 1024**3
    if total_gb < 6 or cores <= 2 or (gpu_gb is not None and gpu_gb < 2):
        key = "low"
    elif total_gb >= 16 and cores >= 8 and (gpu_gb is None or gpu_gb >= 6):
        key = "quality"
    else:
        key = "balanced"

    requested_gb = 2 if key == "low" else 4 if key == "balanced" else 6
    try:
        requested_mb, allocated_mb = calculate_ram(requested_gb, available, total)
        warning = ("Облегчённый режим: менее 2 ГБ Java heap; возможны задержки и вылеты тяжёлых сборок."
                   if allocated_mb < 2048 else None)
    except RuntimeError as exc:
        requested_mb, allocated_mb = requested_gb * 1024, 0
        warning = str(exc)

    return {
        "profile": key,
        "label": PROFILES[key]["label"],
        "settings": dict(PROFILES[key]),
        "requested_ram_mb": requested_mb,
        "allocated_ram_mb": allocated_mb,
        "warning": warning,
        "notes": [
            "Рекомендации не изменяют настройки Windows или Minecraft автоматически.",
            "Доступная видеопамять может быть неизвестна; профиль тогда выбирается без неё.",
        ],
    }


def diagnose_fps(game_dir: str, *, total_ram_bytes: int | None = None,
                 available_ram_bytes: int | None = None, cpu_cores: int | None = None,
                 cpu_percent: float | None = None) -> dict:
    """Provide evidence-based FPS bottleneck hints without claiming live FPS.

    Minecraft does not expose a portable current-FPS value in latest.log. This
    routine reports hardware pressure and known log symptoms, never invents FPS.
    """
    from pathlib import Path

    try:
        import psutil
        memory = psutil.virtual_memory()
        total_ram_bytes = memory.total if total_ram_bytes is None else int(total_ram_bytes)
        available_ram_bytes = memory.available if available_ram_bytes is None else int(available_ram_bytes)
        cpu_cores = (psutil.cpu_count(logical=True) or 1) if cpu_cores is None else int(cpu_cores)
        cpu_percent = psutil.cpu_percent(interval=0.15) if cpu_percent is None else float(cpu_percent)
    except ImportError:
        total_ram_bytes = int(total_ram_bytes or 0)
        available_ram_bytes = int(available_ram_bytes or 0)
        cpu_cores = int(cpu_cores or 1)
        cpu_percent = float(cpu_percent or 0)

    recommendation = recommend_performance_profile(total_ram_bytes, available_ram_bytes, cpu_cores)
    findings = []
    if available_ram_bytes < 1.5 * 1024**3:
        findings.append({"severity": "warning", "code": "low_available_ram",
                         "message": "Мало свободной оперативной памяти: закройте тяжёлые приложения."})
    if cpu_percent >= 85:
        findings.append({"severity": "warning", "code": "cpu_pressure",
                         "message": "Высокая загрузка процессора во время проверки может снижать FPS."})
    if cpu_cores <= 4:
        findings.append({"severity": "info", "code": "cpu_core_count",
                         "message": "Небольшое число логических потоков может ограничивать производительность."})

    log_signals = []
    log_path = Path(game_dir) / "logs" / "latest.log"
    if log_path.is_file() and not log_path.is_symlink():
        try:
            # Read the newest bounded portion even when the log is large.
            with log_path.open("rb") as stream:
                stream.seek(max(0, log_path.stat().st_size - 8 * 1024 * 1024))
                text = stream.read(8 * 1024 * 1024).decode("utf-8", errors="replace")
                patterns = (
                    ("out_of_memory", "OutOfMemoryError", "Недостаточно памяти Java: проверьте выделение ОЗУ."),
                    ("gc_pressure", "GC overhead limit exceeded", "Java тратит слишком много времени на сборку мусора."),
                    ("server_tick_lag", "Can't keep up!", "В логе есть признаки задержек тиков; это не обязательно проблема FPS клиента."),
                    ("opengl_error", "OpenGL", "В логе есть сообщения OpenGL; проверьте драйвер видеокарты и их контекст."),
                )
                for code, needle, message in patterns:
                    if needle.casefold() in text.casefold():
                        log_signals.append({"code": code, "message": message})
        except OSError:
            pass
    findings.extend({"severity": "warning", **item} for item in log_signals)
    return {
        "recommendation": recommendation,
        "cpu_percent_sample": round(max(0.0, min(cpu_percent, 100.0)), 1),
        "cpu_cores": cpu_cores,
        "available_ram_gb": round(available_ram_bytes / 1024**3, 1),
        "log_signals": log_signals,
        "findings": findings,
        "measured_fps": None,
        "fps_note": "Текущее значение FPS не извлекается достоверно из стандартного latest.log; оно не выдумывается.",
    }
