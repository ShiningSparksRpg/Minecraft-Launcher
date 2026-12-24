"""Bounded in-memory voice buffers. Audio devices open only on explicit start."""
import asyncio
from collections import deque
from fractions import Fraction
from threading import Lock

from aiortc import AudioStreamTrack
from av import AudioFrame, AudioResampler

RATE = 48000
BLOCK = RATE // 50
SILENCE = bytes(BLOCK * 2)


def next_block(deadline, now):
    """Preserve 20 ms pacing across late timer wakes, without replay after a stall."""
    interval = BLOCK / RATE
    if now - deadline >= interval:
        return now + interval
    return deadline + interval


class Microphone(AudioStreamTrack):
    def __init__(self):
        super().__init__()
        self.frames = deque(maxlen=4)
        self.guard = Lock()
        self.muted = False
        self.pts = 0
        self.deadline = None

    def capture(self, data):
        if self.guard.acquire(blocking=False):
            try:
                if not self.muted and self.readyState == "live" and len(data) == len(SILENCE):
                    self.frames.append(bytes(data))
            finally:
                self.guard.release()

    def mute(self, value):
        with self.guard:
            self.muted = bool(value)
            self.frames.clear()

    def stop(self):
        self.mute(True)
        super().stop()

    async def recv(self):
        loop = asyncio.get_running_loop()
        if self.deadline is None:
            self.deadline = loop.time()
        await asyncio.sleep(max(0, self.deadline - loop.time()))
        self.deadline = next_block(self.deadline, loop.time())
        frame = AudioFrame(format="s16", layout="mono", samples=BLOCK)
        with self.guard:
            frame.planes[0].update(self.frames.popleft() if self.frames and not self.muted else SILENCE)
        frame.pts = self.pts
        frame.sample_rate = RATE
        frame.time_base = Fraction(1, RATE)
        self.pts += BLOCK
        return frame


class Headset:
    def __init__(self):
        self.source = Microphone()
        self.output = deque(maxlen=6)
        self.stream = None

    def callback(self, incoming, outgoing, frames, timing, status):
        if frames != BLOCK:
            outgoing[:] = bytes(frames * 2)
            return
        self.source.capture(incoming)
        try:
            outgoing[:] = self.output.popleft()
        except IndexError:
            outgoing[:] = SILENCE

    def start(self):
        import sounddevice
        if self.stream is not None or self.source.readyState != "live":
            raise RuntimeError("Audio session already used")
        self.stream = sounddevice.RawStream(samplerate=RATE, blocksize=BLOCK, channels=1,
                                            dtype="int16", callback=self.callback)
        try:
            self.stream.start()
        except Exception:
            self.close()
            raise

    async def play(self, track):
        convert = AudioResampler(format="s16", layout="mono", rate=RATE, frame_size=BLOCK)
        while self.source.readyState == "live":
            received = await track.recv()
            if self.source.readyState != "live":
                break
            for frame in convert.resample(received):
                self.output.append(bytes(frame.planes[0])[:len(SILENCE)])

    def close(self):
        self.source.stop()
        stream, self.stream = self.stream, None
        try:
            if stream is not None:
                stream.close()
        finally:
            self.output.clear()
