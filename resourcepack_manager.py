"""Official Shining Sparks RPG resource pack management."""

import hashlib
import json
import os
import tempfile
from pathlib import Path

import psutil

import requests

PACK_NAME = "shiningsparksrpg_pack.zip"
COMPATIBLE_PACK_PREFIX = "file/shiningsparksrpg_compatible_"
PACK_VERSION = "1.0.0"
PACK_URL = (
    "https://github.com/ShiningSparksRpg/"
    "Minecraft-Launcher/releases/download/"
    "resourcepack-1.0.0/shiningsparksrpg_pack.zip"
)
PACK_SHA256 = (
    "b419b18372e2dea0235dd7d76cf84e945"
    "e1ed0016607ae9271eae767375e469e"
)
MAX_SIZE = 100 * 1024 * 1024
LOW_SPEC_RAM_GB = 8
LOW_SPEC_LOGICAL_CPUS = 4


def file_hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def detect_pack_tier(total_ram_gb=None, logical_cpus=None):
    """Choose the lightweight pack for entry-level PCs using conservative limits."""
    if total_ram_gb is None:
        total_ram_gb = psutil.virtual_memory().total / (1024 ** 3)
    if logical_cpus is None:
        logical_cpus = psutil.cpu_count(logical=True) or 1
    try:
        ram = float(total_ram_gb)
        cpus = int(logical_cpus)
    except (TypeError, ValueError):
        return "light"
    return "light" if ram <= LOW_SPEC_RAM_GB or cpus <= LOW_SPEC_LOGICAL_CPUS else "full"


def find_compatible_pack(game_dir):
    folder = Path(game_dir).resolve() / "resourcepacks"
    if not folder.is_dir():
        return None
    candidates = sorted(
        p for p in folder.glob("shiningsparksrpg_compatible_*.zip")
        if p.is_file() and not p.is_symlink()
    )
    return candidates[0] if candidates else None


def activate_pack(game_dir, enabled=True, pack_name=PACK_NAME):
    root = Path(game_dir).resolve()
    options = root / "options.txt"
    if options.is_symlink():
        raise ValueError("Небезопасный символический путь options.txt")
    if (not isinstance(pack_name, str) or Path(pack_name).name != pack_name
            or not pack_name.lower().endswith(".zip") or pack_name in {".zip", "..zip"}):
        raise ValueError("Некорректное имя ресурспака")
    lines = (
        options.read_text(encoding="utf-8").splitlines()
        if options.exists() else []
    )

    if not enabled and not options.exists():
        return
    key = "resourcePacks:"
    pack = "file/" + pack_name
    found = False
    updated = []
    for line in lines:
        if not line.startswith(key):
            updated.append(line)
            continue
        if found:
            continue
        try:
            packs = json.loads(line[len(key):])
        except json.JSONDecodeError as exc:
            raise ValueError("Повреждён список ресурспаков в options.txt") from exc
        if not isinstance(packs, list) or not all(isinstance(item, str) for item in packs):
            raise ValueError("Некорректный список ресурспаков")
        packs = [
            item for item in packs
            if item.lower() != ("file/" + PACK_NAME).lower()
            and not item.lower().startswith(COMPATIBLE_PACK_PREFIX)
        ]
        if "vanilla" not in packs:
            packs.insert(0, "vanilla")
        if enabled:
            packs.append(pack)
        updated.append(key + json.dumps(packs, ensure_ascii=False))
        found = True
    lines = updated
    if not found and not enabled:
        return
    if not found:
        lines.append(key + json.dumps(["vanilla", pack], ensure_ascii=False))

    fd, temp = tempfile.mkstemp(
        prefix="options-", dir=options.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write("\n".join(lines) + "\n")
        os.replace(temp, options)
    finally:
        Path(temp).unlink(missing_ok=True)


def ensure_resourcepack(game_dir, callbacks):
    root = Path(game_dir).resolve()
    folder = root / "resourcepacks"
    folder.mkdir(parents=True, exist_ok=True)

    status = callbacks["setStatus"]
    tier = detect_pack_tier()
    compatible = find_compatible_pack(root) if tier == "light" else None

    if tier == "light" and compatible:
        activate_pack(root, pack_name=compatible.name)
        status("Выбран облегчённый ресурспак Shining Sparks RPG для слабого ПК.")
        return compatible

    if tier == "light":
        status(
            "Для этого ПК рекомендован облегчённый ресурспак, "
            "но его файл пока не установлен. Используется основной."
        )

    target = folder / PACK_NAME
    status("Проверка основного ресурспака Shining Sparks RPG...")

    if not target.is_file() or file_hash(target) != PACK_SHA256:
        status("Скачивание ресурспака Shining Sparks RPG...")

        fd, temp = tempfile.mkstemp(
            prefix="sparky-pack-", dir=folder
        )

        try:
            digest = hashlib.sha256()
            received = 0

            with os.fdopen(fd, "wb") as stream:
                with requests.get(
                    PACK_URL,
                    stream=True,
                    timeout=(15, 60)
                ) as response:
                    response.raise_for_status()
                    total = int(
                        response.headers.get("Content-Length", 0)
                    )

                    if total > MAX_SIZE:
                        raise RuntimeError("Resource pack too large")

                    for chunk in response.iter_content(65536):
                        if not chunk:
                            continue

                        received += len(chunk)

                        if received > MAX_SIZE:
                            raise RuntimeError("Resource pack too large")

                        stream.write(chunk)
                        digest.update(chunk)

                        if total:
                            percent = min(100, received * 100 // total)
                            status(f"Скачивание ресурспака: {percent}%")

            if digest.hexdigest() != PACK_SHA256:
                raise RuntimeError(
                    "Контрольная сумма ресурспака не совпадает"
                )

            os.replace(temp, target)

        finally:
            Path(temp).unlink(missing_ok=True)

    activate_pack(root, pack_name=PACK_NAME)
    status("Основной ресурспак Shining Sparks RPG готов.")
    return target


def is_official_server(address, official):
    def normalize(value):
        value = str(value or "").strip().lower()
        if value.endswith(":25565"):
            value = value[:-6]
        return value.rstrip(".")
    return bool(official) and normalize(address) == normalize(official)
