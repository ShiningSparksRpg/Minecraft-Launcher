"""Opt-in advisory tools; never modify game settings or delete files."""
import hashlib
import math
import re
from pathlib import Path, PureWindowsPath

def _valid_memory(value):
    # Reject non-numeric and impossible telemetry before float/byte conversions.
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and 0 <= value <= 2**40 and math.isfinite(value))


def boost_plan(available_mib):
    """Conservative suggestions, not guaranteed FPS or launch readiness."""
    if not _valid_memory(available_mib):
        raise ValueError("Invalid available memory")
    if available_mib < 2560:
        return {"render_distance": 6, "simulation_distance": 4, "particles": "minimal", "warning": "low_memory"}
    if available_mib < 5120:
        return {"render_distance": 8, "simulation_distance": 5, "particles": "decreased", "warning": None}
    return {"render_distance": 12, "simulation_distance": 8, "particles": "all", "warning": None}

def inspect_file(root, relative, expected_sha1):
    """Check one trusted manifest entry without modifying it."""
    if not isinstance(expected_sha1, str) or not re.fullmatch(r"[0-9a-fA-F]{40}", expected_sha1):
        raise ValueError("Invalid expected SHA-1")
    from recovery_manager import _is_reparse
    root=Path(root)
    if _is_reparse(root):
        raise ValueError("Unsafe root")
    root=root.resolve()
    rel=Path(relative)
    windows = PureWindowsPath(relative)
    if (not rel.parts or rel.is_absolute() or rel.drive or ".." in rel.parts
            or windows.drive or windows.root or ".." in windows.parts
            or any(":" in part for part in windows.parts)):
        raise ValueError("Unsafe path")
    path=root
    for part in rel.parts:
        path=path/part
        if _is_reparse(path):
            raise ValueError("Unsafe symlink or junction")
    if not path.resolve().is_relative_to(root):
        raise ValueError("Unsafe path")
    if not path.is_file():
        return "missing"
    digest=hashlib.sha1()
    try:
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024*1024),b""):
                digest.update(chunk)
    except OSError:
        return "unreadable"
    return "ok" if digest.hexdigest()==expected_sha1.lower() else "corrupt"


def audit_manifest(root, entries):
    """Read-only aggregate audit of trusted client manifest entries."""
    report = {"ok": [], "missing": [], "corrupt": [], "unreadable": [], "invalid": []}
    for relative, expected in entries.items():
        try:
            status = inspect_file(root, relative, expected)
        except (ValueError, TypeError, OSError, RuntimeError):
            status = "invalid"
        report[status].append(relative)
    return report

def extended_boost_plan(available_mib, total_mib, logical_cpus):
    """Advisory settings only; reserve memory for the OS and other apps."""
    plan=boost_plan(available_mib)
    if not _valid_memory(total_mib) or total_mib <= 0 or available_mib > total_mib:
        raise ValueError("Invalid total memory")
    if isinstance(logical_cpus,bool) or not isinstance(logical_cpus,int) or logical_cpus < 1:
        raise ValueError("Invalid CPU count")
    reserve=1024 if total_mib <= 8192 else 1536
    from memory_manager import memory_limits, MIB, MINIMUM_HEAP_MIB
    launch_available, launch_reserve = memory_limits(int(available_mib * MIB), int(total_mib * MIB))
    plan["launch_memory_shortfall_mib"] = max(0, MINIMUM_HEAP_MIB + launch_reserve - launch_available)
    plan["launch_heap_ceiling_mib"] = ((min(16384, launch_available - launch_reserve) // 128) * 128
                                       if plan["launch_memory_shortfall_mib"] == 0 else None)
    reserve = max(reserve, launch_reserve)
    budget=min(8192, int(total_mib*.5), max(0,int(available_mib)-reserve))
    plan["system_reserve_mib"] = reserve
    plan["free_memory_shortfall_mib"] = max(0, 1536 + reserve - int(available_mib))
    plan["physical_memory_limited"] = int(total_mib * .5) < 1536
    plan["recommended_ram_mib"]=(budget//512)*512 if budget >= 1536 else None
    if logical_cpus <= 4:
        plan["render_distance"]=min(8,plan["render_distance"])
        plan["simulation_distance"]=min(4,plan["simulation_distance"])
    plan["fps_limit"]=60
    plan["clouds"]="off" if available_mib < 5120 or logical_cpus <= 4 else "fast"
    return plan


def format_boost_report(available_mib, total_mib, logical_cpus, plan):
    """Build a copyable, factual Boost recommendation report."""
    if not isinstance(plan, dict):
        raise ValueError("Invalid Boost plan")
    ram = plan.get("recommended_ram_mib")
    ram_text = f"{ram} МиБ" if isinstance(ram, int) and not isinstance(ram, bool) else "недостаточно свободной памяти"
    particles = {"minimal": "минимум", "decreased": "уменьшено", "all": "все"}
    if plan.get("particles") not in particles:
        raise ValueError("Invalid particle recommendation")
    clouds = {"off": "выключены", "fast": "быстрые"}
    if plan.get("clouds") not in clouds:
        raise ValueError("Invalid cloud recommendation")
    warning = ("Внимание: недостаточно свободной памяти для безопасной рекомендации запуска.\n"
               if ram is None else
               "Внимание: мало свободной памяти; закройте лишние приложения.\n"
               if plan.get("warning") == "low_memory" else "")
    shortfall = plan.get("free_memory_shortfall_mib", 0)
    if ram is None and plan.get("physical_memory_limited"):
        warning += "Общий объём ОЗУ слишком мал для рекомендации Boost при лимите 50% памяти.\n"
    elif ram is None and isinstance(shortfall, int) and shortfall > 0:
        warning += f"Освободите ещё не менее {shortfall} МиБ и повторите диагностику.\n"
    launch_shortfall = plan.get("launch_memory_shortfall_mib")
    if type(launch_shortfall) is int and launch_shortfall >= 0:
        warning += ("Порог проверки памяти Launcher: пройден.\n" if launch_shortfall == 0 else
                    f"Порог проверки памяти Launcher: не хватает {launch_shortfall} МиБ.\n")
    ceiling = plan.get("launch_heap_ceiling_mib")
    if type(ceiling) is int and ceiling >= 1536:
        warning += f"Верхняя граница памяти Java по текущей проверке: {ceiling} МиБ (не рекомендация).\n"
    return (
        "Sparky Boost — рекомендации (без автоматического изменения настроек)\n"
        f"Свободная память: {available_mib} / {total_mib} МиБ\n"
        f"Логических процессоров: {logical_cpus}\n"
        f"Память Minecraft: {ram_text}\n"
        f"Резерв для системы: {plan.get('system_reserve_mib', 0)} МиБ\n"
        f"Дальность прорисовки: {plan['render_distance']} чанков\n"
        f"Дальность симуляции: {plan['simulation_distance']} чанков\n"
        f"Частицы: {particles[plan['particles']]}\n"
        f"Облака: {clouds[plan['clouds']]}\n"
        f"Ограничение FPS: {plan['fps_limit']}\n"
        f"{warning}\n"
        "Рекомендации носят справочный характер. Применяйте их вручную в настройках Minecraft."
    )
