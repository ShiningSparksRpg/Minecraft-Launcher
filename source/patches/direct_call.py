"""Direct voice calls. One short-lived media loop per explicitly accepted call."""
import asyncio
from contextlib import suppress
from threading import Event, Thread

from native_services import check
from native_voice import Voice, Invitation, valid
from sparky_identity import SessionEnded


async def finish_media(cleanup):
    """Keep TURN deallocation alive when local and remote hangups overlap."""
    task = asyncio.ensure_future(cleanup)
    try:
        await asyncio.shield(task)
    except asyncio.CancelledError:
        # A shield alone would leave the task behind when the worker loop exits.
        await asyncio.gather(task, return_exceptions=True)
        raise


class DirectCall:
    """Owns the devices and signalling state for one account and chat only."""

    def __init__(self, client, lock, signed_out, room, notify):
        check(valid(room))
        client._require_account()
        self.client, self.account = client, client.account
        self.lock, self.signed_out = lock, signed_out
        self.room, self.notify = room, notify
        self.voice = Voice()
        self.stopped = Event()
        self.muted = Event()
        self.worker = None
        self.audio = None

    def start(self, invite=None):
        check(self.worker is None and not self.cancelled())
        check(invite is None or isinstance(invite, Invitation) and invite.room == self.room)
        self.worker = Thread(name="sparky-call", target=self._worker, args=(invite,), daemon=True)
        self.worker.start()

    def cancelled(self):
        return (self.stopped.is_set() or self.signed_out.is_set()
                or self.client.account is not self.account)

    def hang_up(self):
        self.stopped.set()
        self.mute(True)

    def mute(self, value):
        if not value and self.cancelled():
            return
        (self.muted.set if value else self.muted.clear)()
        audio = self.audio
        if audio is not None:
            audio.source.mute(value)

    def _request(self, method, *args):
        with self.lock:
            if self.cancelled():
                raise asyncio.CancelledError
            return method(self.client, *args)

    def _worker(self, invite):
        result = "ended"
        try:
            asyncio.run(self.run(invite))
        except asyncio.CancelledError:
            pass
        except SessionEnded:
            result = "expired"
        except Exception:
            # Device exceptions and WebRTC diagnostics can contain private details.
            result = "failed"
        finally:
            self.hang_up()
            with suppress(Exception):
                with self.lock:
                    if not self.signed_out.is_set() and self.client.account is self.account:
                        self.voice.leave(self.client)
            self.notify(result)

    async def run(self, invite=None):
        """Stop audio independently of HTTP timeouts, including during sign-out."""
        task = asyncio.create_task(self._exchange(invite))
        try:
            while not task.done():
                if self.cancelled():
                    break
                await asyncio.wait([task], timeout=0.05)
            if task.done():
                await task
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    async def _exchange(self, invite):
        from voice_devices import Headset
        from voice_media import AudioPeer

        async def request(method, *args):
            return await asyncio.wait_for(asyncio.to_thread(self._request, method, *args), 10)

        snapshot = (await request(self.voice.accept_direct, invite) if invite is not None
                    else await request(self.voice.start, self.room))
        if self.cancelled():
            return
        ice = snapshot["ice"]
        self.notify("connecting" if invite else "ringing")
        audio = self.audio = Headset()
        peer = playback = None
        connected = False
        deadline = asyncio.get_running_loop().time() + 50
        try:
            while not self.cancelled() and isinstance(snapshot, dict):
                if not connected and asyncio.get_running_loop().time() > deadline:
                    raise TimeoutError
                if len(snapshot["peers"]) == 2:
                    if peer is None:
                        peer = AudioPeer(ice, audio.source)
                        audio.source.mute(self.muted.is_set())
                        if self.cancelled():
                            return
                        audio.start()
                        self.notify("connecting")
                    response = await asyncio.wait_for(peer.negotiate(snapshot), 12)
                    if response:
                        await request(self.voice.signal, *response)
                    if playback is None and not peer.received.empty():
                        playback = asyncio.create_task(audio.play(peer.received.get_nowait()))
                    if playback is not None and playback.done():
                        await playback
                        return
                    if peer.pc.connectionState in ("closed", "failed") or not audio.stream.active:
                        raise ConnectionError
                    if not connected and peer.pc.connectionState == "connected" and playback:
                        connected = True
                        self.notify("connected")
                elif peer is not None or len(snapshot["peers"]) != 1:
                    return
                await asyncio.sleep(2 if connected else 0.9)
                snapshot = await request(self.voice.poll)
        finally:
            self.audio = None
            try:
                audio.close()
            finally:
                async def release():
                    if playback is not None:
                        playback.cancel()
                        await asyncio.gather(playback, return_exceptions=True)
                    if peer is not None:
                        await peer.close()

                await finish_media(release())
