"""Optional public Sparky Monitoring catalog integration.

No API path is assumed: the operator must configure the exact HTTPS JSON URL.
Never sends account credentials or Microsoft tokens.
"""
from __future__ import annotations
import ipaddress
import json
import os
from urllib.parse import urlsplit

import requests

MAX_RESPONSE_BYTES = 2_000_000


def validate_catalog_url(url: str) -> str:
    if not isinstance(url, str) or len(url) > 2048:
        raise ValueError('Неверный URL каталога')
    parts = urlsplit(url)
    if parts.scheme != 'https' or parts.hostname not in {'sparky-monitoring.ru', 'www.sparky-monitoring.ru'}:
        raise ValueError('Каталог разрешён только по HTTPS на sparky-monitoring.ru')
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
        data = data.get('servers')
    if not isinstance(data, list):
        raise ValueError('Ожидался список серверов или объект с полем servers')
    result = []
    for item in data[:500]:
        if not isinstance(item, dict):
            continue
        name = item.get('name')
        host = item.get('host') or item.get('address')
        port = item.get('port', 25565)
        if not isinstance(name, str) or not isinstance(host, str) or not isinstance(port, int):
            continue
        host = host.strip().lower()
        if not (1 <= len(host) <= 253 and 1 <= port <= 65535 and len(name.strip()) <= 100):
            continue
        if any(ch in host for ch in '/\\?#@ :'):
            continue
        result.append({'name': name.strip(), 'address': f'{host}:{port}',
                       'online': bool(item['online']) if item.get('online') in (0, 1) else None,
                       'version': str(item.get('version') or '')[:80],
                       'players_max': item.get('players_max'),
                       'players_online': item.get('players_online') if isinstance(item.get('players_online'), int) else None})
    return result


def configured_catalog_url() -> str | None:
    url = os.environ.get('SPARKY_PUBLIC_CATALOG_URL', 'https://sparky-monitoring.ru/launcher/catalog.json').strip()
    return validate_catalog_url(url) if url else None
