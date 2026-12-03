"""Public Sparky catalog adapter; local favorites are never overwritten."""
from __future__ import annotations
from sparky_api import configured_catalog_url, fetch_public_catalog


def load_public_servers():
    url = configured_catalog_url()
    if not url:
        return [], 'Публичный API пока не настроен. Локальные серверы доступны.'
    servers = fetch_public_catalog(url)
    return servers, f'Получено серверов из Sparky Monitoring: {len(servers)}'


def merge_servers(local, public):
    """Deduplicate by address and preserve local favorite flags."""
    result = {}
    for item in public:
        address = item.get('address', '').strip().lower()
        if address:
            result[address] = dict(item, address=address, favorite=False, source='sparky')
    for item in local:
        address = item.get('address', '').strip().lower()
        if address:
            result[address] = {**result.get(address, {}), **item, 'address': address, 'source': 'local'}
    return list(result.values())
