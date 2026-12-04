"""Safe release-manifest verification and download primitives.

No update is installed or executed automatically. A release must be signed by
an Ed25519 key embedded by the publisher, and the caller must explicitly opt
into downloading it. The default public key is intentionally unset.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import requests

MAX_MANIFEST_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 700 * 1024 * 1024


class UpdateSecurityError(ValueError):
    pass


def _canonical_payload(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def verify_release_manifest(raw: bytes, public_key_b64: str, allowed_hosts: set[str]) -> dict:
    """Verify detached Ed25519 signature and validate a release descriptor."""
    if not isinstance(raw, bytes) or len(raw) > MAX_MANIFEST_BYTES:
        raise UpdateSecurityError("Манифест отсутствует или слишком большой")
    if not public_key_b64:
        raise UpdateSecurityError("Публичный ключ релизов ещё не настроен издателем")
    try:
        envelope = json.loads(raw.decode("utf-8"))
        payload = envelope["payload"]
        signature = base64.b64decode(envelope["signature"], validate=True)
        public_key = base64.b64decode(public_key_b64, validate=True)
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        Ed25519PublicKey.from_public_bytes(public_key).verify(signature, _canonical_payload(payload))
    except UpdateSecurityError:
        raise
    except Exception as exc:
        raise UpdateSecurityError("Подпись или формат манифеста недействительны") from exc

    if not isinstance(payload, dict):
        raise UpdateSecurityError("Некорректный манифест")
    version = payload.get("version")
    url = payload.get("url")
    sha256 = payload.get("sha256")
    size = payload.get("size")
    parsed = urlparse(url if isinstance(url, str) else "")
    if not isinstance(version, str) or len(version) > 40 or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*)?", version):
        raise UpdateSecurityError("Некорректная версия релиза")
    if parsed.scheme != "https" or not parsed.hostname or parsed.hostname.lower() not in {h.lower() for h in allowed_hosts}:
        raise UpdateSecurityError("Адрес пакета не входит в список доверенных HTTPS-хостов")
    if not isinstance(sha256, str) or len(sha256) != 64 or any(c not in "0123456789abcdefABCDEF" for c in sha256):
        raise UpdateSecurityError("Некорректная SHA-256 сумма")
    if isinstance(size, bool) or not isinstance(size, int) or not 1 <= size <= MAX_PACKAGE_BYTES:
        raise UpdateSecurityError("Недопустимый размер пакета обновления")
    return dict(payload)


def download_verified_package(release: dict, destination: str | Path, allowed_hosts: set[str], timeout=(10, 90)) -> Path:
    """Download to a temporary file, enforce size/hash, then atomically publish."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_symlink():
        raise UpdateSecurityError("Нельзя записывать обновление через символическую ссылку")
    parsed = urlparse(str(release.get("url", "")))
    if (parsed.scheme != "https" or not parsed.hostname or
            parsed.hostname.lower() not in {h.lower() for h in allowed_hosts}):
        raise UpdateSecurityError("Разрешены только HTTPS-загрузки с доверенных хостов")
    expected_size = release.get("size")
    expected_hash = str(release.get("sha256", "")).lower()
    if not re.fullmatch(r"[a-f0-9]{64}", expected_hash):
        raise UpdateSecurityError("Некорректная SHA-256 сумма пакета")
    if parsed.username or parsed.password or parsed.fragment:
        raise UpdateSecurityError("URL обновления содержит запрещённые компоненты")
    if isinstance(expected_size, bool) or not isinstance(expected_size, int) or not 1 <= expected_size <= MAX_PACKAGE_BYTES:
        raise UpdateSecurityError("Некорректный размер пакета")
    fd, temp_name = tempfile.mkstemp(prefix="sparky-update-", suffix=".part", dir=str(destination.parent))
    digest = hashlib.sha256()
    total = 0
    try:
        with os.fdopen(fd, "wb") as output:
            with requests.get(release["url"], stream=True, timeout=timeout,
                              headers={"User-Agent": "SparkyLauncher-Updater"}, allow_redirects=False) as response:
                response.raise_for_status()
                if response.status_code != 200:
                    raise UpdateSecurityError("Неожиданный ответ сервера обновлений")
                length = response.headers.get("Content-Length")
                if length:
                    try:
                        if int(length) != expected_size:
                            raise UpdateSecurityError("Размер ответа не совпадает с манифестом")
                    except ValueError as exc:
                        raise UpdateSecurityError("Некорректный Content-Length") from exc
                for chunk in response.iter_content(64 * 1024):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > expected_size or total > MAX_PACKAGE_BYTES:
                        raise UpdateSecurityError("Загрузка превысила заявленный размер")
                    digest.update(chunk)
                    output.write(chunk)
            output.flush()
            os.fsync(output.fileno())
        if total != expected_size or digest.hexdigest() != expected_hash:
            raise UpdateSecurityError("Размер или SHA-256 пакета не совпадает")
        os.replace(temp_name, destination)
        return destination
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise
