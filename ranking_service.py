"""Shared public catalog cache and bounded, first-party logo downloads."""
import io
import json
import tempfile
import time
from pathlib import Path
import requests
from PIL import Image, ImageOps
from config import GAME_DIR
from sparky_api import configured_catalog_url, fetch_public_catalog, server_image_url
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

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

def _download_image(url, size, max_bytes, max_pixels, crop):
    if not url or server_image_url(url) != url:
        return None
    try:
        with requests.get(url, stream=True, timeout=(3, 4), allow_redirects=False) as response:
            if response.status_code != 200:
                return None
            data = bytearray()
            for chunk in response.iter_content(16384):
                data.extend(chunk)
                if len(data) > max_bytes:
                    return None
        with Image.open(io.BytesIO(data)) as image:
            if image.width * image.height > max_pixels:
                return None
            image = ImageOps.exif_transpose(image).convert("RGBA")
            if crop:
                return ImageOps.fit(image, size, Image.Resampling.LANCZOS)
            return ImageOps.pad(image, size, Image.Resampling.LANCZOS, color=(0, 0, 0, 0))
    except (OSError, ValueError, requests.RequestException, Image.DecompressionBombError):
        return None


@lru_cache(maxsize=80)
def _cached_image(url, kind, bucket):
    if kind == "banner":
        return _download_image(url, (640, 200), 3 * 1024 * 1024, 4 * 1024 * 1024, True)
    return _download_image(url, (96, 96), 1024 * 1024, 1024 * 1024, False)


def load_logo(url):
    return _cached_image(url, "logo", int(time.monotonic() // 300))


def load_banner(url):
    return _cached_image(url, "banner", int(time.monotonic() // 300))


def load_ranking_images(rows):
    """Fetch at most twenty images in a bounded worker pool, never on the UI thread."""
    jobs = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for row in rows[:10]:
            jobs.append((row["rank"], pool.submit(load_logo, row.get("logo")),
                         pool.submit(load_banner, row.get("banner"))))
        return {rank: (logo.result(), banner.result()) for rank, logo, banner in jobs}
