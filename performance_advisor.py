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
        warning = None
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
