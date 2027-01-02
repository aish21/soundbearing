"""Finds how far apart the two streams are, by matching their sound.

The same sound reaches the whole-PC stream and the game-only stream at different frame
numbers, and the difference is new on every start. The reasons for finding it this way are
in docs/decisions/0012-game-only-stream.md.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from soundbearing.ring_buffer import RingBuffer

RATE = 48_000
PIECE = RATE  # how much of the game's sound is matched each time: 1 second
SEARCH = RATE // 10  # how far either side of the expected place to look: 100 ms
APART = RATE // 1_000  # places within 1 ms of the best one count as the same answer
ENOUGH = 0.1  # the least a fit may score: a margin, since the next rule does most of the work
CLEAR = 2  # how many times better than every other place the best must be
BEHIND = round(0.037 * RATE)  # how much later than the whole PC the game's sound usually arrives
UNTIL_FOUND = RATE  # match every second until the streams are lined up
ONCE_FOUND = 10 * RATE  # and every 10 seconds after that, as a check


@dataclass(frozen=True)
class Fit:
    place: int  # where in the longer sound the piece fits best, in frames from its start
    score: float  # 1 if they are the same sound there, about 0 if they are unrelated
    next_best: float  # the best score at any other place

    @property
    def clear(self) -> bool:
        """Whether one place fits so much better than the rest that it can be trusted."""
        return self.score >= ENOUGH and self.score >= CLEAR * self.next_best


def fit(piece: np.ndarray, within: np.ndarray) -> Fit | None:
    """Find where `piece` fits best in the longer `within`, or None if there is too little to go on.

    Each is one channel. Sound that repeats, such as a steady note, fits equally well in
    several places: the answer then says so, by its `next_best`.
    """
    # Most sound is mostly bass, which changes slowly, and so fits nearly as well a little to
    # either side of the right place. The change from each sample to the next leaves the
    # slow part out, and the right place then stands out sharply.
    piece, within = np.diff(piece), np.diff(within)
    places = len(within) - len(piece) + 1
    loudness = piece @ piece
    total = np.concatenate(([0.0], np.cumsum(within**2)))
    under = total[len(piece) :] - total[:places]  # the loudness of `within` under each place
    # A silent piece fits nowhere. And if `within` is silent under some places, too few are
    # left to show that the best of them is better than the rest.
    if not loudness or under.min() <= 1e-9 * total[-1]:
        return None
    # The piece multiplied against every place at once, by way of the pitches in each.
    size = 1 << (len(within) - 1).bit_length()
    products = np.fft.irfft(np.fft.rfft(within, size) * np.conj(np.fft.rfft(piece, size)), size)
    # Divided by the loudness of both, so that 1 means the same sound at any volume.
    scores = products[:places] / np.sqrt(loudness * under)
    best = int(scores.argmax())
    score = float(scores[best])
    scores[max(0, best - APART) : best + APART + 1] = 0
    return Fit(best, score, float(scores.max()))


class LineUp:
    """Keeps `offset`: frame g of the game is the same sound as frame g + offset of the PC.

    Until the first match, `offset` is what the arrival times suggest, and `lined_up` is
    False. Each match that can be trusted is reported as a "lined_up" event, whose `frame`
    is the game's frame where the matched piece ended. Everything here is decided by frame
    numbers and recorded arrival times, so a replay lines up in exactly the same way.
    """

    def __init__(self, pc: RingBuffer, game: RingBuffer, emit: Callable[..., None]) -> None:
        self._pc, self._game, self._emit = pc, game, emit
        self.offset: int | None = None
        self.lined_up = False
        self._matched = False  # ever
        self._next = 0  # the game's frame where the next piece to match begins, at the earliest
        self._clear_from = {"pc": 0, "game": 0}  # where each stream's sound is whole again
        # Capture waits while a match is made. The first one costs twice as much, because
        # numpy sets itself up then: so make it now, before there is any sound to keep waiting.
        ticks = (-1.0) ** np.arange(PIECE + 2 * SEARCH)
        fit(ticks[:PIECE], ticks)

    def gap(self, stream: str, ends: int) -> None:
        """Say that `stream` lost sound, replaced by silence up to its frame `ends`.

        What comes back may be placed differently, so the answer is in doubt until the next
        match, which uses only sound from after the gap.
        """
        self._clear_from[stream] = ends
        self.lined_up = False
        self._next = 0  # as soon as the sound is whole again

    def step(self, apart: float) -> None:
        """Match if it is time to. Call this after each block of the game's sound.

        `apart` is how much later the game's frame 0 arrived than the whole PC's, in seconds.
        """
        expected = round(apart * RATE) - BEHIND
        if not self._matched:
            self.offset = expected
        # The piece, and everywhere it is looked for, must come after any lost sound.
        clear_from = max(self._clear_from["game"], self._clear_from["pc"] - expected + SEARCH)
        first = max(self._next, clear_from)
        if self._game.written < first + PIECE:
            return
        within = self._pc.read(first + expected - SEARCH, PIECE + 2 * SEARCH)
        if within is None:
            return  # the whole PC's side of it has not all arrived: try again at the next block
        piece = self._game.read(first, PIECE)
        self._next = first + (ONCE_FOUND if self.lined_up else UNTIL_FOUND)
        if piece.lost or within.lost:
            return  # one stream stood still for so long that the other's sound has gone
        found = fit(_one_channel(piece.samples), _one_channel(within.samples))
        if found is None or not found.clear:
            return  # silence, or sound that fits in several places: keep the last answer
        self.offset = within.start + found.place - first
        self.lined_up = self._matched = True
        self._next = first + ONCE_FOUND
        self._emit(
            "lined_up",
            first + PIECE,
            time.perf_counter(),  # read after the match, so that a log shows what it cost
            stream="game",
            offset=self.offset,
            score=round(found.score, 3),
            next_best=round(found.next_best, 3),
        )


def _one_channel(samples: np.ndarray) -> np.ndarray:
    # Both ears added together. Written out, which is several times faster than numpy's sum.
    return samples[:, 0].astype(np.float64) + samples[:, 1]
