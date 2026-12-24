"""One physical headset and bounded, independent audio tracks per group member."""
from array import array
import asyncio
from collections import deque
from threading import Lock

from av import AudioResampler
from voice_devices import Headset, Microphone, RATE, BLOCK, SILENCE, next_block


def mix(blocks):
    if not blocks:
        return SILENCE
    if len(blocks) == 1:
        return blocks[0]
    channels = [memoryview(block).cast("h") for block in blocks]
    return array("h", (max(-32768, min(32767, sum(samples))) for samples in zip(*channels))).tobytes()


class Fanout:
    def __init__(self):
        self.guard = Lock()
        self.tracks = {}
        self.readyState = "live"
        self.muted = False

    def add(self, key):
        with self.guard:
            if key in self.tracks or len(self.tracks) >= 5 or self.readyState != "live":
                raise ValueError("Invalid group member")
            track = Microphone()
            track.mute(self.muted)
            self.tracks[key] = track
            return track

    def remove(self, key):
        with self.guard:
            self.tracks.pop(key).stop()

    def capture(self, block):
        if self.guard.acquire(blocking=False):
            try:
                if not self.muted:
                    for track in self.tracks.values():
                        track.capture(block)
            finally:
                self.guard.release()

    def mute(self, value):
        with self.guard:
            self.muted = bool(value)
            for track in self.tracks.values():
                track.mute(self.muted)

    def stop(self):
        with self.guard:
            self.readyState = "ended"
            self.muted = True
            for track in self.tracks.values():
                track.stop()
            self.tracks.clear()


class GroupHeadset(Headset):
    def __init__(self):
        super().__init__()
        self.source = Fanout()
        self.channels = {}

    async def receive(self, key, track):
        convert = AudioResampler(format="s16", layout="mono", rate=RATE, frame_size=BLOCK)
        channel = self.channels[key] = deque(maxlen=6)
        try:
            while self.source.readyState == "live":
                for frame in convert.resample(await track.recv()):
                    channel.append(bytes(frame.planes[0])[:len(SILENCE)])
        finally:
            self.channels.pop(key, None)

    async def playback(self):
        loop = asyncio.get_running_loop()
        deadline = loop.time()
        while self.source.readyState == "live":
            frames = {uid: channel.popleft() for uid, channel in self.channels.items() if channel}
            if isinstance(self, RoomHeadset):
                frames = {uid: data for uid, data in frames.items() if uid in self.allowed}
                self.speaking = frozenset(uid for uid, data in frames.items()
                                          if any(abs(x) > 900 for x in memoryview(data).cast("h")[::16]))
            self.output.append(mix(list(frames.values())))
            deadline = next_block(deadline, loop.time())
            await asyncio.sleep(max(0, deadline - loop.time()))


class RoomHeadset(GroupHeadset):
    """Output-only until the user explicitly enables input."""
    input_stream = None
    speaking = frozenset()
    allowed = frozenset()

    def update_members(self, members):
        self.allowed = frozenset(uid for uid, _, muted, _ in members if not muted)

    def start(self):
        import sounddevice

        def write(outgoing, frames, timing, status):
            try:
                outgoing[:] = self.output.popleft() if frames == BLOCK else bytes(frames * 2)
            except IndexError:
                outgoing[:] = SILENCE

        self.stream = sounddevice.RawOutputStream(samplerate=RATE, blocksize=BLOCK,
                                                  channels=1, dtype="int16", callback=write)
        self.stream.start()

    def set_input(self, enabled):
        if not enabled:
            self.source.mute(True)
            old, self.input_stream = self.input_stream, None
            if old is not None:
                old.close()
        elif self.input_stream is None:
            import sounddevice

            def read(data, frames, timing, status):
                if frames == BLOCK and not self.mute_requested.is_set():
                    self.source.capture(data)

            mic = sounddevice.RawInputStream(samplerate=RATE, blocksize=BLOCK,
                                              channels=1, dtype="int16", callback=read)
            try:
                mic.start()
            except Exception:
                mic.close()
                raise
            self.input_stream = mic
            self.source.mute(False)
        elif not self.input_stream.active:
            self.set_input(False)
            raise RuntimeError("Input device unavailable")
        elif not self.mute_requested.is_set():
            self.source.mute(False)

    def close(self):
        try:
            self.set_input(False)
        finally:
            super().close()
