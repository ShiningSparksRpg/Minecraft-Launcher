"""Local Sparky server directory with safe persistence and live Java status checks."""
from __future__ import annotations
import json, os, tempfile, re
from pathlib import Path
from config import GAME_DIR

STORE = Path(GAME_DIR) / "server_favorites.json"
HOST_RE = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?(?::\d{1,5})?$")

def _load():
    try:
        data = json.loads(STORE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []

def list_servers():
    return _load()

def add_server(name: str, address: str):
    name = str(name).strip()[:60]
    address = str(address).strip().lower()
    if not name or not HOST_RE.fullmatch(address):
        raise ValueError("Укажите название и корректный адрес сервера (домен или IP, порт необязателен).")
    if ":" in address and address.rsplit(":", 1)[1].isdigit() and not 1 <= int(address.rsplit(":", 1)[1]) <= 65535:
        raise ValueError("Порт должен быть от 1 до 65535.")
    rows = _load()
    if any(x.get("address", "").lower() == address for x in rows):
        raise ValueError("Этот сервер уже добавлен.")
    rows.append({"name": name, "address": address, "favorite": True})
    _save(rows)
    return rows[-1]

def remove_server(address: str):
    rows = [x for x in _load() if x.get("address") != address]
    _save(rows)

def toggle_favorite(address: str):
    rows = _load()
    for row in rows:
        if row.get("address") == address:
            row["favorite"] = not bool(row.get("favorite"))
            _save(rows)
            return row
    raise KeyError("Сервер не найден")

def check_server(address: str):
    from mcstatus import JavaServer
    status = JavaServer.lookup(address).status()
    return {"online": True, "players": status.players.online, "maximum": status.players.max, "motd": str(status.motd)[:180], "latency": round(status.latency)}

def _save(rows):
    STORE.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix="servers-", suffix=".tmp", dir=STORE.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(rows, stream, ensure_ascii=False, indent=2)
            stream.flush(); os.fsync(stream.fileno())
        os.replace(temp, STORE)
    finally:
        if os.path.exists(temp): os.unlink(temp)
