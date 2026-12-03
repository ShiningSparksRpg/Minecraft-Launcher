"""Shared public catalog cache and bounded, first-party logo downloads."""
import io
import json
import tempfile
import time
from pathlib import Path
import requests
from PIL import Image
from config import GAME_DIR
from sparky_api import configured_catalog_url, fetch_public_catalog

CACHE = Path(GAME_DIR) / 'sparky-ranking-cache.json'

def load_ranking():
    try:
        url = configured_catalog_url()
        if not url:
            return [], 'Каталог отключён'
        rows = fetch_public_catalog(url)
    except (ValueError, OSError, requests.RequestException):
        try:
            data = json.loads(CACHE.read_text(encoding='utf-8'))
            if data['url'] == url and isinstance(data['rows'], list):
                return data['rows'], 'Сохранённый рейтинг · нет связи'
        except (OSError, ValueError, KeyError, TypeError, UnboundLocalError):
            pass
        return [], 'Рейтинг временно недоступен'
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=CACHE.parent, delete=False) as f:
            tmp = Path(f.name)
            json.dump({'url': url, 'rows': rows, 'time': time.time()}, f, ensure_ascii=False)
        try:
            tmp.replace(CACHE)
        finally:
            tmp.unlink(missing_ok=True)
    except OSError:
        pass
    return rows, f'Sparky Monitoring · {len(rows)} серверов'

def load_logo(url):
    if not url or not url.startswith('https://sparky-monitoring.ru/uploads/servers/'):
        return None
    try:
        with requests.get(url, stream=True, timeout=(3, 4), allow_redirects=False) as response:
            if response.status_code != 200:
                return None
            data = bytearray()
            for chunk in response.iter_content(16384):
                data.extend(chunk)
                if len(data) > 1024*1024:
                    return None
        with Image.open(io.BytesIO(data)) as image:
            if image.width * image.height > 1024*1024:
                return None
            image.thumbnail((64,64))
            return image.convert('RGBA')
    except (OSError, ValueError, requests.RequestException, Image.DecompressionBombError):
        return None
