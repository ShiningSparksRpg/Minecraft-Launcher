"""Non-destructive crash recovery helpers for Minecraft profiles."""
from __future__ import annotations

import os
import shutil
import stat
import tempfile
import uuid
from pathlib import Path

from crash_analyzer import analyze_latest_crash

MAX_RECOVERY_FILES = 5000
MAX_RECOVERY_BYTES = 1024 * 1024 * 1024


class RecoveryError(ValueError):
    pass


def _is_reparse(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return path.is_symlink() or bool(
        getattr(info, "st_file_attributes", 0) &
        getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    )


def create_recovery_snapshot(game_dir: str | Path, destination: str | Path) -> Path:
    """Create an atomic ZIP snapshot of configs and mod JARs before recovery."""
    import zipfile

    root = Path(game_dir).expanduser()
    if _is_reparse(root) or not root.is_dir():
        raise RecoveryError("Игровая папка отсутствует или небезопасна")
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if _is_reparse(destination):
        raise RecoveryError("Путь резервной копии является ссылкой или junction")
    fd, temporary = tempfile.mkstemp(prefix="sparky-recovery-", suffix=".part", dir=destination.parent)
    os.close(fd)
    count = total = 0
    try:
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
            for folder_name in ("config", "mods"):
                folder = root / folder_name
                if _is_reparse(folder):
                    raise RecoveryError(f"Папка {folder_name} является ссылкой или junction")
                if not folder.is_dir():
                    continue
                for item in folder.rglob("*"):
                    if _is_reparse(item):
                        raise RecoveryError("Резервная копия не включает ссылки и junction")
                    if not item.is_file():
                        continue
                    count += 1
                    size = item.stat().st_size
                    total += size
                    if count > MAX_RECOVERY_FILES or total > MAX_RECOVERY_BYTES:
                        raise RecoveryError("Данные для резервной копии превышают лимиты")
                    archive.write(item, item.relative_to(root).as_posix())
            for name in (".sparky-modrinth-installed.json", "options.txt"):
                selected = root / name
                if _is_reparse(selected):
                    raise RecoveryError(f"Файл {name} является ссылкой или junction")
                if selected.is_file():
                    count += 1
                    total += selected.stat().st_size
                    if count > MAX_RECOVERY_FILES or total > MAX_RECOVERY_BYTES:
                        raise RecoveryError("Данные для резервной копии превышают лимиты")
                    archive.write(selected, selected.name)
        with zipfile.ZipFile(temporary, "r") as archive:
            if archive.testzip():
                raise RecoveryError("Не удалось проверить резервную копию")
        os.replace(temporary, destination)
        return destination
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise


def quarantine_mod(game_dir: str | Path, filename: str, *, confirmed: bool = False) -> Path:
    """Move one selected JAR into disabled-mods instead of deleting it."""
    if not confirmed:
        raise RecoveryError("Отключение мода требует явного подтверждения")
    if not isinstance(filename, str) or Path(filename).name != filename or not filename.lower().endswith(".jar"):
        raise RecoveryError("Можно отключить только один JAR-файл")
    root = Path(game_dir).expanduser()
    mods = root / "mods"
    source = mods / filename
    if _is_reparse(root) or _is_reparse(mods) or _is_reparse(source):
        raise RecoveryError("Путь мода содержит ссылку или junction")
    if not source.is_file():
        raise FileNotFoundError("Выбранный мод не найден")
    disabled = root / "disabled-mods"
    if _is_reparse(disabled):
        raise RecoveryError("Папка отключённых модов небезопасна")
    disabled.mkdir(exist_ok=True)
    destination = disabled / filename
    if destination.exists():
        destination = disabled / f"{source.stem}-{uuid.uuid4().hex[:8]}{source.suffix}"
    os.replace(source, destination)
    return destination


def restore_quarantined_mod(game_dir: str | Path, filename: str, *, confirmed: bool = False) -> Path:
    """Restore one quarantined JAR without overwriting an installed mod."""
    if not confirmed:
        raise RecoveryError("Восстановление мода требует явного подтверждения")
    if not isinstance(filename, str) or Path(filename).name != filename or not filename.lower().endswith(".jar"):
        raise RecoveryError("Можно восстановить только один JAR-файл")
    root = Path(game_dir).expanduser()
    disabled = root / "disabled-mods"
    mods = root / "mods"
    source = disabled / filename
    if _is_reparse(root) or _is_reparse(disabled) or _is_reparse(source) or _is_reparse(mods):
        raise RecoveryError("Путь восстановления содержит ссылку или junction")
    if not source.is_file():
        raise FileNotFoundError("Отключённый мод не найден")
    mods.mkdir(exist_ok=True)
    destination = mods / filename
    if destination.exists() or _is_reparse(destination):
        raise FileExistsError("Мод с таким именем уже установлен или путь небезопасен; перезапись запрещена")
    os.replace(source, destination)
    return destination


def recovery_report(game_dir: str | Path) -> dict:
    """Return crash analysis and a conservative next-step recommendation."""
    name, findings = analyze_latest_crash(game_dir)
    if name is None:
        from crash_analyzer import analyze_launch_log
        launch_log = Path(game_dir) / "logs" / "sparky-launcher-latest.log"
        if launch_log.is_file() and not launch_log.is_symlink():
            name, findings = launch_log.name, analyze_launch_log(launch_log)
    return {
        "report": name,
        "findings": findings,
        "actions": [
            "Сначала создайте резервную копию папок config и mods.",
            "Проверьте совместимость модов с выбранным загрузчиком.",
            "Отключайте подозрительные моды по одному через карантин; не удаляйте их.",
        ],
    }
