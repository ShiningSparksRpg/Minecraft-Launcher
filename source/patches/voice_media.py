"""Audio-only WebRTC peer. The desktop app never falls back to direct ICE."""
import asyncio
from dataclasses import replace
import re

from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection, RTCSessionDescription
from aiortc.rtcconfiguration import RTCIceTransportPolicy

from native_services import check


def configuration(ice):
    check(isinstance(ice, dict) and ice.get("iceTransportPolicy") == "relay")
    servers = ice.get("iceServers")
    check(isinstance(servers, list) and len(servers) == 1 and isinstance(servers[0], dict))
    item = servers[0]
    urls = item.get("urls")
    check(isinstance(urls, list) and 1 <= len(urls) <= 16)
    for url in urls:
        match = isinstance(url, str) and re.fullmatch(
            r"turns?:[a-zA-Z0-9.-]+:([0-9]{1,5})(?:\?transport=(?:tcp|udp))?", url)
        check(match and 1 <= int(match.group(1)) <= 65535)
        check(not (url.startswith("turns:") and url.endswith("=udp")))
    check(all(isinstance(item.get(k), str) and item[k] for k in ("username", "credential")))
    relay = RTCIceServer(urls=urls, username=item["username"], credential=item["credential"])
    return RTCConfiguration(iceServers=[relay], iceTransportPolicy=RTCIceTransportPolicy.RELAY)


def routes(config):
    """aiortc selects only one TURN URL. Keep the primary and prefer an
    alternative transport for the next attempt inside the 12-second lease."""
    if not config.iceServers:
        return [config]  # The device-free loopback tests inject an empty config.
    server, = config.iceServers
    urls = list(dict.fromkeys(server.urls))
    if len(urls) > 2:
        def transport(url):
            return "tcp" if url.startswith("turns:") or url.endswith("=tcp") else "udp"
        for index in range(1, len(urls)):
            if transport(urls[index]) != transport(urls[0]):
                urls.insert(1, urls.pop(index))
                break
    return [replace(config, iceServers=[replace(server, urls=[url])]) for url in urls]


def validate(sdp):
    check(isinstance(sdp, str) and len(sdp) < 12000 and "\0" not in sdp)
    lines = sdp.splitlines()
    media = [line for line in lines if line.startswith("m=")]
    check(lines and lines[0] == "v=0" and len(media) == 1)
    check(re.match(r"m=audio [0-9]+ UDP/TLS/RTP/SAVPF ", media[0]))
    check(any(line.startswith("a=fingerprint:sha-256 ") for line in lines))
    candidates = [line for line in lines if line.startswith("a=candidate:")]
    check(candidates and all(re.match(
        r"a=candidate:\S+ 1 (udp|tcp) [0-9]+ \S+ [0-9]+ typ relay(?: |$)", line, re.I)
        for line in candidates))


class AudioPeer:
    def __init__(self, ice, source):
        self.source = source
        self.identity = None
        self.received = asyncio.Queue(maxsize=1)
        self._routes = routes(configuration(ice))
        # For a TLS-only deployment a single slow handshake must not send
        # any peer to an unadvertised or less secure transport.
        single = self._routes[0].iceServers if len(self._routes) == 1 else None
        self._retry_tls = bool(single and single[0].urls[0].startswith("turns:"))
        if self._retry_tls:
            self._routes.append(self._routes[0])
        self._open()

    def _open(self):
        self.pc = RTCPeerConnection(self._routes.pop(0))
        self._sender = self.pc.addTrack(self.source)
        self.pc.on("track", self.received.put_nowait)

    async def _prepare(self):
        # Choose a working relay before applying an offer or publishing SDP.
        # Neither the remote description nor a live audio track is replayed.
        if not self._routes:
            return
        clock = asyncio.get_running_loop().time
        started = clock()
        deadline = started + 10.75
        while True:
            gatherer = self._sender.transport.transport.iceGatherer
            await gatherer.gather()
            candidates = gatherer.getLocalCandidates()
            if candidates:
                check(all(item.type == "relay" for item in candidates))
                self._routes.clear()
                return
            # A silent TURN endpoint may consume five seconds per attempt.
            now = clock()
            if not self._routes or deadline - now < 5:
                raise ConnectionError("TURN unavailable")
            if self._retry_tls:
                # aioice reports a timeout as an empty result after 5 s.
                # Do not retry an immediate rejection or a cancelled call.
                if now - started < 4.9:
                    raise ConnectionError("TURN unavailable")
                await asyncio.sleep(0.15)
            self._sender.replaceTrack(None)
            await self.pc.close()
            self._open()

    async def negotiate(self, snapshot):
        """Apply one call update and return at most one outgoing signal."""
        peers, me = snapshot["peers"], snapshot["self"]
        check(len(peers) == 2 and me in peers)
        other = peers[1] if peers[0] == me else peers[0]
        identity = (snapshot["id"], snapshot["room"], me, other)
        if self.identity is None:
            self.identity = identity
        check(self.identity == identity)
        offerer = peers[0] == me
        incoming = snapshot["signals"].get(other)
        if incoming and not self.pc.remoteDescription:
            check(incoming["type"] == ("answer" if offerer else "offer"))
            check(not offerer or self.pc.localDescription is not None)
            await self.remote(incoming)
        if self.pc.localDescription or not (offerer or incoming):
            return None
        return other, await self.local()

    async def local(self):
        if not self.pc.remoteDescription:
            await self._prepare()
        await self.pc.setLocalDescription()
        desc = self.pc.localDescription
        # The relay candidate's related address is not needed by the other peer.
        sdp = re.sub(r" raddr \S+ rport [0-9]+", " raddr 0.0.0.0 rport 0", desc.sdp)
        validate(sdp)
        return {"type": desc.type, "sdp": sdp}

    async def remote(self, signal):
        check(isinstance(signal, dict) and signal.get("type") in ("offer", "answer"))
        validate(signal.get("sdp"))
        if not self.pc.localDescription:
            await self._prepare()
        await self.pc.setRemoteDescription(RTCSessionDescription(type=signal["type"], sdp=signal["sdp"]))

    async def close(self):
        self.source.stop()
        await self.pc.close()
