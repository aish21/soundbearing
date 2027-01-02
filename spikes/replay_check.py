"""Phase 1: does a recording replay with exactly the output of the live run?

A throwaway measurement of src/soundbearing. Records a live session of both streams, with three
forced losses, replays it twice, then damages one sample in a copy to prove that the comparison
can fail.

Usage: python replay_check.py   (faint hiss, about 45 s; writes to %LOCALAPPDATA%, then deletes)
"""

import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from soundbearing.capture import WholePcSource
from soundbearing.events import EventLog, read_events
from soundbearing.game_source import GameSource
from soundbearing.pipeline import STREAMS, Pipeline
from soundbearing.recording import Recorder, Recording

HERE = Path(__file__).parent
SECONDS = 30
# After these blocks of a stream, its thread is held up for 300 ms.
HOLD_UPS = ({500, 2_100}, {1_300})


def run(log_path: Path, deliver, recorder: Recorder | None = None) -> dict:
    """The pipeline, with a stand-in for the later stages that hears every frame in order."""
    heard, position = [hashlib.sha256(), hashlib.sha256()], [0, 0]
    took: tuple[list, list] = ([], [])
    with EventLog(log_path) as log:
        pipeline = Pipeline(log.emit, recorder)

        def hearing(stream: int, take, ring):
            def on_block(data: bytes, arrived: float) -> None:
                take(data, arrived)
                while position[stream] < ring.written:
                    count = min(ring.written - position[stream], ring.capacity)
                    chunk = ring.read(position[stream], count)
                    heard[stream].update(chunk.samples.tobytes())
                    position[stream] = chunk.end
                took[stream].append(time.perf_counter() - arrived)

            return on_block

        started = time.perf_counter()
        deliver(hearing(0, pipeline.on_pc_block, pipeline.pc),
                hearing(1, pipeline.on_game_block, pipeline.game))  # fmt: skip
        elapsed = time.perf_counter() - started
    events = [(e.kind, e.frame, e.data) for e in read_events(log_path)[1:]]
    return {"events": events, "heard": [h.hexdigest() for h in heard], "frames": position,
            "elapsed": elapsed, "took": took}  # fmt: skip


def live(pid: int):
    def deliver(on_pc, on_game) -> None:
        def held_up(stream: int, on_block):
            blocks = [0]

            def taken(data: bytes, arrived: float) -> None:
                on_block(data, arrived)
                blocks[0] += 1
                if blocks[0] in HOLD_UPS[stream]:
                    time.sleep(0.3)

            return taken

        with WholePcSource(held_up(0, on_pc)), GameSource(pid, held_up(1, on_game)):
            time.sleep(SECONDS)

    return deliver


def replayed(path: Path):
    return lambda on_pc, on_game: Recording(path).replay(on_pc, on_game)


def main() -> None:
    folder = Path(os.environ["LOCALAPPDATA"]) / "soundbearing-spikes" / "replay"
    folder.mkdir(parents=True, exist_ok=True)
    session = folder / "session.sbrec"
    try:
        hiss = [sys.executable, str(HERE / "02_capture.py"), "play", "1", str(SECONDS + 6)]
        playing = subprocess.Popen([*hiss, str(folder / "played.npy")])  # the "game"
        time.sleep(3)
        with Recorder(session) as recorder:
            original = run(folder / "live.jsonl", live(playing.pid), recorder)
        playing.wait()
        for stream, name in enumerate(STREAMS):
            took = np.percentile(np.array(original["took"][stream]) * 1e6, [50, 99, 100])
            gaps = [data["frames"] / 48 for kind, _, data in original["events"]
                    if kind == "gap" and data["stream"] == name]  # fmt: skip
            print(f"Live, {name}: {original['frames'][stream] / 48_000:.2f} s of sound, "
                  f"gaps of {gaps} ms. From arrival to handled, per block, us: "
                  "median {:.0f}, p99 {:.0f}, max {:.0f}".format(*took))  # fmt: skip
        found = [(round(frame / 48_000, 2), data["offset"])
                 for kind, frame, data in original["events"] if kind == "lined_up"]  # fmt: skip
        print(f"Lined up {len(found)} times, at (seconds of the game's sound, offset): {found}")
        print(f"Recording: {session.stat().st_size / 1e6:.1f} MB")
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
