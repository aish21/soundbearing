"""Everything after the sources. Both streams come in here, one block at a time.

The whole PC and the game arrive on two threads, and a replay has only one. So each block is
recorded and handled under one lock: the order in the recording is then the order things
happened in, and a replay repeats it. The two streams are lined up here too, for the same
reason. The reasons are in docs/decisions/0012-game-only-stream.md.
"""

import functools
import threading
from collections.abc import Callable

from soundbearing.capture import Capture
from soundbearing.line_up import LineUp
from soundbearing.recording import Recorder
from soundbearing.ring_buffer import RingBuffer

STREAMS = ("pc", "game")  # a stream's number, in a recording, is its place here


class Pipeline:
    """Takes blocks from both streams, and gives each stream a ring of its own.

    `emit` is called as emit(kind, frame, clock, **details), as by EventLog.emit. Events
    about one stream say which, as `stream`. `line_up` says how far apart the streams are.
    """

    def __init__(self, emit: Callable[..., None], recorder: Recorder | None = None) -> None:
        self.pc, self.game = RingBuffer(), RingBuffer()
        self.line_up = LineUp(self.pc, self.game, emit)
        self._emit = emit
        self._recorder = recorder
        self._turn = threading.Lock()
        self._captures = [
            Capture(ring, functools.partial(self._noticed, name))
            for ring, name in zip((self.pc, self.game), STREAMS, strict=True)
        ]

    def on_pc_block(self, data: bytes, arrived: float) -> None:
        """Take one block of the whole PC's sound. Give this to the source, or to a replay."""
        self._take(0, data, arrived)

    def on_game_block(self, data: bytes, arrived: float) -> None:
        """Take one block of the game's sound alone."""
        self._take(1, data, arrived)

    def _take(self, stream: int, data: bytes, arrived: float) -> None:
        # Held for the tens of microseconds a block takes, so neither source waits long.
        with self._turn:
            if self._recorder:
                self._recorder.on_block(data, arrived, stream)
            self._captures[stream].on_block(data, arrived)
            pc, game = (capture.frame_zero for capture in self._captures)
            if stream == 1 and pc is not None:
                self.line_up.step(arrived, game - pc)

    def _noticed(self, stream: str, kind: str, frame: int, clock: float, **details) -> None:
        if kind == "gap":
            self.line_up.gap(stream, frame + details["frames"])
        self._emit(kind, frame, clock, stream=stream, **details)
