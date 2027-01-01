"""Keeps the newest sound, so that capture never waits for a slow reader.

The reasons for this design are in docs/decisions/0008-ring-buffer.md.
"""

import threading
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Chunk:
    """Sound taken from the ring."""

    start: int  # number of the first frame, counted from when capture began
    samples: np.ndarray  # shaped (frames, channels)
    lost: int  # frames asked for that had already been overwritten

    @property
    def end(self) -> int:
        """Where the next read should start."""
        return self.start + len(self.samples)


class RingBuffer:
    """One writer, any number of readers. Each reader remembers its own position."""

    def __init__(self, blocks: int = 200, block_frames: int = 480, channels: int = 2) -> None:
        self.block_frames = block_frames
        self.channels = channels
        self.capacity = blocks * block_frames
        self._slots: list[np.ndarray | None] = [None] * blocks
        self._silence = np.frombuffer(bytes(block_frames * channels * 4), np.float32)
        self._silence = self._silence.reshape(-1, channels)
        self._blocks_written = 0
        self._lock = threading.Lock()

    @property
    def written(self) -> int:
        """Frames written since the start. Never reset, so a frame's number is also its time."""
        return self._blocks_written * self.block_frames

    def write(self, block: bytes) -> None:
        """Store one block of 32-bit float samples, replacing the oldest.

        Takes bytes because Python never lets them change: a reader can use a block safely
        after the lock is released, and even after the block has left the ring.
        """
        samples = np.frombuffer(block, np.float32).reshape(-1, self.channels)
        if len(samples) != self.block_frames:
            raise ValueError(f"expected {self.block_frames} frames, got {len(samples)}")
        with self._lock:
            self._slots[self._blocks_written % len(self._slots)] = samples
            self._blocks_written += 1

    def skip(self, blocks: int) -> None:
        """Move on as if `blocks` blocks of silence had been written: for sound that was lost."""
        with self._lock:
            first = self._blocks_written
            self._blocks_written += blocks
            still_held = max(first, self._blocks_written - len(self._slots))
            for number in range(still_held, self._blocks_written):
                self._slots[number % len(self._slots)] = self._silence

    def read(self, start: int, count: int) -> Chunk | None:
        """Return `count` frames from `start`, or None if they have not all arrived yet.

        If some were already overwritten, the chunk begins at the oldest frame left instead,
        and says how many were lost.
        """
        if start < 0 or not 0 < count <= self.capacity:
            raise ValueError(f"cannot read {count} frames from frame {start}")
        with self._lock:
            oldest = max(0, self.written - self.capacity)
            lost = max(0, oldest - start)
            start += lost
            if start + count > self.written:
                return None
            first = start // self.block_frames
            last = (start + count - 1) // self.block_frames
            picked = [self._slots[n % len(self._slots)] for n in range(first, last + 1)]
        # Joining is the slow part, and blocks never change, so the lock is not needed for it.
        skip = start - first * self.block_frames
        return Chunk(start, np.concatenate(picked)[skip : skip + count], lost)
