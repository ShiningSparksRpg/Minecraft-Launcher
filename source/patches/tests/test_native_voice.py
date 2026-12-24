from unittest.mock import Mock
from uuid import uuid4

import pytest

from native_voice import Voice, Invitation
from sparky_identity import ProjectError


def test_device_isolation_and_expired_call():
    client = Mock()
    client.account.id = "10"
    room = str(uuid4())
    call = str(uuid4())
    snapshot = dict(id=call, room=room, peers=["10"], signals={}, ice={})
    snapshot["self"] = "10"
    client._request.return_value = snapshot
    state = Voice()
    state.start(client, room)
    assert state.tab != Voice().tab
    client.account.id = "11"
    with pytest.raises(ProjectError):
        state.poll(client)
    client._request.assert_called_once()
    client.account.id = "10"
    client._request.return_value = {}
    assert state.poll(client) is None
    assert state.call is state.room is state.actor is None


@pytest.mark.parametrize("change", [{}, {"kind": "group"}, {"state": "pending"},
                                     {"id": str(uuid4())}, {"title": "Else"},
                                     {"muted": True}, {"muted": None}])
def test_direct_invitation_filters_before_showing(change):
    client = Mock()
    room, call = str(uuid4()), str(uuid4())
    row = dict(id=room, kind="direct", state="active", title="Snow", muted=False)
    row.update(change)
    client._request.side_effect = [
        dict(id=call, room=room, incoming=True, caller="Snow"),
        dict(features=dict(voice=True), rooms=[row])]
    state = Voice()
    assert state.direct_invitation(client) == (None if change else Invitation(room, call, "Snow"))
    assert not state.call and client._request.call_count == 2


def test_accept_rechecks_exact_call_before_join():
    client = Mock()
    room = str(uuid4())
    old = Invitation(room, str(uuid4()), "Snow")
    client._request.side_effect = [
        dict(id=str(uuid4()), room=room, incoming=True, caller="Snow"),
        dict(features=dict(voice=True), rooms=[
            dict(id=room, kind="direct", state="active", title="Snow", muted=False)])]
    with pytest.raises(ProjectError):
        Voice().accept_direct(client, old)
    assert client._request.call_count == 2


def test_decline_is_not_acceptance():
    client = Mock()
    client.account.id = "10"
    room, call = str(uuid4()), str(uuid4())
    client._request.return_value = dict(id=call, room=room, incoming=True, caller="Snow")
    state = Voice()
    invitation = state.poll(client)
    assert invitation == Invitation(room, call, "Snow")
    assert not state.call
    state.decline(client, invitation)
    assert [c.kwargs["json"]["op"] for c in client._request.call_args_list] == ["poll", "decline"]


@pytest.mark.parametrize("peers", [[], ["22"], ["10", "10"], ["10", "bad"], ["10"] + list("123456")])
def test_bad_participants(peers):
    client = Mock()
    client.account.id = "10"
    with pytest.raises(ProjectError):
        Voice().snapshot(client, {"self": "10", "peers": peers, "signals": {}})


def test_audio_devices_stay_closed_and_mute_clears_buffer():
    pytest.importorskip("aiortc")
    from voice_devices import Headset, SILENCE, BLOCK
    audio = Headset()
    out = bytearray(len(SILENCE))
    for _ in range(10):
        audio.callback(bytes([1]) * len(SILENCE), out, BLOCK, None, None)
    assert out == SILENCE and len(audio.source.frames) == 4
    audio.source.mute(True)
    audio.callback(bytes([2]) * len(SILENCE), out, BLOCK, None, None)
    assert not audio.source.frames and audio.stream is None
    audio.close()
    assert audio.source.readyState == "ended"


def test_audio_clock_absorbs_windows_timer_jitter_without_catch_up_bursts():
    pytest.importorskip("aiortc")
    from voice_devices import next_block
    deadline = 0.0
    for frame in range(3000):
        # A late wake on every frame must not stretch 60 seconds of speech.
        deadline = next_block(deadline, deadline + (0.004 if frame % 2 else 0.011))
    assert deadline == pytest.approx(60.0)
    assert next_block(deadline, 62.0) == pytest.approx(62.02)


def test_relay_required_and_audio_only():
    pytest.importorskip("aiortc")
    from voice_media import configuration, validate
    with pytest.raises(ProjectError):
        configuration({"iceServers": []})
    relay = configuration({"iceTransportPolicy": "relay", "iceServers": [
        {"urls": ["turns:example.invalid:5349"], "username": "qa", "credential": "fixture"}]})
    assert relay.iceTransportPolicy.value == "relay"
    sdp = ("v=0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\na=fingerprint:sha-256 fixture\r\n"
           "a=candidate:1 1 udp 8 192.0.2.1 8192 typ relay\r\n")
    validate(sdp)
    for bad in (sdp.replace("relay", "host"), sdp.replace("audio", "video"), sdp + "m=video 1\r\n"):
        with pytest.raises(ProjectError):
            validate(bad)
