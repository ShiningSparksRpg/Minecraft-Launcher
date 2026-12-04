"""Opt-in, retention-limited automatic backups for Minecraft worlds."""
from __future__ import annotations

import re
import hashlib
import stat
import time
from datetime import datetime
from pathlib import Path

from world_backup import BackupError, create_world_backup, list_worlds

MAX_BACKUPS_PER_WORLD = 7
ALLOWED_INTERVALS = {6, 12, 24, 48, 72}


class BackupScheduleError(ValueError):
    pass


def normalize_schedule(settings: dict | None) -> dict:
    settings = settings if isinstance(settings, dict) else {}
    enabled = settings.get("enabled", False) is True
    try:
        interval = int(settings.get("interval_hours", 24))
    except (TypeError, ValueError):
        interval = 24
    if interval not in ALLOWED_INTERVALS:
        interval = 24
    try:
        next_run = float(settings.get("next_run", 0))
    except (TypeError, ValueError):
        next_run = 0.0
    return {
        "enabled": enabled,
        "interval_hours": interval,
        "next_run": max(0.0, next_run),
        "last_run": settings.get("last_run"),
        "last_status": str(settings.get("last_status", ""))[:500],
    }


def configure_schedule(settings: dict | None, *, enabled: bool, interval_hours: int,
                       now: float | None = None) -> dict:
    if interval_hours not in ALLOWED_INTERVALS:
        raise BackupScheduleError("Интервал должен быть 6, 12, 24, 48 или 72 часа")
    result = normalize_schedule(settings)
    result["enabled"] = bool(enabled)
    result["interval_hours"] = interval_hours
    result["next_run"] = (now if now is not None else time.time()) + interval_hours * 3600 if enabled else 0.0
    result["last_status"] = "Автоматические копии включены" if enabled else "Автоматические копии выключены"
    return result


def _is_reparse(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return path.is_symlink() or bool(
        getattr(info, "st_file_attributes", 0) &
        getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    )


def _safe_world_slug(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-_").lower()
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()[:8]
    return f"{slug[:38] or 'world'}-{digest}"


def _prune(world_folder: Path, world_slug: str) -> int:
    prefix = f"sparky-auto-{world_slug}-"
    candidates = []
    for path in world_folder.glob(prefix + "*.zip"):
        if _is_reparse(path) or not path.is_file():
            continue
        candidates.append(path)
    candidates.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    removed = 0
    for old in candidates[MAX_BACKUPS_PER_WORLD:]:
        old.unlink()
        removed += 1
    return removed


def run_due_backups(game_dir: str | Path, settings: dict | None, *,
                    now: float | None = None, game_running: bool = False) -> dict:
    """Run backups only when due and Minecraft is stopped; return updated schedule."""
    result = normalize_schedule(settings)
    current = now if now is not None else time.time()
    if not result["enabled"]:
        return {"schedule": result, "status": "disabled", "backups": [], "errors": []}
    if result["next_run"] and current < result["next_run"]:
        return {"schedule": result, "status": "not_due", "backups": [], "errors": []}
    if game_running:
        return {"schedule": result, "status": "deferred_game_running", "backups": [], "errors": []}

    root = Path(game_dir).expanduser()
    if _is_reparse(root) or not root.is_dir():
        raise BackupScheduleError("Игровая папка отсутствует или небезопасна")
    backup_root = root / "backups" / "automatic"
    if _is_reparse(root / "backups") or _is_reparse(backup_root):
        raise BackupScheduleError("Папка автоматических резервных копий является ссылкой или junction")
    backup_root.mkdir(parents=True, exist_ok=True)
    if _is_reparse(backup_root):
        raise BackupScheduleError("Небезопасная папка автоматических резервных копий")

    stamp = datetime.fromtimestamp(current).strftime("%Y%m%d-%H%M%S")
    completed = []
    errors = []
    pruned = 0
    worlds = list_worlds(root)
    for world in worlds:
        slug = _safe_world_slug(world["name"])
        destination = backup_root / f"sparky-auto-{slug}-{stamp}.zip"
        suffix = 2
        while destination.exists():
            destination = backup_root / f"sparky-auto-{slug}-{stamp}-{suffix}.zip"
            suffix += 1
        try:
            created = create_world_backup(root, world["name"], destination)
            completed.append(str(created))
            pruned += _prune(backup_root, slug)
        except (OSError, BackupError, ValueError) as exc:
            errors.append(f"{world['name']}: {str(exc)[:240]}")

    result["last_run"] = current
    result["next_run"] = current + (3600 if errors else result["interval_hours"] * 3600)
    if errors:
        result["last_status"] = f"Создано: {len(completed)}; ошибок: {len(errors)}. Повтор через 1 час."
        status = "partial"
    elif not worlds:
        result["last_status"] = "Миров для резервного копирования пока нет."
        status = "empty"
    else:
        result["last_status"] = f"Создано резервных копий: {len(completed)}; удалено старых: {pruned}."
        status = "completed"
    return {
        "schedule": result,
        "status": status,
        "backups": completed,
        "errors": errors,
        "pruned": pruned,
    }
