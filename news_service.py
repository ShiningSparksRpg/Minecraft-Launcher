"""Cached first-party news feed; no direct Telegram scraping."""
import json
import time
from pathlib import Path
import requests
from config import GAME_DIR

URL = 'https://sparky-monitoring.ru/launcher/news.json'
CACHE = Path(GAME_DIR) / 'sparky-news-cache.json'
_next_attempt = 0

def fetch_news():
    global _next_attempt
    cached = []
    try:
        cached = json.loads(CACHE.read_text(encoding='utf-8'))
        if not isinstance(cached, list): cached = []
    except (OSError, ValueError): pass
    if time.monotonic() >= _next_attempt:
        _next_attempt = time.monotonic() + 300
        try:
            with requests.get(URL, timeout=(5, 10), stream=True, allow_redirects=False) as response:
                if response.status_code == 429:
                    try: _next_attempt = time.monotonic() + max(300, min(86400, int(response.headers.get('Retry-After', 300))))
                    except ValueError: pass
                if response.status_code != 200: raise ValueError('Feed unavailable')
                raw = bytearray()
                for chunk in response.iter_content(16384):
                    raw.extend(chunk)
                    if len(raw) > 512000: raise ValueError('Feed too large')
            data = json.loads(raw)
            if not isinstance(data, list): raise ValueError('Invalid feed')
            items = [{k: str(item.get(k, ''))[:limit] for k,limit in [('title',120),('date',40),('text',4000)]} for item in data[:20] if isinstance(item,dict)]
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            tmp = CACHE.with_suffix('.tmp')
            tmp.write_text(json.dumps(items, ensure_ascii=False), encoding='utf-8')
            tmp.replace(CACHE)
            return items or [{'title':'Новостей пока нет','text':'Откройте Telegram для публикаций.'}]
        except (OSError, ValueError, requests.RequestException): pass
    return cached or [{'title':'Новости сообщества','text':'Лента временно недоступна. Последние публикации доступны в Telegram.'}]
