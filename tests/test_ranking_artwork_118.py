import io
import json
from unittest.mock import MagicMock, Mock, patch
from PIL import Image
from sparky_api import fetch_public_catalog, server_image_url
from ranking_service import load_banner, load_ranking_images

BASE = "https://sparky-project.online/uploads/servers/"


def test_catalog_artwork():
    response = Mock(status_code=200, headers={"Content-Type": "application/json"})
    response.iter_content.return_value = [json.dumps({"servers": [{"name": "Test", "host": "example.org", "logo": "/uploads/servers/logo.webp", "banner_url": "https://sparky-monitoring.ru/uploads/servers/banner.png"}]}).encode()]
    session = MagicMock()
    session.get.return_value.__enter__.return_value = response
    row = fetch_public_catalog("https://sparky-project.online/api/public/servers", session)[0]
    assert row["logo"] == BASE + "logo.webp"
    assert row["banner"] == BASE + "banner.png"


def test_reject_external_artwork():
    for url in ["https://evil.example/a.png", BASE + "../a.png", BASE + "a.png?x=1", BASE + "a.svg"]:
        assert server_image_url(url) is None


def test_banner_crop_and_cache():
    data = io.BytesIO()
    Image.new("RGB", (300, 100), "blue").save(data, format="PNG")
    response = Mock(status_code=200)
    response.iter_content.return_value = [data.getvalue()]
    with patch("ranking_service.requests.get") as get:
        get.return_value.__enter__.return_value = response
        assert load_banner(BASE + "test-118.png").size == (640, 200)
        assert load_banner(BASE + "test-118.png").size == (640, 200)
        assert get.call_count == 1


def test_missing_artwork_keeps_server():
    assert load_ranking_images([{"rank": 1}]) == {1: (None, None)}
