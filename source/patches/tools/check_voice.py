"""Packaged voice dependencies, without opening a device, profile or socket."""
import asyncio

from aiortc.codecs.base import EncoderConfig
from aiortc.codecs.opus import OpusEncoder, OpusDecoder
from aiortc.jitterbuffer import JitterFrame

from group_audio import GroupHeadset
from voice_devices import BLOCK, RATE, SILENCE
from voice_media import AudioPeer


async def check():
    import sounddevice

    if sounddevice.get_portaudio_version()[0] <= 0:
        raise RuntimeError("PortAudio")
    audio = GroupHeadset()
    source = audio.source.add("peer")
    ice = {"iceTransportPolicy": "relay", "iceServers": [{
        "urls": ["turn:127.0.0.1:3478", "turns:127.0.0.1:5349"],
        "username": "unused", "credential": "unused"}]}
    peer = AudioPeer(ice, source)
    try:
        # createOffer builds a description locally. Do not start ICE gathering.
        offer = await peer.pc.createOffer()
        if ("opus/48000" not in offer.sdp.lower() or "m=video" in offer.sdp
                or peer.pc.iceGatheringState != "new" or audio.stream is not None):
            raise RuntimeError("WebRTC")
        audio.source.capture(SILENCE)
        packets, pts = OpusEncoder().encode(await source.recv(), config=EncoderConfig(max_payload_size=1200))
        frame, = OpusDecoder().decode(JitterFrame(packets[0], pts))
        if (frame.sample_rate, frame.samples) != (RATE, BLOCK):
            raise RuntimeError("Opus")
    finally:
        audio.close()
        await peer.close()


def run():
    asyncio.run(check())
