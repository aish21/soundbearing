"""Phase 1 design question: can a stage write its events straight to disk, or must it hand them on?

Throwaway. Times three ways of recording 20,000 events, and then the finished log, as seen by
the thread that emits them.

Usage: python event_log.py   (about 10 s; writes to %LOCALAPPDATA%, outside OneDrive)
"""

import json
import os
import queue
import threading
import time
from pathlib import Path

import numpy as np

from soundbearing.events import EventLog, read_events

COUNT = 20_000
EVENT = {"kind": "gap", "frame": 123_456_789, "clock": 899212.6917349, "data": {"frames": 1440}}


def timed(emit) -> str:
    took = []
    for _ in range(COUNT):
        started = time.perf_counter()
        emit()
        took.append((time.perf_counter() - started) * 1e6)
    return " | ".join(f"{value:.1f}" for value in np.percentile(took, [50, 99, 99.9, 100]))


def main() -> None:
    folder = Path(os.environ["LOCALAPPDATA"]) / "soundbearing-spikes" / "event_log"
    folder.mkdir(parents=True, exist_ok=True)
    print("| Way | Median us | p99 | p99.9 | Max |\n|---|---|---|---|---|")

    with (folder / "flushed.jsonl").open("w", encoding="utf-8") as file:

        def flushed() -> None:
            file.write(json.dumps(EVENT) + "\n")
            file.flush()

        print(f"| Write and flush each event | {timed(flushed)} |")

    with (folder / "buffered.jsonl").open("w", encoding="utf-8") as file:

        def buffered() -> None:
            file.write(json.dumps(EVENT) + "\n")

        print(f"| Write, flush when Python chooses | {timed(buffered)} |")

    waiting: queue.SimpleQueue = queue.SimpleQueue()

    def writer() -> None:
        with (folder / "queued.jsonl").open("w", encoding="utf-8") as file:
            while (event := waiting.get()) is not None:
                file.write(json.dumps(event) + "\n")
                if waiting.empty():
                    file.flush()

    thread = threading.Thread(target=writer)
    thread.start()
    print(f"| Hand to a queue; another thread writes | {timed(lambda: waiting.put(EVENT))} |")
    waiting.put(None)
    thread.join()
    with EventLog(folder / "finished.jsonl") as log:
        took = timed(lambda: log.emit("gap", 123_456_789, 899212.6917349, frames=1440))
        print(f"| The finished log: make the line, hand it to a queue | {took} |")
    print(f"Events in the finished log: {len(read_events(folder / 'finished.jsonl')) - 1}")
    lines = (folder / "queued.jsonl").read_text(encoding="utf-8").splitlines()
    print(f"Lines written through the queue: {len(lines)} of {COUNT}, last: {lines[-1]}")
    for name in ("flushed", "buffered", "queued", "finished"):
        (folder / f"{name}.jsonl").unlink()
    folder.rmdir()


if __name__ == "__main__":
    main()
