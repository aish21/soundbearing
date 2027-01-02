"""Saves captured sound to a file, and plays it back through the same code as live sound.

A replay must give exactly what the live run gave, so a recording holds every block as it
arrived, with its arrival time, and with the blocks of every stream in the one order they were
handled in. The reasons are in docs/decisions/0011-recording-and-replay.md.
"""

import json
import struct
from datetime import UTC, datetime
from pathlib import Path

from soundbearing.background_file import BackgroundFile
from soundbearing.capture import OnBlock

FORMAT = "SoundBearing recording"
VERSION = 2
# Before each block: which stream it belongs to (1 byte), and when it arrived, in seconds (8).
BEFORE = struct.Struct("<Bd")


class Recorder:
    """Writes each block to a file without making capture wait for the disk.

    The file is one line of text describing the format, then for each block its stream, its
    arrival time and its samples. Every block is the same length, so a crash can only spoil
    the last one.
    """

    def __init__(
        self, path: Path, rate: int = 48_000, block_frames: int = 480, channels: int = 2
    ) -> None:
        self._block_bytes = block_frames * channels * 4
        self._file = BackgroundFile(path, binary=True)
        header = {
            "format": FORMAT,
            "version": VERSION,
            "rate": rate,
            "block_frames": block_frames,
            "channels": channels,
            "started": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        self._file.write(json.dumps(header).encode() + b"\n")

    def on_block(self, data: bytes, arrived: float, stream: int = 0) -> None:
        """Save one block, the time it arrived, and the stream it came from."""
        if len(data) != self._block_bytes:
            raise ValueError(f"expected {self._block_bytes} bytes, got {len(data)}")
        self._file.write(BEFORE.pack(stream, arrived) + data)

    def close(self) -> None:
        """Write whatever is still waiting, then close the file."""
        self._file.close()

    def __enter__(self) -> "Recorder":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()


class Recording:
    """A saved session, which can be delivered again exactly as it first arrived."""

    def __init__(self, path: Path) -> None:
        self._path = path
        with open(path, "rb") as file:
            try:
                header = json.loads(file.readline(1_000))
                recognised = header["format"] == FORMAT
            except (ValueError, KeyError, TypeError):
                recognised = False
            self._sound_starts = file.tell()
        if not recognised:
            raise ValueError(f"{path} is not a SoundBearing recording")
        if header["version"] != VERSION:
            raise ValueError(f"{path} is version {header['version']}; this reads {VERSION}")
        self.rate: int = header["rate"]
        self.block_frames: int = header["block_frames"]
        self.channels: int = header["channels"]

    def replay(self, *on_blocks: OnBlock) -> int:
        """Deliver every block with its original arrival time, as fast as the file can be read.

        Give one function for each stream, in the order of their numbers. Blocks come in the
        order they were recorded in, whichever stream they belong to. Returns the number of
        blocks. A last block cut short by a crash is left out.
        """
        size = BEFORE.size + self.block_frames * self.channels * 4
        blocks = 0
        with open(self._path, "rb") as file:
            file.seek(self._sound_starts)
            while len(record := file.read(size)) == size:
                stream, arrived = BEFORE.unpack_from(record)
                if stream >= len(on_blocks):
                    raise ValueError(f"{self._path} holds stream {stream}: nothing to give it to")
                on_blocks[stream](record[BEFORE.size :], arrived)
                blocks += 1
        return blocks
