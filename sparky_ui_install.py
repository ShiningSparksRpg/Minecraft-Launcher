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
    if not isinstance(expected_sha256, str) or len(expected_sha256) != 64 or any(ch not in "0123456789abcdef" for ch in expected_sha256):
        raise ValueError("Invalid trusted digest")
    root = Path(game_dir)
    folder = root / "mods"
    target = folder / MOD_FILENAME
    disabled = folder / (MOD_FILENAME + "." + str(expected_sha256) + ".disabled")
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

def bundled_ui(game_dir, minecraft_version, loader, bundle_dir, *, previous_sha256=None):
    """Prepare a pinned JAR from the signed launcher bundle. Never download an arbitrary mod."""
    bundle = Path(bundle_dir)
    manifest_path = bundle / "manifest.json"
    if _is_reparse(bundle) or _is_reparse(manifest_path):
        raise ValueError("Unsafe bundled UI path")
    if not manifest_path.is_file():
        raise FileNotFoundError("Проверенная сборка Sparky UI пока не включена в этот лаунчер.")
    if manifest_path.stat().st_size > 65536:
        raise ValueError("Invalid bundle manifest")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if set(manifest) != {"minecraft", "mod_sha256", "fabric_api_sha256"} or manifest["minecraft"] != GAME_VERSION:
        raise ValueError("Unexpected bundle manifest")
    if minecraft_version != GAME_VERSION or loader != "fabric":
        raise ValueError("Sparky UI requires Minecraft 1.21.11 Fabric")
    root = Path(game_dir)
    folder = root / "mods"
    if _is_reparse(root) or _is_reparse(folder):
        raise ValueError("Unsafe mods folder")
    api = bundle / "fabric-api.jar"
    mod = bundle / "sparky-ui.jar"
    if any(_is_reparse(p) for p in (api, mod)):
        raise ValueError("Unsafe bundle file")
    with api.open("rb") as stream:
        api_data = stream.read(MAX_JAR + 1)
    if len(api_data) > MAX_JAR or digest(api_data) != manifest["fabric_api_sha256"]:
        raise ValueError("Bundled Fabric API checksum mismatch")
    from io import BytesIO
    def jar_id(data):
        with zipfile.ZipFile(BytesIO(data)) as jar:
            info = jar.getinfo("fabric.mod.json")
            if info.file_size > 65536:
                raise ValueError("Invalid mod metadata")
            return json.loads(jar.read(info)).get("id")
    if jar_id(api_data) != "fabric-api":
        raise ValueError("Unexpected Fabric API metadata")
    with mod.open("rb") as stream:
        validate_jar(stream.read(MAX_JAR + 1), manifest["mod_sha256"])
    folder.mkdir(parents=True, exist_ok=True)
    found_api = False
    for existing in folder.glob("*.jar"):
        if _is_reparse(existing):
            raise ValueError("Unsafe existing mod")
        try:
            with zipfile.ZipFile(existing) as jar:
                info = jar.getinfo("fabric.mod.json")
                if info.file_size > 65536:
                    continue
                meta = json.loads(jar.read(info))
        except (KeyError, ValueError, zipfile.BadZipFile):
            continue
        if meta.get("id") == "sparky_ui" and existing.name != MOD_FILENAME:
            raise FileExistsError("Another Sparky UI mod is already installed")
        if meta.get("id") == "fabric-api":
            if found_api:
                raise ValueError("Multiple Fabric API mods")
            if existing.stat().st_size > MAX_JAR or digest(existing.read_bytes()) != manifest["fabric_api_sha256"]:
                raise ValueError("Existing Fabric API differs; preserve it and use a separate Fabric profile")
            found_api = True
    if not found_api:
        target = folder / "sparky-fabric-api-managed.jar"
        fd, temp = tempfile.mkstemp(prefix=".sparky-api-", dir=folder)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(api_data)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(temp, target)
        finally:
            Path(temp).unlink(missing_ok=True)
    return install_client_mod(root, minecraft_version, loader, mod, manifest["mod_sha256"],
                              previous_sha256=previous_sha256)
