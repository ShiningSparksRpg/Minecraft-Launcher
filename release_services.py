"""Opt-in signed release downloads and non-destructive server mod sync."""
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse
import requests
from update_manager import verify_release_manifest, download_verified_package, UpdateSecurityError, MAX_MANIFEST_BYTES


def fetch_signed(url, key, hosts):
    p = urlparse(url)
    if p.scheme != 'https' or p.hostname not in hosts or p.username or p.password or not key:
        raise UpdateSecurityError('Не настроен доверенный источник или ключ издателя.')
    with requests.get(url, stream=True, timeout=(10, 30), allow_redirects=False) as r:
        r.raise_for_status()
        if r.status_code != 200:
            raise UpdateSecurityError('Неожиданный HTTP-ответ.')
        data = bytearray()
        for chunk in r.iter_content(8192):
            data.extend(chunk)
            if len(data) > MAX_MANIFEST_BYTES:
                raise UpdateSecurityError('Манифест слишком большой.')
    return bytes(data)


def version_key(value):
    m = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)(?:-rc(\d+))?', value)
    if not m:
        raise ValueError('Неподдерживаемый формат версии')
    return (*map(int, m.groups()[:3]), m[4] is None, int(m[4] or 0))


def stage_update(url, key, hosts, current, directory):
    release = verify_release_manifest(fetch_signed(url, key, hosts), key, hosts)
    if version_key(release['version']) <= version_key(current):
        return None
    return download_verified_package(release, Path(directory) / ('ShiningSparksRPG-Setup-' + release['version'] + '.exe'), hosts)


def sync_mods(raw, key, hosts, game_dir, minecraft_version, loader):
    # Each file is independently signed; validate the entire list before writing.
    entries = json.loads(raw)
    if not isinstance(entries, list) or len(entries) > 200:
        raise UpdateSecurityError('Некорректный список модов')
    planned = []
    seen = set()
    for envelope in entries:
        item = verify_release_manifest(json.dumps(envelope).encode(), key, hosts)
        name = item.get('filename', '')
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,150}\.jar', name) or name.lower() in seen:
            raise UpdateSecurityError('Недопустимое или повторное имя мода')
        if item.get('minecraft_version') != minecraft_version or item.get('loader') != loader:
            raise UpdateSecurityError('Мод несовместим с выбранным профилем')
        seen.add(name.lower())
        planned.append((name, item))
    mods = Path(game_dir) / 'mods'
    if mods.is_symlink():
        raise UpdateSecurityError('Папка mods является ссылкой')
    mods.mkdir(parents=True, exist_ok=True)
    changed = 0
    for name, item in planned:
        target = mods / name
        if target.is_symlink():
            raise UpdateSecurityError('Файл мода является ссылкой')
        if target.is_file():
            with target.open('rb') as f:
                if hashlib.file_digest(f, 'sha256').hexdigest() == item['sha256'].lower():
                    continue
            # Never overwrite an existing user mod without explicit backup/approval.
            raise UpdateSecurityError('Конфликт существующего мода: ' + name)
        download_verified_package(item, target, hosts)
        changed += 1
    return changed
