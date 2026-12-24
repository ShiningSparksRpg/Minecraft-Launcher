"""Relay selection and privacy checks. No devices or network required."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

pytest.importorskip("aiortc")
from aiortc import RTCIceGatherer

from sparky_identity import ProjectError
from voice_devices import Microphone
from voice_media import AudioPeer, configuration, routes

PRIMARY = "turn:127.0.0.1:3478?transport=udp"
BACKUP = "turns:127.0.0.1:5349"
ANOTHER = "turn:127.0.0.1:3479"
SNAPSHOT = {"id": "test", "room": "r", "peers": ["1", "2"], "self": "1", "signals": {}}


def settings(*urls):
    return {"iceTransportPolicy": "relay", "iceServers": [
        {"urls": list(urls), "username": "unused", "credential": "unused"}]}


@pytest.mark.parametrize("first,second", [(PRIMARY, BACKUP), (BACKUP, PRIMARY)])
def test_routes_stay_relay_only(first, second):
    same = ANOTHER if first == PRIMARY else "turn:127.0.0.1:3480?transport=tcp"
    config = configuration(settings(first, first, same, second))
    options = routes(config)
    assert [r.iceServers[0].urls for r in options] == [[first], [second], [same]]
    assert all(r.iceTransportPolicy.value == "relay" for r in options)
    assert all(r.iceServers[0].username == "unused" and r.iceServers[0].credential == "unused"
               for r in options)
    assert config.iceServers[0].urls == [first, first, same, second]


@pytest.mark.parametrize("bad", ["turns:127.0.0.1:5349?transport=udp", "stun:127.0.0.1:3478",
                                 "turn:127.0.0.1:0", "turn:127.0.0.1:65536"])
def test_invalid_backup_rejects_configuration(bad):
    with pytest.raises(ProjectError):
        configuration(settings(PRIMARY, bad))


def test_no_relay_never_sends_offer_or_reuses_closed_peer():
    async def run():
        source = Microphone()
        peer = AudioPeer(settings(PRIMARY, PRIMARY, BACKUP), source)
        initial = peer.pc
        try:
            with patch.object(RTCIceGatherer, "gather", new_callable=AsyncMock) as gather:
                with pytest.raises(ConnectionError):
                    await peer.negotiate(SNAPSHOT)
                assert gather.await_count == 2
            assert initial is not peer.pc and initial.connectionState == "closed"
            assert source.readyState == "live"
            assert initial.localDescription is peer.pc.localDescription is None
            assert peer.received.empty()
        finally:
            await peer.close()
        assert source.readyState == "ended" and peer.pc.connectionState == "closed"
    asyncio.run(run())


@pytest.mark.parametrize("delay, attempts", [(0.01, 1), (5.0, 2), (6.2, 1)])
def test_single_tls_only_retries_a_timeout_within_budget(delay, attempts):
    async def run():
        peer = AudioPeer(settings(BACKUP), Microphone())
        initial = peer.pc
        loop = asyncio.get_running_loop()
        offset = 0
        original = loop.time

        async def no_candidates():
            nonlocal offset
            offset += delay

        try:
            with (patch.object(RTCIceGatherer, "gather", side_effect=no_candidates) as gather,
                  patch.object(loop, "time", side_effect=lambda: original() + offset)):
                with pytest.raises(ConnectionError):
                    await peer.negotiate(SNAPSHOT)
                assert gather.await_count == attempts
                assert (peer.pc is initial) == (attempts == 1)
                assert peer.pc.localDescription is None
                assert peer.source.readyState == "live"
        finally:
            await peer.close()
    asyncio.run(run())


def test_unexpected_host_candidate_is_rejected_without_retry():
    async def run():
        peer = AudioPeer(settings(PRIMARY, BACKUP), Microphone())
        try:
            with (patch.object(RTCIceGatherer, "gather", new_callable=AsyncMock) as gather,
                  patch.object(RTCIceGatherer, "getLocalCandidates", return_value=[
                      SimpleNamespace(type="relay"), SimpleNamespace(type="host")])):
                with pytest.raises(ProjectError):
                    await peer.negotiate(SNAPSHOT)
                assert gather.await_count == 1
                assert peer.pc.localDescription is None
        finally:
            await peer.close()
    asyncio.run(run())


def test_no_allocation_while_waiting_or_on_untrusted_invitation():
    async def run():
        peer = AudioPeer(settings(PRIMARY, BACKUP), Microphone())
        try:
            state = dict(SNAPSHOT, self="2")
            with patch.object(RTCIceGatherer, "gather", new_callable=AsyncMock) as gather:
                assert await peer.negotiate(state) is None
                with pytest.raises(ProjectError):
                    await peer.negotiate(dict(state, signals={"1": {"type": "offer", "sdp": "invalid"}}))
                gather.assert_not_awaited()
        finally:
            await peer.close()
    asyncio.run(run())


def test_cancellation_does_not_start_backup():
    async def run():
        peer = AudioPeer(settings(PRIMARY, BACKUP), Microphone())
        try:
            with patch.object(RTCIceGatherer, "gather", side_effect=asyncio.CancelledError) as gather:
                with pytest.raises(asyncio.CancelledError):
                    await peer.negotiate(SNAPSHOT)
                assert gather.await_count == 1
                assert peer.pc.localDescription is None
        finally:
            await peer.close()
    asyncio.run(run())
