"""Takes sound from Windows, numbers it, and notices when some never arrived.

The reasons for this design are in docs/decisions/0009-whole-pc-capture.md.
"""

import math
import time
from collections.abc import Callable

import pyaudiowpatch as pa

from soundbearing.ring_buffer import RingBuffer

# Whatever delivers sound calls one of these with each block and the time it arrived, in
# seconds. Live capture and a replayed recording both do, so nothing after them can tell
# which it is listening to.
OnBlock = Callable[[bytes, float], None]


class Capture:
    """Stores each block, and keeps frame numbers in step with the clock.

    A frame's number says when it happened only if no sound goes missing unnoticed, and the
    capture library gives no warning when it does. So every block's arrival is compared with
    the clock. Sound that is only late catches up; lost sound never does.

    Lost sound is replaced by silence and reported as a "gap" event. Its `frame` is the first
    frame of the silence and its `frames` the length. The sound itself was lost up to a
    second earlier.

    Every half second in which nothing was lost, a "timed" event gives `frame_zero`. With it,
    a log alone shows how long after its sound arrived any event was sent.

    This never reads a clock. Its events carry the arrival time of the block that showed them.
    """

    def __init__(
        self,
        ring: RingBuffer,
        emit: Callable[..., None],
        rate: int = 48_000,
        window_s: float = 0.5,
    ) -> None:
        self._ring = ring
        self._emit = emit  # called as emit(kind, frame, clock, **details): see EventLog.emit
        self._rate = rate
        self._window_s = window_s
        self._on_time: float | None = None  # the lateness of a block that was not held up
        self._least_late = math.inf  # in the current window
        self._window_started = 0.0

    @property
    def frame_zero(self) -> float | None:
        """When frame 0 arrived, or would have had nothing held it up. None before any sound.

        Frame n arrived n / rate seconds later, so this places the stream on the arrival clock.
        """
        return self._on_time

    def on_block(self, data: bytes, arrived: float) -> None:
        """Store one block. `arrived` is in seconds, on any clock that never jumps."""
        self._ring.write(data)
        # Arrival time minus the time the count stands for. Only changes in it matter: it
        # rises when a block is held up, and rises for good by the length of any lost sound.
        late = arrived - self._ring.written / self._rate
        if self._on_time is None:
            self._on_time = late
        if self._least_late == math.inf:
            self._window_started = arrived
        self._least_late = min(self._least_late, late)
        if arrived - self._window_started < self._window_s:
            return
        # The least late block of a window was hardly held up, so what it shows is loss.
        behind_s = self._least_late - self._on_time
        lost = round(behind_s * self._rate / self._ring.block_frames)
        if lost > 0:
            frames = lost * self._ring.block_frames
            self._emit("gap", self._ring.written, arrived, frames=frames)
            self._ring.skip(lost)
        else:
            self._on_time = self._least_late  # the two clocks drift apart slowly: follow them
            self._emit("timed", self._ring.written, arrived, frame_zero=self._on_time)
        self._least_late = math.inf


class WholePcSource:
    """Delivers everything the PC plays, as Windows mixes it, in blocks of 10 ms.

    Windows sends nothing while nothing is playing, and frame numbers would then fall behind
    the clock. So this also plays silence, which keeps the blocks coming.
    """

    def __init__(
        self,
        on_block: OnBlock,
        rate: int = 48_000,
        block_frames: int = 480,
        channels: int = 2,
    ) -> None:
        self._on_block = on_block
        self._format = (rate, block_frames, channels)

    def __enter__(self) -> "WholePcSource":
        rate, block_frames, channels = self._format

        def callback(data, _frames, _time, _status):
            self._on_block(data, time.perf_counter())
            return None, pa.paContinue

        self._audio = pa.PyAudio()
        try:
            device = self._audio.get_default_wasapi_loopback()
            found = (int(device["defaultSampleRate"]), device["maxInputChannels"])
            if found != (rate, channels):
                raise ValueError(f"the output is {found[0]} Hz with {found[1]} channels")
            # A tenth of a second at a time, so that Python is woken for this as rarely as
            # Windows allows.
            silence = bytes(10 * block_frames * channels * 4)
            self._silence = self._audio.open(
                rate,
                channels,
                pa.paFloat32,
                output=True,
                output_device_index=self._audio.get_default_wasapi_device(d_out=True)["index"],
                frames_per_buffer=10 * block_frames,
                stream_callback=lambda *_: (silence, pa.paContinue),
            )
            self._stream = self._audio.open(
                rate,
                channels,
                pa.paFloat32,
                input=True,
                input_device_index=device["index"],
                frames_per_buffer=block_frames,
                stream_callback=callback,
            )
        except BaseException:
            self._audio.terminate()
            raise
        return self

    def __exit__(self, *_exc) -> None:
        self._stream.close()
        self._silence.close()
        self._audio.terminate()
