"""Opt-in advisory tools; never modify game settings or delete files."""
import hashlib
import math
import re
from pathlib import Path

def boost_plan(available_mib):
    """Conservative suggestions, not guaranteed FPS or launch readiness."""
    if isinstance(available_mib, bool) or not isinstance(available_mib, (int, float)) or not math.isfinite(available_mib) or available_mib < 0:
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
    root=Path(root).resolve()
    rel=Path(relative)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError("Unsafe path")
    path=root/rel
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
        except (ValueError, TypeError, OSError):
            status = "invalid"
        report[status].append(relative)
    return report
