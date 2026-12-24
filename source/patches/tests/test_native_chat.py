from unittest.mock import Mock

import pytest

import native_chat as chat
from sparky_identity import ProjectError

ROOM = "60855b79-588d-4619-bf63-f720f745e0be"


def test_direct_room():
    client = Mock()
    assert chat.endpoint(client, ROOM) == "/api/project/chats/" + ROOM
    for bad in (ROOM + "&other", ROOM + "/..", "https://example.invalid/" + ROOM):
        with pytest.raises(ProjectError):
            chat.endpoint(client, bad)


def test_retry_same_key():
    client = Mock()
    client._request.side_effect = [ProjectError(), {"id": "145"}]
    pending = chat.draft("Привет")
    with pytest.raises(ProjectError):
        chat.send(client, ROOM, pending)
    assert chat.send(client, ROOM, pending) == "145"
    assert client._request.call_args_list[0] == client._request.call_args_list[1]
    assert chat.draft("Привет") != pending


def test_private_and_removed_text():
    client = Mock()
    def entry(i, status):
        return dict(id=str(i), status=status, username="Player", mine=False, kind="text", body="hidden")
    client._request.return_value = {"room": {"kind": "direct", "members": [{"state": "active"}] * 2},
                                    "messages": [entry(1, "deleted"), entry(2, "review")]}
    rows, cursor, writable = chat.messages(client, ROOM)
    assert writable
    assert rows == [("1", False, "Player", "Сообщение удалено")]
    assert cursor is None
    client._request.assert_called_once_with("GET", "/api/project/chats/" + ROOM + "/messages", params={})


def test_invalid_input():
    client = Mock()
    for bad in ("", " ", "я" * 4001):
        with pytest.raises(ProjectError):
            chat.draft(bad)
    with pytest.raises(ProjectError):
        chat.read_through(client, ROOM, "../")
    with pytest.raises(ProjectError):
        chat.messages(client, ROOM + "/other")
    client._request.assert_not_called()
