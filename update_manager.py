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


def apply_update_archive(archive_path: str | Path, install_root: str | Path,
                         release: dict, *, confirmed: bool = False) -> dict:
    """Apply a signed-and-hash-verified ZIP update transactionally.

    The archive contains update-manifest.json with {version, files:{relative_path: sha256}}
    and one files/<relative_path> entry per file. Call only after the launcher exits.
    """
    import shutil
    import stat
    import zipfile

    if not confirmed:
        raise UpdateSecurityError("Установка обновления требует явного подтверждения")
    archive_path = Path(archive_path)
    raw_root = Path(install_root).expanduser()
    try:
        root_info = raw_root.lstat()
    except OSError as exc:
        raise UpdateSecurityError("Папка установки отсутствует или недоступна") from exc
    if (raw_root.is_symlink() or
            getattr(root_info, "st_file_attributes", 0) & 0x400 or
            not raw_root.is_dir()):
        raise UpdateSecurityError("Папка установки отсутствует или небезопасна")
    root = raw_root.resolve()
    if not root.is_dir():
        raise UpdateSecurityError("Папка установки отсутствует или небезопасна")
    raw_hash = hashlib.sha256()
    size = 0
    with archive_path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(chunk)
            raw_hash.update(chunk)
    if size != release.get("size") or raw_hash.hexdigest() != str(release.get("sha256", "")).lower():
        raise UpdateSecurityError("Архив обновления не совпадает с проверенным релизом")

    def safe_relative(value: str) -> Path:
        if not isinstance(value, str) or not value or "\\\\" in value:
            raise UpdateSecurityError("Некорректный путь в манифесте обновления")
        candidate = Path(value)
        if candidate.is_absolute() or any(part in ("", ".", "..") for part in candidate.parts):
            raise UpdateSecurityError("Обновление содержит выход за пределы папки установки")
        if candidate.parts and (":" in candidate.parts[0] or candidate.parts[0].endswith((" ", "."))):
            raise UpdateSecurityError("Недопустимый путь обновления для Windows")
        if any(part.endswith((" ", ".")) or any(ch in part for ch in '<>:"|?*') for part in candidate.parts):
            raise UpdateSecurityError("Недопустимое имя файла в обновлении")
        if any(part.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1,10)), *(f"LPT{i}" for i in range(1,10))} for part in candidate.parts):
            raise UpdateSecurityError("Зарезервированное имя файла Windows")
        return candidate

    staged = Path(tempfile.mkdtemp(prefix=".sparky-update-stage-", dir=root))
    backup = root / ".sparky-update-backups" / str(release.get("version", "unknown"))
    changed = []
    installed = []
    try:
        with zipfile.ZipFile(archive_path, "r") as archive:
            entries = archive.infolist()
            if len(entries) > 20000 or archive_path.stat().st_size > MAX_PACKAGE_BYTES or archive.testzip():
                raise UpdateSecurityError("Архив повреждён или содержит слишком много файлов")
            if len({item.filename.casefold() for item in entries}) != len(entries):
                raise UpdateSecurityError("В архиве обновления есть повторяющиеся пути")
            if "update-manifest.json" not in {item.filename for item in entries}:
                raise UpdateSecurityError("В архиве отсутствует манифест файлов")
            manifest = json.loads(archive.read("update-manifest.json").decode("utf-8"))
            if not isinstance(manifest, dict) or manifest.get("version") != release.get("version") or not isinstance(manifest.get("files"), dict):
                raise UpdateSecurityError("Манифест файлов не соответствует версии релиза")
            files = manifest["files"]
            if not files or len(files) > 10000:
                raise UpdateSecurityError("Недопустимое количество файлов обновления")
            expected_entries = {"update-manifest.json"}
            total_unpacked = 0
            for relative, expected in files.items():
                rel = safe_relative(relative)
                if rel.parts[0].lower() in {".sparky-update-backups", ".sparky-update-stage"}:
                    raise UpdateSecurityError("Запрещено изменять служебные папки обновления")
                entry_name = "files/" + rel.as_posix()
                expected_entries.add(entry_name)
                info = archive.getinfo(entry_name)
                mode = (info.external_attr >> 16) & 0xFFFF
                if stat.S_ISLNK(mode) or info.is_dir() or info.file_size > 100 * 1024**2:
                    raise UpdateSecurityError("Недопустимый тип или размер файла обновления")
                total_unpacked += info.file_size
                if total_unpacked > MAX_PACKAGE_BYTES:
                    raise UpdateSecurityError("Распакованный пакет обновления превышает допустимый размер")
                data = archive.read(info)
                if not isinstance(expected, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", expected) or hashlib.sha256(data).hexdigest() != expected.lower():
                    raise UpdateSecurityError("Контрольная сумма файла обновления не совпадает")
                target = staged / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            if {item.filename for item in entries} != expected_entries:
                raise UpdateSecurityError("Архив содержит неописанные файлы")
        for relative in files:
            rel = safe_relative(relative)
            target = root / rel
            cursor = root
            for part in rel.parts[:-1]:
                cursor = cursor / part
                if cursor.exists() and (cursor.is_symlink() or bool(getattr(cursor.lstat(), "st_file_attributes", 0) & 0x400)):
                    raise UpdateSecurityError("Целевой путь содержит ссылку или junction")
            if target.exists() and (target.is_symlink() or not target.is_file()):
                raise UpdateSecurityError("Нельзя заменять ссылку или каталог файлом обновления")
        backup_root = root / ".sparky-update-backups"
        if backup_root.is_symlink() or (backup_root.exists() and not backup_root.is_dir()):
            raise UpdateSecurityError("Небезопасная папка резервных копий обновления")
        backup_root.mkdir(exist_ok=True)
        if backup.is_symlink():
            raise UpdateSecurityError("Папка резервной копии является ссылкой")
        backup.mkdir(parents=True, exist_ok=True)
        for relative in files:
            rel = safe_relative(relative)
            target = root / rel
            staged_file = staged / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            saved = backup / rel
            if target.exists():
                saved.parent.mkdir(parents=True, exist_ok=True)
                os.replace(target, saved)
                changed.append((target, saved, True))
            else:
                changed.append((target, saved, False))
            try:
                os.replace(staged_file, target)
                installed.append(target)
            except Exception:
                raise
        return {"version": release["version"], "updated_files": len(installed), "backup_dir": str(backup)}
    except Exception:
        for target, saved, had_original in reversed(changed):
            try:
                if target.exists():
                    target.unlink()
                if had_original and saved.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(saved, target)
            except OSError:
                # Preserve backup data for manual recovery if rollback itself is blocked.
                pass
        raise
    finally:
        shutil.rmtree(staged, ignore_errors=True)


def _version_key(value: str) -> tuple:
    if not isinstance(value, str) or not re.fullmatch(r"\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?", value):
        raise UpdateSecurityError("Некорректный номер версии")
    core, _, suffix = value.partition("-")
    return tuple(int(part) for part in core.split(".")), (1 if not suffix else 0), suffix


def check_for_updates(manifest_url: str, current_version: str,
                      public_key_b64: str, allowed_hosts: set[str]) -> dict | None:
    """Fetch and verify the signed update manifest; never follows redirects."""
    parsed = urlparse(manifest_url if isinstance(manifest_url, str) else "")
    hosts = {host.lower() for host in allowed_hosts}
    if (parsed.scheme != "https" or not parsed.hostname or parsed.hostname.lower() not in hosts
            or parsed.username or parsed.password or parsed.fragment):
        raise UpdateSecurityError("Манифест обновлений должен находиться на доверенном HTTPS-хосте")
    response = requests.get(manifest_url, timeout=(10, 20),
                             headers={"User-Agent": "SparkyLauncher-Updater"},
                             allow_redirects=False)
    response.raise_for_status()
    if response.status_code != 200 or len(response.content) > MAX_MANIFEST_BYTES:
        raise UpdateSecurityError("Недопустимый ответ сервера обновлений")
    release = verify_release_manifest(response.content, public_key_b64, hosts)
    if _version_key(release["version"]) <= _version_key(current_version):
        return None
    return release


def install_release_update(release: dict, install_root: str | Path,
                           download_dir: str | Path, allowed_hosts: set[str],
                           *, confirmed: bool = False) -> dict:
    """Download a verified package and apply it transactionally after app exit."""
    if not confirmed:
        raise UpdateSecurityError("Обновление требует явного подтверждения")
    folder = Path(download_dir)
    folder.mkdir(parents=True, exist_ok=True)
    package = folder / f"sparky-update-{release.get('version', 'unknown')}.zip"
    download_verified_package(release, package, allowed_hosts)
    try:
        return apply_update_archive(package, install_root, release, confirmed=True)
    finally:
        package.unlink(missing_ok=True)
