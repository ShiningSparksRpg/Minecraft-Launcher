"""Manage only Sparky's client pack entry without altering other resource packs."""
import json
import os
import re
from pathlib import Path
import tempfile

from ice_pack import PACK_NAME, LEGACY_PACK_NAME, LEGACY_OFFICIAL_DIGESTS, read_existing_pack
import hashlib
from recovery_manager import _is_reparse


def remember_pack_digest(config_data, target, digest, save):
    """Merge a verified install result into the current UI configuration."""
    if Path(target).name != PACK_NAME or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Invalid Sparky pack identity")
    current = config_data.get("sparky_pack_digests", {})
    records = dict(current) if isinstance(current, dict) else {}
    key = str(target)
    if records.get(key) == digest:
        return
    records[key] = digest
    snapshot = dict(config_data)
    snapshot["sparky_pack_digests"] = records
    save(snapshot)
    config_data["sparky_pack_digests"] = records


def _read_options(options):
    if not options.exists():
        return None
    with options.open("rb") as stream:
        data = stream.read(4 * 1024 * 1024 + 1)
    if len(data) > 4 * 1024 * 1024:
        raise ValueError("Options file is too large")
    return data


def recorded_legacy_digest(game_dir, records):
    """Retrieve only the selected instance's previously recorded pack identity."""
    if not isinstance(records, dict):
        return None
    return records.get(str(Path(game_dir).resolve() / "resourcepacks" / LEGACY_PACK_NAME))


def _verify_legacy_entry(root, expected_digest):
    legacy = root / "resourcepacks" / LEGACY_PACK_NAME
    if _is_reparse(legacy.parent) or _is_reparse(legacy):
        raise ValueError("Небезопасный путь прежнего ресурспака.")
    if not legacy.exists():
        return
    if not legacy.is_file():
        raise FileExistsError("Прежний ресурспак не является файлом.")
    actual = hashlib.sha256(read_existing_pack(legacy)).hexdigest()
    if actual != expected_digest and actual not in LEGACY_OFFICIAL_DIGESTS:
        raise FileExistsError("Прежний ресурспак отличается от известной версии. Сохраните его отдельно или отключите вручную в Minecraft.")


def _parse_pack_options(original):
    # Minecraft uses CR/LF delimiters; Unicode separators may occur inside JSON strings.
    lines = re.findall(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+$", original.decode("utf-8")) if original is not None else []
    prefix = "resourcePacks:"
    indices = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    if len(indices) > 1:
        raise ValueError("Duplicate resource pack entries")
    if indices:
        index = indices[0]
        packs = json.loads(lines[index][len(prefix):])
        if not isinstance(packs, list) or not all(isinstance(item, str) for item in packs):
            raise ValueError("Invalid resource pack list")
    else:
        index = None
        packs = ["vanilla"]
    return lines, index, packs


def validate_legacy_activation(game_dir, expected_legacy_sha256=None):
    """Read-only preflight before creating or removing managed client files."""
    root = Path(game_dir)
    options = root / "options.txt"
    if _is_reparse(root) or _is_reparse(options):
        raise ValueError("Unsafe options path")
    _, _, packs = _parse_pack_options(_read_options(options))
    if "file/" + LEGACY_PACK_NAME in packs:
        _verify_legacy_entry(root, expected_legacy_sha256)


def _backup_legacy_options(root, original):
    """Keep the original settings intact in a content-addressed local backup."""
    digest = hashlib.sha256(original).hexdigest()
    backup = root / ("options.txt.sparky-visual-" + digest + ".bak")
    if _is_reparse(backup):
        raise ValueError("Unsafe options backup path")
    fd, temp = tempfile.mkstemp(prefix=".sparky-options-backup-", dir=root)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(original)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temp, backup)
        except FileExistsError:
            if _is_reparse(backup) or not backup.is_file() or _read_options(backup) != original:
                raise
    finally:
        Path(temp).unlink(missing_ok=True)


def set_pack_active(game_dir, enabled, *, expected_legacy_sha256=None):
    if type(enabled) is not bool:
        raise ValueError("Invalid pack state")
    root = Path(game_dir)
    options = root / "options.txt"
    if _is_reparse(root) or _is_reparse(options):
        raise ValueError("Unsafe options path")
    original = _read_options(options)
    if original is None and not enabled:
        return
    lines, index, packs = _parse_pack_options(original)
    prefix = "resourcePacks:"
    name = "file/" + PACK_NAME
    legacy_name = "file/" + LEGACY_PACK_NAME
    if legacy_name in packs:
        _verify_legacy_entry(root, expected_legacy_sha256)
    # Keep the player's chosen pack priority on repeated launches.
    # Collapse only duplicate Sparky entries; never reorder third-party packs.
    updated = []
    seen_sparky = False
    for item in packs:
        if item in (name, legacy_name):
            if not enabled or seen_sparky:
                continue
            seen_sparky = True
            item = name
        updated.append(item)
    if enabled and not seen_sparky:
        updated.append(name)
    if updated == packs:
        return
    entry = prefix + json.dumps(updated, ensure_ascii=False, separators=(",", ":"))
    if index is None:
        ending = next((match.group() for line in lines if (match := re.search(r"\r\n|\r|\n", line))), "\n")
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] += ending
        lines.append(entry + ending)
    else:
        ending = "\r\n" if lines[index].endswith("\r\n") else "\n" if lines[index].endswith("\n") else "\r" if lines[index].endswith("\r") else ""
        lines[index] = entry + ending
    fd, temp = tempfile.mkstemp(prefix=".sparky-options-", dir=root)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write("".join(lines).encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        if _is_reparse(root) or _is_reparse(options) or _read_options(options) != original:
            raise RuntimeError("Options changed during update")
        if legacy_name in packs:
            _verify_legacy_entry(root, expected_legacy_sha256)
            _backup_legacy_options(root, original)
            if _is_reparse(root) or _is_reparse(options) or _read_options(options) != original:
                raise RuntimeError("Options changed during migration backup")
        if original is None:
            # Never overwrite options created by Minecraft after the last check.
            os.link(temp, options)
        else:
            os.replace(temp, options)
    finally:
        Path(temp).unlink(missing_ok=True)
