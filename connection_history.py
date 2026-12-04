"""Explicitly confirmed multiplayer connection history.

Launching the Minecraft process is not proof of a server connection. This module
records an entry only when the game log contains a positive connection marker.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

MAX_ENTRIES = 100
_SUCCESS_MARKERS = (
    re.compile(r"\\bjoined the game\\b", re.IGNORECASE),
    re.compile(r"\\bconnected to server\\b", re.IGNORECASE),
    re.compile(r"\\bjoined server\\b", re.IGNORECASE),
)


def has_confirmed_connection(log_path: str | Path) -> bool:
    """Return true only for an explicit join/connected marker in the client log."""
    path = Path(log_path)
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
            return False
        with path.open("r", encoding="utf-8", errors="replace") as stream:
            for line in stream:
                if any(marker.search(line) for marker in _SUCCESS_MARKERS):
                    return True
    except OSError:
        return False
    return False


def record_confirmed_connection(history_path: str | Path, *, address: str,
                                nickname: str, version: str, loader: str,
                                log_path: str | Path, now: datetime | None = None) -> bool:
    """Atomically append a connection only after an explicit success marker."""
    address = str(address or "").strip()
    if not address or not has_confirmed_connection(log_path):
        return False

    target = Path(history_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        return False
    entries = []
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            entries = [item for item in raw if isinstance(item, dict)]
    except (OSError, ValueError, TypeError):
        pass

    timestamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
    entries.insert(0, {
        "address": address[:253],
        "nickname": str(nickname)[:16],
        "minecraft_version": str(version)[:32],
        "loader": str(loader)[:16],
        "connected_at": timestamp,
    })
    entries = entries[:MAX_ENTRIES]

    fd, temporary = tempfile.mkstemp(prefix="connection-history-", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(entries, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)
    return True


def load_connection_history(history_path: str | Path) -> list[dict]:
    target = Path(history_path)
    if target.is_symlink() or not target.is_file():
        return []
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return []
    return [item for item in data if isinstance(item, dict)][:MAX_ENTRIES] if isinstance(data, list) else []
