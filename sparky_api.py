"""Optional public Sparky Monitoring catalog integration.

No API path is assumed: the operator must configure the exact HTTPS JSON URL.
Never sends account credentials or Microsoft tokens.
"""
from __future__ import annotations
import re
import json
import os
from urllib.parse import urlsplit

import requests

MAX_RESPONSE_BYTES = 2_000_000


def validate_catalog_url(url: str) -> str:
    if not isinstance(url, str) or len(url) > 2048:
        raise ValueError('Неверный URL каталога')
    parts = urlsplit(url)
    if parts.scheme != 'https' or parts.hostname not in {'sparky-project.online'}:
        raise ValueError('Каталог разрешён только по HTTPS на sparky-project.online')
    if parts.username or parts.password or parts.fragment or parts.port not in (None, 443):
        raise ValueError('URL содержит недопустимые параметры')
    return url


def fetch_public_catalog(url: str, session=None) -> list[dict]:
    """Read public JSON only; fail closed on redirects and unexpected formats."""
    validate_catalog_url(url)
    client = session or requests
    with client.get(url, timeout=(5, 12), allow_redirects=False, stream=True,
                    headers={'Accept': 'application/json', 'User-Agent': 'SparkyLauncher/1.0'}) as response:
        response.raise_for_status()
        if response.status_code in (301, 302, 303, 307, 308):
            raise ValueError('Перенаправления каталога запрещены')
        content_type = response.headers.get('Content-Type', '').lower()
        if 'application/json' not in content_type:
            raise ValueError('Сервер не вернул JSON')
        chunks, size = [], 0
        for chunk in response.iter_content(chunk_size=32768):
            size += len(chunk)
            if size > MAX_RESPONSE_BYTES:
                raise ValueError('Ответ каталога слишком большой')
            chunks.append(chunk)
    data = json.loads(b''.join(chunks).decode('utf-8'))
    if isinstance(data, dict):
        if data.get("success") is False:
            raise ValueError("Каталог недоступен")
        data = data.get('servers')
    if not isinstance(data, list):
        raise ValueError('Ожидался список серверов или объект с полем servers')
    result = []
    for rank, item in enumerate(data[:500], 1):
        if not isinstance(item, dict):
            continue
        name = item.get('name')
        host = item.get('host') or item.get('address')
        port = item.get('port', 25565)
        if not isinstance(name, str) or not isinstance(host, str) or type(port) is not int:
            continue
        host = host.strip().lower()
        if not (1 <= len(host) <= 253 and 1 <= port <= 65535 and 1 <= len(name.strip()) <= 100):
            continue
        if any(ch in host for ch in '/\\?#@ :'):
            continue
        if not re.fullmatch(r"[a-z0-9.-]+", host):
            continue
        logo = server_image_url(item.get('logo') or item.get('logo_url'))
        banner = server_image_url(item.get('banner') or item.get('banner_url'))
        result.append({'rank': rank, 'id': item.get('id') if type(item.get('id')) is int and item['id'] > 0 else None,
                       'logo': logo, 'banner': banner,
                       'rating_points': nonnegative(item.get('rating_points')),
                       'name': name.strip(), 'address': f'{host}:{port}',
                       'online': bool(item['online']) if item.get('online') in (0, 1) else None,
                       'version': str(item.get('version') or '')[:80],
                       'players_max': nonnegative(item.get('players_max')),
                       'players_online': nonnegative(item.get('players_online'))})
    return result


def server_image_url(value):
    """Allow only first-party uploaded static images."""
    if not isinstance(value, str):
        return None
    prefix = 'https://sparky-project.online'
    # Production may still emit historical absolute media URLs. Rebase only
    # their validated path; never request anything from the retiring host.
    for original in (prefix, 'https://sparky-monitoring.ru'):
        if value.startswith(original + '/'):
            value = value[len(original):]
            break
    if re.fullmatch(r'/uploads/servers/[A-Za-z0-9_.-]+\.(?:webp|png|jpg|jpeg)', value, re.I):
        return prefix + value
    return None


def nonnegative(value):
    if type(value) is int and 0 <= value <= 10**15:
        return value
    if isinstance(value, str) and re.fullmatch(r'[0-9]{1,15}', value):
        return int(value)
    return None


def configured_catalog_url() -> str | None:
    url = os.environ.get('SPARKY_PUBLIC_CATALOG_URL', 'https://sparky-project.online/api/public/servers').strip()
    return validate_catalog_url(url) if url else None
