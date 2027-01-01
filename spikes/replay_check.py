"""Phase 1: does a recording replay with exactly the output of the live run?

A throwaway measurement of src/soundbearing. Records a live session with three forced losses,
replays it twice, then damages one sample in a copy to prove that the comparison can fail.

Usage: python replay_check.py   (faint hiss, about 45 s; writes to %LOCALAPPDATA%, then deletes)
"""

import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from soundbearing.capture import Capture, WholePcSource
from soundbearing.events import EventLog, read_events
from soundbearing.recording import Recorder, Recording
from soundbearing.ring_buffer import RingBuffer

HERE = Path(__file__).parent
SECONDS = 30
HOLD_UPS = (500, 1_300, 2_100)  # after these blocks, capture is held up for 300 ms


def run(log_path: Path, deliver) -> dict:
    """Capture, with a stand-in for the later stages that hears every frame in order."""
    ring, heard, position, took = RingBuffer(), hashlib.sha256(), [0], []
    with EventLog(log_path) as log:
        capture = Capture(ring, log.emit)

        def on_block(data: bytes, arrived: float) -> None:
            capture.on_block(data, arrived)
            while position[0] < ring.written:
                chunk = ring.read(position[0], min(ring.written - position[0], ring.capacity))
                heard.update(chunk.samples.tobytes())
                position[0] = chunk.end

        started = time.perf_counter()
        deliver(on_block, took)
        elapsed = time.perf_counter() - started
    events = [(e.kind, e.frame, e.data) for e in read_events(log_path)[1:]]
    return {"events": events, "heard": heard.hexdigest(), "frames": position[0],
            "elapsed": elapsed, "took": took}  # fmt: skip


def live(path: Path):
    def deliver(on_block, took: list) -> None:
        blocks = [0]

        def recorded_and_held_up(data: bytes, arrived: float) -> None:
            recorder.on_block(data, arrived)
            on_block(data, arrived)
            took.append(time.perf_counter() - arrived)
            blocks[0] += 1
            if blocks[0] in HOLD_UPS:
                time.sleep(0.3)

        hiss = [sys.executable, str(HERE / "02_capture.py"), "play", "1", str(SECONDS + 6)]
        playing = subprocess.Popen([*hiss, str(path.with_suffix(".npy"))])
        time.sleep(3)
        with Recorder(path) as recorder, WholePcSource(recorded_and_held_up):
            time.sleep(SECONDS)
        playing.wait()

    return deliver


def replayed(path: Path):
    return lambda on_block, _took: Recording(path).replay(on_block)


def main() -> None:
    folder = Path(os.environ["LOCALAPPDATA"]) / "soundbearing-spikes" / "replay"
    folder.mkdir(parents=True, exist_ok=True)
    session = folder / "session.sbrec"
    try:
        original = run(folder / "live.jsonl", live(session))
        took = np.percentile(np.array(original["took"]) * 1e6, [50, 99, 100])
        gaps = [data["frames"] / 48 for kind, _, data in original["events"] if kind == "gap"]
        print(f"Live: {original['frames'] / 48_000:.2f} s of sound, "
              f"{session.stat().st_size / 1e6:.1f} MB, gaps of {gaps} ms")  # fmt: skip
        print("In the capture thread, per block, us: median {:.0f}, p99 {:.0f}, max {:.0f}"
              .format(*took))  # fmt: skip
        for attempt in (1, 2):
            again = run(folder / f"replay{attempt}.jsonl", replayed(session))
            same = all(again[key] == original[key] for key in ("events", "heard", "frames"))
            speed = SECONDS / again["elapsed"]
            print(f"Replay {attempt}: identical sound and events: {same}; "
                  f"took {again['elapsed']:.3f} s, {speed:.0f} times real time")  # fmt: skip

        damaged = bytearray(session.read_bytes())
        damaged[len(damaged) // 2] ^= 1  # one bit of one sample
        (folder / "damaged.sbrec").write_bytes(damaged)
        control = run(folder / "control.jsonl", replayed(folder / "damaged.sbrec"))
        print(f"Control, one bit changed: identical sound: {control['heard'] == original['heard']}")
    finally:
        for file in folder.iterdir():
            file.unlink()  # the recordings hold whatever the PC was playing
        folder.rmdir()


if __name__ == "__main__":
    main()
