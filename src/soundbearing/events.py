"""A record of what every stage noticed, for measuring latency and for checking replays.

The reasons for this design are in docs/decisions/0010-event-log.md.
"""

import json
import queue
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

VERSION = 1


@dataclass(frozen=True)
class Event:
    kind: str  # what happened, such as "gap"
    frame: int  # where in the sound it happened. The same when a recording is replayed
    clock: float  # when the tool knew, in seconds. Different on every run
    data: dict  # details, which depend on the kind


class EventLog:
    """Writes events to a file, one to a line, without making the sender wait for the disk."""

    def __init__(
        self, path: Path, rate: int = 48_000, block_frames: int = 480, channels: int = 2
    ) -> None:
        # Opened here and not in the writer thread, so that a bad path fails where it is seen.
        self._file = open(path, "w", encoding="utf-8", newline="\n")
        self._waiting: queue.SimpleQueue[str | None] = queue.SimpleQueue()
        self._closed = False
        self._writer = threading.Thread(target=self._write, daemon=True)
        self._writer.start()
        self.emit(
            "header",
            0,
            time.perf_counter(),
            version=VERSION,
            rate=rate,
            block_frames=block_frames,
            channels=channels,
            started=datetime.now(UTC).isoformat(timespec="seconds"),
        )

    def emit(self, kind: str, frame: int, clock: float, **data) -> None:
        """Record an event. The line is made here and written by another thread."""
        # Made here, so that a value which cannot be written fails in the stage that sent it.
        line = json.dumps({"kind": kind, "frame": int(frame), "clock": float(clock), "data": data})
        if self._closed:
            raise ValueError("the log is closed")
        self._waiting.put(line)

    def close(self) -> None:
        """Write whatever is still waiting, then close the file."""
        self._closed = True
        self._waiting.put(None)
        self._writer.join()
        self._file.close()

    def _write(self) -> None:
        while (line := self._waiting.get()) is not None:
            self._file.write(line + "\n")
            if self._waiting.empty():
                self._file.flush()  # a crash then loses only what was still waiting

    def __enter__(self) -> "EventLog":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()


def read_events(path: Path) -> list[Event]:
    """Every event in a log, the header first."""
    with open(path, encoding="utf-8") as file:
        return [Event(**json.loads(line)) for line in file]
