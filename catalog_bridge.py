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
    """Deduplicate canonical host/port while preserving favorites and public metadata."""
    from server_version import parse_server_address
    result = {}
    for items, source in ((public, "sparky"), (local, "local")):
        for item in items:
            if not isinstance(item, dict):
                continue
            address = item.get("address")
            if not isinstance(address, str):
                continue
            address = address.strip().lower()
            try:
                identity = parse_server_address(address)
            except ValueError:
                continue
            previous = result.get(identity, {})
            if source == "sparky" and previous:
                continue
            row = {**previous, **item, "address": address, "source": source}
            row["name"] = str(row.get("name") or address)
            row["favorite"] = bool(item.get("favorite") or previous.get("favorite")) if source == "local" else False
            result[identity] = row
    return list(result.values())
