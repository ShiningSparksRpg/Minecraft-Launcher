"""Explicitly confirmed multiplayer connection history."""
from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

MAX_ENTRIES = 100


def has_confirmed_connection(log_path: str | Path, nickname: str) -> bool:
    """Require the active player's own join announcement; unrelated joins do not count."""
    nickname = str(nickname or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_]{3,16}", nickname):
        return False
    own_join = re.compile(
        r"(?<![A-Za-z0-9_])" + re.escape(nickname)
        + r"(?![A-Za-z0-9_]).{0,160}\bjoined the game\b",
        re.IGNORECASE,
    )
    path = Path(log_path)
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
            return False
        with path.open("r", encoding="utf-8", errors="replace") as stream:
            return any(own_join.search(line) for line in stream)
    except OSError:
        return False


def record_confirmed_connection(history_path: str | Path, *, address: str,
                                nickname: str, version: str, loader: str,
                                log_path: str | Path, now: datetime | None = None) -> bool:
    """Atomically append a connection only after the active player joined."""
    address = str(address or "").strip()
    if not address or not has_confirmed_connection(log_path, nickname):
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
        "nickname": nickname[:16],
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
