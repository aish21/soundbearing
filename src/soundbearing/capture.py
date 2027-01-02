"""Takes sound from Windows, numbers it, and notices when some never arrived.

The reasons for this design are in docs/decisions/0009-whole-pc-capture.md.
"""

import contextlib
import math
import threading
import time
from collections.abc import Callable

import comtypes
import pyaudiowpatch as pa

from soundbearing import outputs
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
    """Delivers everything the PC plays on one output, as Windows mixes it, in blocks of 10 ms.

    Windows sends nothing while nothing is playing, and frame numbers would then fall behind
    the clock. So this also plays silence, which keeps the blocks coming.

    Windows mixes sound for one output at a time. Given the game's process id, this listens
    on the output the game is playing on, and moves when the game does. Blocks stop for a
    tenth of a second while it moves, which Capture reports as lost sound. Without a game it
    listens on the default output and stays there. The reasons are in
    docs/decisions/0013-output-changes.md.

    `output` is the name of the output being listened on. It is None while there is none
    that can be listened on, and `error` then says why.
    """

    def __init__(
        self,
        on_block: OnBlock,
        rate: int = 48_000,
        block_frames: int = 480,
        channels: int = 2,
        game: int | None = None,
        check_s: float = 1.0,
    ) -> None:
        self._on_block = on_block
        self._format = (rate, block_frames, channels)
        self._game = game
        self._check_s = check_s  # how often Windows is asked where the game is playing
        self._audio: pa.PyAudio | None = None
        self._opened, self._stopping = threading.Event(), threading.Event()
        self.output: str | None = None
        self.error: Exception | None = None

    def __enter__(self) -> "WholePcSource":
        if self._game is None:
            self._open(None)
            return self
        self._thread = threading.Thread(target=self._follow, name="whole-pc-source", daemon=True)
        self._thread.start()
        self._opened.wait()
        return self

    def __exit__(self, *_exc) -> None:
        if self._game is not None:
            self._stopping.set()
            self._thread.join()
        self._close()

    def _follow(self) -> None:
        # Everything that touches Windows' sound objects happens on this one thread.
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        chosen: str | None = None  # Windows' id for the output, whether or not it could be used
        tried = False
        try:
            while True:
                try:
                    wanted = outputs.choose(outputs.look(self._game), chosen)
                except (OSError, comtypes.COMError) as error:
                    # Windows could not say just now. Keep what there is, and ask again.
                    if not tried:
                        self.error = error.with_traceback(None)
                else:
                    if wanted != chosen or not tried:
                        chosen, tried = wanted, True
                        self._move(wanted)
                self._opened.set()
                if self._stopping.wait(self._check_s):
                    break
        finally:
            self._opened.set()
            comtypes.CoUninitialize()

    def _move(self, output: str | None) -> None:
        self._close()
        self.error = None
        try:
            if output is None:
                raise LookupError("no output is plugged in and switched on")
            self._open(outputs.name(output))
        except Exception as error:  # noqa: BLE001 (kept for whoever is using the source)
            # Left as it is until the game plays somewhere else: asking again would not help.
            self.error = error.with_traceback(None)

    def _open(self, name: str | None) -> None:
        """Listen on the output with this name, or on the default output."""
        rate, block_frames, channels = self._format

        def callback(data, _frames, _time, _status):
            self._on_block(data, time.perf_counter())
            return None, pa.paContinue

        # Made afresh each time, because it reads the list of outputs only when it is made.
        audio = pa.PyAudio()
        try:
            if name is None:
                speaker = audio.get_default_wasapi_device(d_out=True)
            else:
                every = audio.get_device_info_generator_by_host_api(host_api_type=pa.paWASAPI)
                named = (o for o in every if o["name"] == name and o["maxOutputChannels"])
                speaker = next(named, None)
                if speaker is None:
                    raise LookupError(f"the capture library has no output called {name}")
            device = audio.get_wasapi_loopback_analogue_by_dict(speaker)
            found = (int(device["defaultSampleRate"]), device["maxInputChannels"])
            if found != (rate, channels):
                raise ValueError(f"the output is {found[0]} Hz with {found[1]} channels")
            # A tenth of a second at a time, so that Python is woken for this as rarely as
            # Windows allows.
            silence = bytes(10 * block_frames * channels * 4)
            self._silence = audio.open(
                rate,
                channels,
                pa.paFloat32,
                output=True,
                output_device_index=speaker["index"],
                frames_per_buffer=10 * block_frames,
                stream_callback=lambda *_: (silence, pa.paContinue),
            )
            self._stream = audio.open(
                rate,
                channels,
                pa.paFloat32,
                input=True,
                input_device_index=device["index"],
                frames_per_buffer=block_frames,
                stream_callback=callback,
            )
        except BaseException:
            audio.terminate()
            raise
        self._audio, self.output = audio, speaker["name"]

    def _close(self) -> None:
        if self._audio is None:
            return
        # An output that has been unplugged may refuse to be closed. It is gone either way.
        with contextlib.suppress(OSError):
            self._stream.close()
            self._silence.close()
        self._audio.terminate()
        self._audio = self.output = None
