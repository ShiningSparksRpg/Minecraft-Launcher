"""Conservative version hints for public server catalog entries."""
import hashlib
import re

_VERSION = r"[0-9]{1,2}\.[0-9]{1,2}(?:\.[0-9]{1,3})?"
_SINGLE = re.compile(r"(?:Paper|Purpur|Spigot|Bukkit|Vanilla|Fabric|Forge|NeoForge|Quilt)?\s*(" + _VERSION + r")", re.IGNORECASE)


def exact_version(hint):
    """Return only an unambiguous advertised version, never expand ranges."""
    if not isinstance(hint, str):
        return None
    match = _SINGLE.fullmatch(hint.strip())
    return match.group(1) if match else None


def parse_server_address(address):
    """Validate a domain or IPv4-style host and optional Java server port."""
    if not isinstance(address, str):
        raise ValueError("Invalid server address")
    match = re.fullmatch(r"([a-z0-9.-]{1,253})(?::([0-9]{1,5}))?", address.strip().lower())
    if not match:
        raise ValueError("Invalid server address")
    raw_host = match.group(1)
    host = raw_host[:-1] if raw_host.endswith(".") else raw_host
    port = int(match.group(2) or 25565)
    labels = host.split(".")
    if (not 1 <= port <= 65535 or not host or
            any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                for label in labels)):
        raise ValueError("Invalid server address")
    return host, port


def server_profile_id(address, version, loader):
    """Stable filesystem-safe identity, independent of server display name."""
    host, port = parse_server_address(address)
    if not isinstance(version, str) or not re.fullmatch(_VERSION, version):
        raise ValueError("Invalid Minecraft version")
    if loader not in {"vanilla", "fabric", "forge", "neoforge", "quilt"}:
        raise ValueError("Invalid loader")
    identity = f"{host}:{port}|{version}|{loader}"
    return "server-" + hashlib.sha256(identity.encode("ascii")).hexdigest()[:24]
