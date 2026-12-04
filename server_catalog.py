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
        if not isinstance(data, list):
            return []
        from server_version import parse_server_address
        rows = []
        for item in data:
            if not isinstance(item, dict):
                continue
            try:
                parse_server_address(item.get("address"))
            except ValueError:
                continue
            rows.append(dict(item, name=str(item.get("name") or item["address"]),
                             favorite=bool(item.get("favorite"))))
        return rows
    except (OSError, ValueError):
        return []

def list_servers():
    return _load()

def add_server(name: str, address: str):
    name = str(name).strip()[:60]
    address = str(address).strip().lower()
    from server_version import parse_server_address
    if not name:
        raise ValueError("Укажите название сервера.")
    try:
        parse_server_address(address)
    except ValueError as exc:
        raise ValueError("Укажите корректный домен или IPv4-адрес и порт от 1 до 65535.") from exc
    rows = _load()
    identity = parse_server_address(address)
    for row in rows:
        try:
            existing = parse_server_address(row.get("address")) if isinstance(row, dict) else None
        except ValueError:
            continue
        if existing == identity:
            raise ValueError("Этот сервер уже добавлен.")
    rows.append({"name": name, "address": address, "favorite": True})
    _save(rows)
    return rows[-1]

def remove_server(address: str):
    from server_version import parse_server_address
    identity = parse_server_address(address)
    rows = [x for x in _load() if parse_server_address(x["address"]) != identity]
    _save(rows)

def toggle_favorite(address: str):
    from server_version import parse_server_address
    identity = parse_server_address(address)
    rows = _load()
    for row in rows:
        if parse_server_address(row["address"]) == identity:
            row["favorite"] = not bool(row.get("favorite"))
            _save(rows)
            return row
    raise KeyError("Сервер не найден")

def check_server(address: str):
    from server_version import parse_server_address
    parse_server_address(address)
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
