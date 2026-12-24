"""No audio device access in this test module."""
import asyncio
from threading import Event, Lock
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from direct_call import DirectCall
from native_voice import Invitation
from sparky_identity import ProjectError


def new_call():
    client = Mock()
    client.account.id = "10"
    return DirectCall(client, Lock(), Event(), str(uuid4()), Mock())


def test_no_cross_room_invitation_or_reusing_signed_out_session():
    call = new_call()
    with pytest.raises(ProjectError):
        call.start(Invitation(str(uuid4()), str(uuid4()), "Player"))
    call.signed_out.set()
    with pytest.raises(ProjectError):
        call.start()
    call.client._request.assert_not_called()


def test_hangup_during_peer_shutdown_still_releases_relay(monkeypatch):
    pytest.importorskip("aiortc")
    import voice_devices
    import voice_media

    async def exercise():
        call = new_call()
        device = Mock()
        device.stream.active = True
        monkeypatch.setattr(voice_devices, "Headset", lambda: device)
        released = asyncio.Event()

        async def negotiate(snapshot):
            return None

        async def close():
            # The remote has left. The local user hangs up during TURN teardown.
            device.close.assert_called_once()
            call.hang_up()
            await asyncio.sleep(.14)
            released.set()

        peer = SimpleNamespace(pc=SimpleNamespace(connectionState="closed"),
                               received=asyncio.Queue(), negotiate=negotiate, close=close)
        monkeypatch.setattr(voice_media, "AudioPeer", lambda *_: peer)
        call.voice.start = Mock(return_value={"ice": {}, "peers": ["10", "20"]})
        await asyncio.wait_for(call.run(), timeout=2)
        assert released.is_set()
        assert call.audio is None
    asyncio.run(exercise())


def test_replaced_account_stops_call():
    call = new_call()
    call.client.account = Mock(id="11")
    assert call.cancelled()
    with pytest.raises(asyncio.CancelledError):
        call._request(call.voice.start, call.room)
    call.client._request.assert_not_called()


@pytest.mark.parametrize("reason", ["hangup", "signout", "lost", "changed"])
def test_close_devices_before_slow_poll_finishes(reason, monkeypatch):
    pytest.importorskip("aiortc")
    import voice_devices
    import voice_media

    entered, release, closed = Event(), Event(), Event()
    call = new_call()
    device = Mock()
    device.stream.active = True
    device.close.side_effect = closed.set
    monkeypatch.setattr(voice_devices, "Headset", lambda: device)

    async def negotiate(snapshot):
        return None

    async def close():
        pass

    peer = SimpleNamespace(pc=SimpleNamespace(connectionState="connecting"),
                           received=asyncio.Queue(), negotiate=negotiate, close=close)
    monkeypatch.setattr(voice_media, "AudioPeer", lambda *_: peer)
    call.voice.start = Mock(return_value={"ice": {}, "peers": ["10", "20"]})

    def poll(_):
        entered.set()
        if reason == "lost":
            raise ProjectError("offline")
        release.wait(5)
        return None

    call.voice.poll = poll
    call.start()
    try:
        assert entered.wait(4)
        if reason == "hangup":
            call.hang_up()
        elif reason == "signout":
            call.signed_out.set()
        elif reason == "changed":
            call.client.account = None
        assert closed.wait(1)
        device.start.assert_called_once()
        device.close.assert_called_once()
    finally:
        release.set()
        call.hang_up()
        call.worker.join(3)
    assert not call.worker.is_alive()
    assert call.audio is None
    call.notify.assert_called_with("failed" if reason == "lost" else "ended")
