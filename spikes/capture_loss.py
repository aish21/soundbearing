"""Phase 1: does capture's own check for lost sound agree with the truth?

A throwaway measurement of src/soundbearing/capture.py. A second recorder, in its own idle
process, captures the same sound. What it has and capture lacks is the truth.

Usage: pip install --no-deps -e .   (once, from the repository root)
       python capture_loss.py MODELS_DIR   (faint hiss, about 50 s; after prepare.py)
"""

import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"  # read once, when NumPy is first imported

import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
from ring_buffer import BLOCK, RATE, script  # the other spike, in this folder

from soundbearing.capture import Capture, WholePcSource
from soundbearing.ring_buffer import RingBuffer

HERE = Path(__file__).parent


def one_run(work, threads: int = 1, stall_s: float = 0) -> dict:
    """Four seconds of load between quiet spells, so the first and last blocks are prompt."""
    ring, blocks, stop, runs, gaps = RingBuffer(), [], threading.Event(), [0], []
    capture = Capture(ring, lambda kind, *_, **data: kind == "gap" and gaps.append(data["frames"]))

    def on_block(data: bytes, arrived: float) -> None:
        capture.on_block(data, arrived)
        blocks.append((arrived, data))
        if stall_s and len(blocks) in (200, 300, 400):
            time.sleep(stall_s)  # holds up the thread that the sound arrives on

    def heavy_reader() -> None:
        while not stop.is_set():
            work(ring.read(ring.written - RATE, RATE).samples)
            runs[0] += 1

    readers = [threading.Thread(target=heavy_reader) for _ in range(threads)]
    with WholePcSource(on_block):
        time.sleep(1.5)
        for reader in readers:
            reader.start()
        time.sleep(4)
        stop.set()
        for reader in readers:
            reader.join()
        time.sleep(1.5)  # a loss is found up to a second after it happens
    return {"blocks": blocks, "gaps": gaps, "runs": runs[0]}


def position(block: tuple[float, bytes], reference: dict) -> int:
    """The frame in the idle recording at which this block starts."""
    arrived, data = block
    sound = np.frombuffer(data, np.float32).reshape(-1, 2)
    near = int(np.searchsorted(reference["times"], arrived)) * BLOCK
    low = max(0, near - RATE // 2)
    piece = reference["sound"][low : near + RATE // 2]
    rows = np.flatnonzero((piece == sound[0]).all(axis=1))
    starts = [low + r for r in rows if np.array_equal(piece[r : r + BLOCK], sound)]
    if len(starts) != 1:
        raise ValueError(f"a block matches the idle recording in {len(starts)} places, not 1")
    return starts[0]


def main(models: Path) -> None:
    benchmark = script("06_baseline_classifier/benchmark.py")
    _, size, classify = benchmark.load(models, 1)["EfficientAT mn10, repeated to 10 s"]

    def greedy(_sound) -> None:
        total = 0
        for i in range(1_000_000):  # plain Python: never gives way unless it is made to
            total += i

    loads = {
        "nothing": lambda _sound: time.sleep(0.1),
        "slowest model": lambda sound: classify(sound[:size, 0].copy()),
        "greedy Python loop": greedy,
    }
    idle = loads["nothing"]
    plan = {
        "nothing": lambda: one_run(idle),
        "slowest model": lambda: one_run(loads["slowest model"]),
        "greedy Python loop": lambda: one_run(loads["greedy Python loop"]),
        "three greedy Python loops": lambda: one_run(loads["greedy Python loop"], threads=3),
        "capture held up for 300 ms, three times": lambda: one_run(idle, stall_s=0.3),
        "the same again": lambda: one_run(idle, stall_s=0.3),
    }
    with tempfile.TemporaryDirectory() as folder:
        stop_file = Path(folder) / "stop"
        hiss = [sys.executable, str(HERE / "02_capture.py"), "play", "1", "600"]
        playing = subprocess.Popen([*hiss, str(Path(folder) / "played.npy")])
        recorder = [sys.executable, str(HERE / "ring_buffer.py"), "record", str(stop_file)]
        recording = subprocess.Popen(recorder)
        try:
            time.sleep(3)
            runs = [(name, run()) for name, run in plan.items()]
            time.sleep(0.5)
        finally:
            stop_file.touch()
            recording.wait(30)
            playing.terminate()
            playing.wait()
        with np.load(stop_file.with_suffix(".npz")) as saved:
            reference = dict(saved)

    print("| Load | Times the load ran | Truly lost, ms | Capture reported, ms | Gaps reported "
          "| Frame numbers off by, ms |\n|" + "---|" * 6)  # fmt: skip
    for name, r in runs:
        blocks = r["blocks"]
        passed = position(blocks[-1], reference) - position(blocks[0], reference)
        lost = passed - (len(blocks) - 1) * BLOCK
        reported = sum(r["gaps"])
        ms = 1000 / RATE
        print(f"| {name} | {r['runs']} | {lost * ms:.0f} | {reported * ms:.0f} | {len(r['gaps'])} "
              f"| {(reported - lost) * ms:+.0f} |")  # fmt: skip


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]).resolve())
