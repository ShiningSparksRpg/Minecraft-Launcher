"""Application configuration and paths for SparkyLauncher."""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

import psutil

APP_NAME = "SparkyLauncher"
APP_VERSION = "1.0.18"
GAME_VERSION = "1.21.11"
MODLOADER = "fabric"
SERVER_HOST = "shiningsparksrpg.millida.host"
GITHUB_RELEASE_API = ""
# Public OAuth application ID owned by Sparky Launcher. Never embed a client secret.
# Set this only after registering the application and requesting Minecraft API access.
MICROSOFT_CLIENT_ID = ""
RESOURCEPACK_NAME = "shiningsparksrpg_pack.zip"
SOCIAL_LINKS = {
    "Telegram": "https://t.me/ShiningSparksRpg",
    "Discord": "https://discord.gg/ErcbY6jq2",
    "Sparky Monitoring": "https://sparky-project.online",
}

_roaming = os.getenv("APPDATA") or str(Path.home())
GAME_DIR = str(Path(_roaming) / ".CustomMinecraftLauncher")
CONFIG_FILE = str(Path(GAME_DIR) / "launcher_config.json")
NICK_RE = re.compile(r"^[A-Za-z0-9_]{3,16}$")


def resource_path(relative_path):
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


def get_recommended_ram():
    total_gb = psutil.virtual_memory().total / (1024 ** 3)
    # Keep memory for Windows and background applications.
    return max(2, min(int(total_gb // 2), 8, max(2, int(total_gb) - 2)))


def validate_nickname(value):
    return isinstance(value, str) and bool(NICK_RE.fullmatch(value.strip()))


def _defaults():
    return {
        "active_nick": "Player",
        "profiles": ["Player"],
        "ram_gb": get_recommended_ram(),
        "auto_ram": True,
        "window_size": "1000x650",
        "bg_path": "",
        "minecraft_uuid": "",
        "minecraft_access_token": "",
        "last_launch_status": "Готов к запуску",
        "active_game_profile": "",
        "selected_server_host": "",
    }


def load_config():
    os.makedirs(GAME_DIR, exist_ok=True)
    data = _defaults()
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as stream:
            stored = json.load(stream)
        if isinstance(stored, dict):
            data.update(stored)
    except (OSError, json.JSONDecodeError, TypeError):
        pass

    profiles = data.get("profiles")
    if not isinstance(profiles, list):
        profiles = []
    profiles = list(dict.fromkeys(x.strip() for x in profiles if validate_nickname(x)))
    if not profiles:
        profiles = ["Player"]
    nick = data.get("active_nick")
    if not validate_nickname(nick) or nick.strip() not in profiles:
        nick = profiles[0]
    data["profiles"] = profiles
    data["active_nick"] = nick.strip()
    try:
        data["ram_gb"] = max(2, min(int(data.get("ram_gb", 4)), 16))
    except (TypeError, ValueError):
        data["ram_gb"] = get_recommended_ram()
    data["auto_ram"] = bool(data.get("auto_ram", True))
    if data["auto_ram"]:
        data["ram_gb"] = get_recommended_ram()
    if not isinstance(data.get("window_size"), str) or not re.fullmatch(r"\d{3,4}x\d{3,4}", data["window_size"]):
        data["window_size"] = "1000x650"
    if not isinstance(data.get("bg_path"), str):
        data["bg_path"] = ""

    # Migrate legacy credentials out of the JSON config. Never return the
    # access token to UI/config consumers; the engine reads it from secure storage.
    legacy_token = data.pop("minecraft_access_token", "")
    legacy_uuid = data.get("minecraft_uuid", "")
    if legacy_token:
        try:
            from secure_store import store_credentials
            store_credentials(str(data.get("active_nick", "Player")), str(legacy_token), str(legacy_uuid or ""))
        except Exception:
            # Fail closed: do not keep the secret in the in-memory config.
            pass
    return data


def save_config(data):
    os.makedirs(GAME_DIR, exist_ok=True)
    data = dict(data)
    # Secrets must never be written to launcher_config.json.
    data.pop("minecraft_access_token", None)
    fd, temporary = tempfile.mkstemp(prefix="launcher_config_", suffix=".tmp", dir=GAME_DIR)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, CONFIG_FILE)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)

# Publisher settings: configure before distribution; empty values disable downloads.
RELEASE_MANIFEST_URL = "https://sparky-project.online/launcher/manifests/release.json"
MODS_MANIFEST_URL = "https://sparky-project.online/launcher/manifests/mods.json"
PUBLISHER_PUBLIC_KEY = "BJR6MymQsJW3lfWuA2zVg/pyjYpxI60GInoE5WbzJHg="
TRUSTED_DOWNLOAD_HOSTS = {"sparky-project.online"}
