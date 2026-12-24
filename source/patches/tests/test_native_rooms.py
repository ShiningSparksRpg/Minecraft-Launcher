from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from native_rooms import RoomVoice, directory
from sparky_identity import ProjectError


def client():
    return SimpleNamespace(account=SimpleNamespace(id="1"), _request=Mock(), _require_account=Mock())


def test_public_directory_only_uses_known_icons_and_capacity():
    user = client()
    row = dict(id=str(uuid4()), title="Общая", count=3, capacity=6, icon="audio")
    user._request.return_value = {"rooms": [row]}
    assert directory(user) == ((row["id"], "Общая", 3, 6, "friends"),)
    user._require_account.assert_called_once()
    for change in (dict(icon="../x"), dict(id="bad"), dict(count=7), dict(capacity=0), dict(count=True)):
        user._request.return_value = {"rooms": [dict(row, **change)]}
        with pytest.raises(ProjectError):
            directory(user)


def test_genres_order_counts_and_unique_room_boundaries():
    from native_rooms import genre_directory
    user = client()
    genres = ["Общение", "Выживание", "Строительство", "Мини-игры"]
    rows = [dict(id=str(uuid4()), genre=name, title=f"{name} №{i+1}", count=i % 7, capacity=6, icon="audio")
            for name in genres for i in range(10)]
    user._request.return_value = {"rooms": rows}
    groups = genre_directory(user)
    assert user._request.call_args.kwargs["json"]["grouped"] is True
    assert list(groups) == genres
    assert all(len(group) == 10 for group in groups.values())
    assert groups["Мини-игры"][-1][1] == "Мини-игры №10"
    assert sum(row[2] for row in groups["Общение"]) == 24
    for change in (dict(genre=""), dict(genre=genres[0]), dict(id=rows[0]["id"]), dict(icon=[])):
        user._request.return_value = {"rooms": rows[:-1] + [dict(rows[-1], **change)]}
        with pytest.raises(ProjectError):
            genre_directory(user)


def test_room_uses_participant_instances_and_own_mute_state():
    user = client()
    muted = Event()
    muted.set()
    voice = RoomVoice(muted)
    room, first, second = [str(uuid4()) for _ in range(3)]
    result = dict(room=room, id=first, peers=["1", "2"], signals={}, ice={}, members=[
        dict(id="1", instance=first, username="А", muted=True),
        dict(id="2", instance=second, username="Б", muted=True)])
    result["self"] = "1"
    user._request.return_value = result
    voice.start(user, room)
    assert user._request.call_args.kwargs["json"]["op"] == "room-enter"
    voice.poll(user)
    assert user._request.call_args.kwargs["json"]["muted"] is True
    muted.clear()
    voice.poll(user)
    assert user._request.call_args.kwargs["json"]["muted"] is False
    voice.signal(user, "2", {"type": "offer", "sdp": "unit"})
    assert user._request.call_args.kwargs["json"]["instance"] == second
    result["members"][1]["id"] = "3"
    with pytest.raises(ProjectError):
        voice.poll(user)
    voice.leave(user)
    assert user._request.call_args.kwargs["json"]["op"] == "room-leave"
    assert voice.call is None


def test_room_opens_output_first_and_closes_input_on_mute(monkeypatch):
    pytest.importorskip("aiortc")
    from group_audio import RoomHeadset
    import sys
    devices = Mock()
    monkeypatch.setitem(sys.modules, "sounddevice", devices)
    audio = RoomHeadset()
    audio.mute_requested = Event()
    audio.mute_requested.set()
    audio.start()
    audio.set_input(False)
    devices.RawInputStream.assert_not_called()
    devices.RawOutputStream.return_value.start.assert_called_once()
    audio.mute_requested.clear()
    audio.set_input(True)
    devices.RawInputStream.return_value.start.assert_called_once()
    audio.mute_requested.set()
    audio.set_input(False)
    devices.RawInputStream.return_value.close.assert_called_once()
    assert audio.source.muted
    audio.close()
    devices.RawOutputStream.return_value.close.assert_called_once()


def test_global_friend_search_hangs_up_hidden_room_and_cancels_refresh():
    pytest.importorskip("customtkinter")
    from desktop_friends import DesktopFriends
    from desktop_rooms import RoomList

    social = Mock(view="rooms", busy=False, snapshot=None)
    rooms = social.rooms = RoomList(social)
    active = rooms.call = Mock()
    rooms.timer = "pending"
    DesktopFriends.find(social, "Alex")
    active.hang_up.assert_called_once()
    social.app.after_cancel.assert_called_once_with("pending")
    assert rooms.call is None and rooms.timer is None
    assert (social.view, social.query) == ("search", "Alex")
    social.refresh.assert_called_once()

def test_room_folders_search_back_and_full_seats(monkeypatch):
    pytest.importorskip("customtkinter")
    import desktop_rooms

    monkeypatch.setattr(desktop_rooms, "label", Mock())
    monkeypatch.setattr(desktop_rooms, "button", Mock())
    monkeypatch.setattr(desktop_rooms.ctk, "CTkFrame", Mock())
    social = Mock(view="rooms")
    search = social.search
    search.get.return_value = ""
    search.delete.side_effect = lambda *_: setattr(search.get, "return_value", "")
    rooms = desktop_rooms.RoomList(social)
    rooms.row = Mock()
    rooms.enter = Mock()
    rooms.folders = {
        name: tuple((str(uuid4()), f"{name} №{i+1}", 6 if i == 1 else 0, 6, "cube")
                    for i in range(10))
        for name in ("Общение", "Выживание", "Строительство", "Мини-игры")
    }
    rooms.render()
    assert rooms.row.call_count == 4
    survival = rooms.row.call_args_list[1].args
    assert survival[0:2] == ("Выживание", "10 комнат · 6 онлайн")
    rooms.row.reset_mock()
    survival[-1]()
    assert rooms.row.call_count == 10
    assert rooms.row.call_args_list[1].args[-1] is None
    rooms.enter.assert_not_called()
    rooms.choose("")
    search.get.return_value = "выживание 10"
    rooms.row.reset_mock()
    rooms.render()
    assert rooms.row.call_count == 1
    rooms.row.call_args.args[-1]()
    assert rooms.row.call_count == 2
    rooms.row.call_args.args[-1]()
    rooms.enter.assert_called_once_with(rooms.folders["Выживание"][-1][0], "Выживание №10")
    rooms.choose("")
    assert rooms.genre == "" and search.get() == ""
