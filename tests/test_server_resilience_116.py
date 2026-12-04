import json
from unittest.mock import patch

import server_catalog
from catalog_bridge import merge_servers
from launch_picker import direct_version_rows, profile_rows


def test_corrupt_rows_are_ignored_and_aliases_work(tmp_path):
    store = tmp_path / "servers.json"
    store.write_text(json.dumps([None, 42, {"address": "https://bad"}, {"address": "PLAY.example.net:25565", "favorite": False}]), encoding="utf-8")
    with patch.object(server_catalog, "STORE", store):
        assert len(server_catalog.list_servers()) == 1
        assert server_catalog.toggle_favorite("play.example.net")["favorite"]
        server_catalog.remove_server("play.example.net.")
        assert server_catalog.list_servers() == []


def test_duplicate_local_favorites_preserved():
    rows = merge_servers([{"address": "play.example.net", "favorite": True}, {"address": "PLAY.example.net:25565", "favorite": False}], [])
    assert len(rows) == 1 and rows[0]["favorite"]


def test_invalid_loader_object_is_ignored():
    assert len(profile_rows([{"id": "bad", "loader": [], "minecraft_version": "1.21.1"}], "1.21.1", "vanilla")) == 1


def test_invalid_default_version_does_not_crash_catalog():
    rows = direct_version_rows([], [{"type": "release", "id": "1.21.1"}], {}, None, "vanilla")
    assert any(r.version == "1.21.1" for r in rows)


def test_patch_version_sorts_before_shorter_release():
    rows = direct_version_rows([], [{"type": "release", "id": "1.21"}, {"type": "release", "id": "1.21.1"}], {}, "1.20", "vanilla")
    assert [r.version for r in rows if r.version] == ["1.21.1", "1.21"]
