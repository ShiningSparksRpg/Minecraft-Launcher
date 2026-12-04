"""Official Shining Sparks RPG resource pack management."""

import hashlib
import json
import os
import tempfile
from pathlib import Path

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


def file_hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def activate_pack(game_dir, enabled=True):
    options = Path(game_dir) / "options.txt"
    lines = (
        options.read_text(encoding="utf-8").splitlines()
        if options.exists() else []
    )

    if not enabled and not options.exists():
        return
    key = "resourcePacks:"
    pack = "file/" + PACK_NAME
    found = False

    for index, line in enumerate(lines):
        if line.startswith(key):
            packs = json.loads(line[len(key):])
            if not isinstance(packs, list):
                raise ValueError("Invalid resourcePacks setting")

            packs = [
                item for item in packs
                if item != pack
                and not (
                    isinstance(item, str)
                    and item.lower().startswith(COMPATIBLE_PACK_PREFIX)
                )
            ]

            if "vanilla" not in packs:
                packs.insert(0, "vanilla")

            if enabled:
                packs.append(pack)
            lines[index] = key + json.dumps(
                packs, ensure_ascii=False
            )
            found = True
            break

    if not found and not enabled:
        return
    if not found:
        lines.append(key + json.dumps(["vanilla", pack]))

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

    target = folder / PACK_NAME
    status = callbacks["setStatus"]

    status("Проверка ресурспака Shining Sparks RPG...")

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

    activate_pack(root)
    status("Ресурспак Shining Sparks RPG готов.")
    return target


def is_official_server(address, official):
    def normalize(value):
        value = str(value or "").strip().lower()
        if value.endswith(":25565"):
            value = value[:-6]
        return value.rstrip(".")
    return bool(official) and normalize(address) == normalize(official)
