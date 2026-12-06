"""Install only a release-pinned, client-only Sparky UI JAR into an opted-in Fabric instance."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import zipfile

from recovery_manager import _is_reparse

GAME_VERSION = "1.21.11"
MOD_FILENAME = "sparky-ui-managed.jar"
MAX_JAR = 16 * 1024 * 1024


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate_jar(data, expected_sha256):
    if not isinstance(expected_sha256, str) or len(expected_sha256) != 64:
        raise ValueError("Missing trusted Sparky UI SHA-256")
    if len(data) > MAX_JAR or digest(data) != expected_sha256:
        raise ValueError("Sparky UI checksum mismatch")
    from io import BytesIO
    with zipfile.ZipFile(BytesIO(data)) as jar:
        info = jar.getinfo("fabric.mod.json")
        if info.file_size > 65536 or jar.namelist().count("fabric.mod.json") != 1:
            raise ValueError("Invalid mod metadata")
        meta = json.loads(jar.read(info))
        if (meta.get("id") != "sparky_ui" or meta.get("environment") != "client"
                or meta.get("depends", {}).get("minecraft") != GAME_VERSION):
            raise ValueError("Unexpected Sparky UI metadata")


def install_client_mod(game_dir, minecraft_version, loader, source, expected_sha256,
                       *, previous_sha256=None):
    if minecraft_version != GAME_VERSION or loader != "fabric":
        raise ValueError("Sparky UI requires Minecraft 1.21.11 Fabric")
    root = Path(game_dir)
    folder = root / "mods"
    target = folder / MOD_FILENAME
    if any(_is_reparse(p) for p in (root, folder, target, Path(source))):
        raise ValueError("Unsafe mod path")
    with Path(source).open("rb") as stream:
        data = stream.read(MAX_JAR + 1)
    validate_jar(data, expected_sha256)
    folder.mkdir(parents=True, exist_ok=True)
    old = None
    if target.exists():
        if not target.is_file() or target.stat().st_size > MAX_JAR:
            raise ValueError("Unexpected existing mod")
        old = target.read_bytes()
        if old == data:
            return target
        if not previous_sha256 or digest(old) != previous_sha256:
            raise FileExistsError("Refusing to overwrite an unmanaged mod")
        backup = folder / (MOD_FILENAME + "." + digest(old) + ".bak")
        if _is_reparse(backup):
            raise ValueError("Unsafe backup")
        try:
            with backup.open("xb") as stream:
                stream.write(old)
                stream.flush()
                os.fsync(stream.fileno())
        except FileExistsError:
            if not backup.is_file() or backup.read_bytes() != old:
                raise
    fd, temp = tempfile.mkstemp(prefix=".sparky-ui-", dir=folder)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if _is_reparse(target):
            raise ValueError("Unsafe mod path")
        if old is None:
            os.link(temp, target)
        else:
            if target.read_bytes() != old:
                raise FileExistsError("Mod changed during update")
            os.replace(temp, target)
    finally:
        Path(temp).unlink(missing_ok=True)
    return target


def disable_client_mod(game_dir, expected_sha256):
    """Disable only the exact managed JAR; keep a recoverable copy."""
    root = Path(game_dir)
    folder = root / "mods"
    target = folder / MOD_FILENAME
    disabled = folder / (MOD_FILENAME + ".disabled")
    if any(_is_reparse(p) for p in (root, folder, target, disabled)):
        raise ValueError("Unsafe mod path")
    if not target.exists():
        return
    if not target.is_file() or target.stat().st_size > MAX_JAR:
        raise ValueError("Unexpected managed mod")
    data = target.read_bytes()
    validate_jar(data, expected_sha256)
    if disabled.exists():
        if not disabled.is_file() or disabled.read_bytes() != data:
            raise FileExistsError("Existing disabled mod differs")
    else:
        os.link(target, disabled)
    if target.read_bytes() != data:
        raise FileExistsError("Mod changed during disable")
    target.unlink()
