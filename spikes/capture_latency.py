"""Phase 1: how long after a sound is played does the finished pipeline have it?

A throwaway measurement of src/soundbearing. A helper program plays faint noise as "the game",
and notes when it handed each block to Windows. Noise never repeats, so every block the
pipeline receives can be traced to the moment its oldest sample was due to be played. The
pipeline runs as built: both sources, the recorder, the event log and the lining up.

The log says when each stream's frame 0 arrived ("timed" events), and a delay worked out from
the log alone rests on that. So it is checked here against the known noise as well.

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
from soundbearing.latency import delays, table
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


def spread(seconds: np.ndarray, unit: float = 1e3, digits: int = 1) -> str:
    shares = np.percentile(seconds * unit, [50, 95, 99, 100])
    return ", ".join(f"{share:.{digits}f}" for share in shares)


def steadied(handed_over: np.ndarray, every: int = 50) -> np.ndarray:
    """The hand-over times with the helper's own unevenness taken out.

    The helper is asked for each block a little late, by a different amount each time, but
    the sound is played on the sound hardware's even clock. The least late of each half
    second is nearly on that clock, which is how Capture reads arrivals too.
    """
    even = np.arange(len(handed_over)) * BLOCK / RATE
    least = np.minimum.reduceat(handed_over - even, np.arange(0, len(even), every))
    return np.repeat(least, every)[: len(even)] + even


def one_start(number: int, folder: Path) -> tuple[list[str], list[str], str]:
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
    log = read_events(folder / "live.jsonl")
    events = [(e.kind, e.data) for e in log[1:]]
    matches = [data["offset"] for kind, data in events if kind == "lined_up"]
    gaps = [data for kind, data in events if kind == "gap"]

    rows, checks = [], []
    for stream, name in enumerate(STREAMS):
        blocks = heard[stream]
        left = np.frombuffer(b"".join(data for _, _, data in blocks), np.float32)[::2]
        pieces = range(0, len(left) - CHECK, CHECK)
        firsts = [place(left[i : i + CHECK], played) - i for i in pieces]
        jumps = int(np.count_nonzero(np.diff(firsts)))
        first = max(set(firsts), key=firsts.count)  # right even if another program hid a piece
        # The oldest sample in each block is the one that has waited longest. The helper hands
        # over 10 ms at a time, and a sample part of the way into that is not due to be played
        # until its turn comes: counting from the hand-over would charge it up to 10 ms that
        # it never waited, and a different amount for each stream.
        oldest = first + BLOCK * np.arange(len(blocks))
        due = handed_over[oldest // BLOCK] + (oldest % BLOCK) / RATE
        arrived, handled = (np.array([block[i] for block in blocks]) for i in (0, 1))
        cells = [spread(took) for took in (arrived - due, handled - due, handled - arrived)]
        into = first % BLOCK / 48
        rows.append(f"| {number} | {name} | {len(blocks)} | {jumps} | {' | '.join(cells)} "
                    f"| {into:.1f} |")  # fmt: skip
        # What the log says. Each block uses the latest time its stream had given by then, as
        # soundbearing.latency does. Right only if nothing was lost: block n ends at frame
        # (n + 1) * BLOCK.
        timed = [(e.frame, e.data["frame_zero"]) for e in log
                 if e.kind == "timed" and e.data["stream"] == name]  # fmt: skip
        said_at, zeros = (np.array(column) for column in zip(*timed, strict=True))
        ends = BLOCK * (np.arange(len(blocks)) + 1)
        zero = zeros[np.clip(np.searchsorted(said_at, ends, side="right") - 1, 0, None)]
        reached = zero + (ends - BLOCK) / RATE  # when the block's oldest frame reached the clock
        outside = reached - due
        evenly = reached - steadied(handed_over)[oldest // BLOCK] - (oldest % BLOCK) / RATE
        ranges = " | ".join(f"{(took.max() - took.min()) * 1e3:.2f}" for took in (outside, evenly))
        moved = np.abs(np.diff(zeros))
        checks.append(
            f"| {number} | {name} | {len(timed)} | {spread(moved, 1e6, 0)} "
            f"| {(zeros[-1] - zeros[0]) * 1e6:+.0f} | {spread(outside)} | {ranges} "
            f"| {spread(arrived - zero - ends / RATE)} | {spread(handled - reached)} |"
        )
    lost = gaps or "none"
    size = (folder / "live.jsonl").stat().st_size
    note = (f"Start {number}: lined up {len(matches)} times, offsets {sorted(set(matches))}; "
            f"lost sound {lost}; this program used {busy:.1%} of one core; "
            f"the log grew by {size / SECONDS:.0f} bytes a second\n"
            f"Delays worked out from the log alone:\n{table(delays(log))}")  # fmt: skip
    return rows, checks, note


def main() -> None:
    folder = Path(os.environ["LOCALAPPDATA"]) / "soundbearing-spikes" / "capture_latency"
    folder.mkdir(parents=True, exist_ok=True)
    notes, checks = [], []
    try:
        print("| Start | Stream | Blocks | Places where sound was lost or repeated "
              "| From due to be played to arriving, ms: median, p95, p99, worst "
              "| To handled by the pipeline | The pipeline's own part "
              "| How far into the helper's blocks this stream's blocks begin, ms |")
        print("|---|---|---|---|---|---|---|---|")
        for number in range(1, STARTS + 1):
            rows, more, note = one_start(number, folder)
            print("\n".join(rows), flush=True)
            checks += more
            notes.append(note)
        print("\n| Start | Stream | Times given | Frame 0 moved between them, microseconds: "
              "median, p95, p99, worst | From first to last, microseconds "
              "| From due to be played to reaching the clock the log gives, ms "
              "| Highest less lowest, ms | The same, with the helper's unevenness taken out "
              "| How long blocks were held up, ms "
              "| From reaching that clock to handled, ms |")
        print("|---|---|---|---|---|---|---|---|---|---|")
        print("\n".join(checks))
        print("\n" + "\n\n".join(notes))
    finally:
        for file in folder.iterdir():
            file.unlink()  # the recording holds whatever the PC was playing
        folder.rmdir()


if __name__ == "__main__":
    main()
