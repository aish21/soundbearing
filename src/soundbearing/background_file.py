"""A file that is written by its own thread.

Capture, and anything else that must keep pace with the sound, can then record things without
ever waiting for the disk. The reasons are in docs/decisions/0010-event-log.md.
"""

import queue
import threading
from pathlib import Path


class BackgroundFile:
    """Accepts text or bytes at once, and writes them in the order they were given."""

    def __init__(self, path: Path, binary: bool = False) -> None:
        # Opened here and not in the writer thread, so that a bad path fails where it is seen.
        if binary:
            self._file = open(path, "wb")
        else:
            self._file = open(path, "w", encoding="utf-8", newline="\n")
        self._waiting: queue.SimpleQueue = queue.SimpleQueue()
        self._closed = False
        self._writer = threading.Thread(target=self._write, daemon=True)
        self._writer.start()

    def write(self, content: str | bytes) -> None:
        """Hand over something to be written. Returns without waiting for the disk."""
        if self._closed:
            raise ValueError("the file is closed")
        self._waiting.put(content)

    def close(self) -> None:
        """Write whatever is still waiting, then close the file."""
        self._closed = True
        self._waiting.put(None)
        self._writer.join()
        self._file.close()

    def _write(self) -> None:
        while (content := self._waiting.get()) is not None:
            self._file.write(content)
            if self._waiting.empty():
                self._file.flush()  # a crash then loses only what was still waiting
