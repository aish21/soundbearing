"""Phase 1: how long after a sound is played does the finished pipeline have it?

A throwaway measurement of src/soundbearing. A helper program plays faint noise as "the game",
and notes when it handed each block to Windows. Noise never repeats, so every block the
pipeline receives can be traced to the moment its oldest sample was due to be played. The
pipeline runs as built: both sources, the recorder, the event log and the lining up.

Usage: python capture_latency.py   (faint hiss, about 90 s: three starts of 20 s)
"""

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
from soundbearing.recording import Recorder

HERE = Path(__file__).parent
RATE, BLOCK = 48_000, 480
STARTS, SECONDS = 3, 20
CHECK = 4_800  # each 100 ms is placed against the original, to be sure that nothing was lost


def place(piece: np.ndarray, played: np.ndarray) -> int:
    """Which played sample is the first of `piece`?"""
    size = 1 << (len(played) + len(piece)).bit_length()
    products = np.fft.irfft(np.fft.rfft(played, size) * np.conj(np.fft.rfft(piece, size)), size)
    return int(products[: len(played) - len(piece) + 1].argmax())


def one_start(number: int, folder: Path) -> list[str]:
    seed = 70 + number
    hiss = [sys.executable, str(HERE / "02_capture.py"), "play", str(seed), str(SECONDS + 6)]
    playing = subprocess.Popen([*hiss, str(folder / "played.npy")])  # the "game"
    time.sleep(3)
    heard: tuple[list, list] = ([], [])

    with EventLog(folder / "live.jsonl") as log, Recorder(folder / "a.sbrec") as recorder:
        pipeline = Pipeline(log.emit, recorder)

        def timed(stream: int, on_block):
            def taken(data: bytes, arrived: float) -> None:
                on_block(data, arrived)
                heard[stream].append((arrived, time.perf_counter(), data))

            return taken

        busy, began = time.process_time(), time.perf_counter()
        with WholePcSource(timed(0, pipeline.on_pc_block)):
            with GameSource(playing.pid, timed(1, pipeline.on_game_block)):
                time.sleep(SECONDS)
        busy = (time.process_time() - busy) / (time.perf_counter() - began)
    playing.wait()
    handed_over = np.load(folder / "played.npy")  # when the helper gave Windows each block
    # The same noise as 02_capture.noise. Only the left ear is used.
    played = np.random.default_rng(seed).standard_normal(((SECONDS + 6) * RATE, 2))[:, 0]
    events = [(e.kind, e.data) for e in read_events(folder / "live.jsonl")[1:]]
    matches = [data["offset"] for kind, data in events if kind == "lined_up"]
    gaps = [data for kind, data in events if kind == "gap"]

    rows = []
    for stream, name in enumerate(STREAMS):
        blocks = heard[stream]
        left = np.frombuffer(b"".join(data for _, _, data in blocks), np.float32)[::2]
        pieces = range(0, len(left) - CHECK, CHECK)
        firsts = [place(left[i : i + CHECK], played) - i for i in pieces]
        jumps = int(np.count_nonzero(np.diff(firsts)))
        # The oldest sample in each block is the one that has waited longest. The helper hands
        # over 10 ms at a time, and a sample part of the way into that is not due to be played
        # until its turn comes: counting from the hand-over would charge it up to 10 ms that
        # it never waited, and a different amount for each stream.
        oldest = firsts[0] + BLOCK * np.arange(len(blocks))
        due = handed_over[oldest // BLOCK] + (oldest % BLOCK) / RATE
        arrived, handled = (np.array([block[i] for block in blocks]) for i in (0, 1))
        cells = []
        for took in (arrived - due, handled - due, handled - arrived):
            shares = np.percentile(took * 1e3, [50, 95, 99, 100])
            cells.append(", ".join(f"{share:.1f}" for share in shares))
        into = firsts[0] % BLOCK / 48
        rows.append(f"| {number} | {name} | {len(blocks)} | {jumps} | {' | '.join(cells)} "
                    f"| {into:.1f} |")  # fmt: skip
    lost = gaps or "none"
    rows.append(f"Start {number}: lined up {len(matches)} times, offsets {sorted(set(matches))}; "
                f"lost sound {lost}; this program used {busy:.1%} of one core")  # fmt: skip
    return rows


def main() -> None:
    folder = Path(os.environ["LOCALAPPDATA"]) / "soundbearing-spikes" / "capture_latency"
    folder.mkdir(parents=True, exist_ok=True)
    notes = []
    try:
        print("| Start | Stream | Blocks | Places where sound was lost or repeated "
              "| From due to be played to arriving, ms: median, p95, p99, worst "
              "| To handled by the pipeline | The pipeline's own part "
              "| How far into the helper's blocks this stream's blocks begin, ms |")
        print("|---|---|---|---|---|---|---|---|")
        for number in range(1, STARTS + 1):
            *rows, note = one_start(number, folder)
            print("\n".join(rows), flush=True)
            notes.append(note)
        print("\n" + "\n".join(notes))
    finally:
        for file in folder.iterdir():
            file.unlink()  # the recording holds whatever the PC was playing
        folder.rmdir()


if __name__ == "__main__":
    main()
