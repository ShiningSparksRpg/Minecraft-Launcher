"""Opt-in advisory tools; never modify game settings or delete files."""
import hashlib
from pathlib import Path

def boost_plan(available_mib):
    """Conservative suggestions, not guaranteed FPS or launch readiness."""
    if available_mib < 2560:
        return {"render_distance": 6, "simulation_distance": 4, "particles": "minimal", "warning": "low_memory"}
    if available_mib < 5120:
        return {"render_distance": 8, "simulation_distance": 5, "particles": "decreased", "warning": None}
    return {"render_distance": 12, "simulation_distance": 8, "particles": "all", "warning": None}

def inspect_file(root, relative, expected_sha1):
    """Check one trusted manifest entry without modifying it."""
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
