"""Phase 1: does the pipeline line the two streams up on live sound, to the frame?

A throwaway measurement of src/soundbearing/line_up.py. A helper program plays faint noise as
"the game". Noise never repeats, so matching each stream against the original shows exactly
where each stream is, and so how far apart they truly are. The pipeline has to find the same
number from the two streams alone.

Usage: python line_up_check.py   (faint hiss, about 80 s: eight starts; in every second one
                                  a thread is held up once, which loses sound: the game's
                                  and the whole PC's by turns)
"""

import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from game_stream import AudioUtilities, spatial_sound  # it also sets how Windows is called

from soundbearing.capture import WholePcSource
from soundbearing.game_source import GameSource
from soundbearing.line_up import BEHIND, PIECE
from soundbearing.pipeline import Pipeline

HERE = Path(__file__).parent
RATE = 48_000
STARTS, SECONDS = 8, 6
HOLD_AFTER = 150  # blocks of a stream's sound, then its thread is held up for 300 ms
TRUTH = RATE // 2  # how much of each stream is matched against the original


def where(piece: np.ndarray, played: np.ndarray) -> int | None:
    """Which played sample is the first of `piece`? None if no one place stands out."""
    size = 1 << (len(played) + len(piece)).bit_length()
    products = np.fft.irfft(np.fft.rfft(played, size) * np.conj(np.fft.rfft(piece, size)), size)
    products = products[: len(played) - len(piece) + 1]
    best = int(products.argmax())
    score = products[best]
    products[max(0, best - 48) : best + 49] = 0
    return best if score > 4 * products.max() else None


def one_start(number: int, folder: Path) -> str:
    hold = (None, 1, None, 0)[(number - 1) % 4]  # which stream's thread, if any
    seed = 50 + number
    hiss = [sys.executable, str(HERE / "02_capture.py"), "play", str(seed), str(SECONDS + 6)]
    playing = subprocess.Popen([*hiss, str(folder / "played.npy")])  # the "game"
    time.sleep(3)
    # The same noise as 02_capture.noise. Only the left ear is used for the truth.
    played = np.random.default_rng(seed).standard_normal(((SECONDS + 6) * RATE, 2))[:, 0]

    matches, costs, took = [], [], ([], [])
    rough = [None]

    def emit(kind: str, frame: int, clock: float, **data) -> None:
        if kind == "lined_up":
            # Half a second of each stream, to be placed against the original afterwards.
            in_game = pipeline.game.read(frame - TRUTH, TRUTH)
            in_pc = pipeline.pc.read(pipeline.pc.written - TRUTH, TRUTH)
            matches.append((frame, data, in_game, in_pc, rough[0]))
        else:
            matches.append((frame, data | {"kind": kind}, None, None, None))

    pipeline = Pipeline(emit)
    step = pipeline.line_up.step

    def timed_step(arrived: float, apart: float) -> None:
        if not pipeline.line_up.lined_up:
            rough[0] = round(apart * RATE) - BEHIND
        started = time.perf_counter()
        step(arrived, apart)
        costs.append(time.perf_counter() - started)

    pipeline.line_up.step = timed_step

    def timed(stream: int, on_block):
        blocks = [0]

        def taken(data: bytes, arrived: float) -> None:
            on_block(data, arrived)
            took[stream].append(time.perf_counter() - arrived)
            blocks[0] += 1
            if stream == hold and blocks[0] == HOLD_AFTER:
                time.sleep(0.3)

        return taken

    with WholePcSource(timed(0, pipeline.on_pc_block)):
        with GameSource(playing.pid, timed(1, pipeline.on_game_block)):
            time.sleep(SECONDS)
    playing.wait()

    cells = []
    for frame, data, in_game, in_pc, rough_answer in matches:
        if in_game is None:
            cells.append(f"{data['stream']} lost {data['frames'] / 48:.0f} ms")
            continue
        at_game, at_pc = where(in_game.samples[:, 0], played), where(in_pc.samples[:, 0], played)
        if at_game is None or at_pc is None:
            error = "truth not found"
        else:
            true = (in_pc.start - at_pc) - (in_game.start - at_game)
            error = f"{data['offset'] - true:+d}"
        behind = (rough_answer + BEHIND - data["offset"]) / 48
        rough_out = rough_answer - data["offset"]
        cells.append(f"at {frame / RATE:.2f} s: offset {data['offset']}, {error} frames out, "
                     f"score {data['score']:.2f}, next {data['next_best']:.2f}, rough answer "
                     f"{rough_out:+d} frames out, game {behind:.1f} ms behind")  # fmt: skip
    matching = np.array([cost for cost in costs if cost > 0.0005]) * 1e3
    worst = [f"{max(stream) * 1e6:.0f}" for stream in took]
    held = {None: "neither", 0: "whole PC", 1: "game"}[hold]
    return (f"| {number} | {held} | {'<br>'.join(cells) or 'never lined up'} "
            f"| {len(matching)} | {np.median(matching):.1f}, {matching.max():.1f} "
            f"| {worst[0]}, {worst[1]} |")  # fmt: skip


def main() -> None:
    import os

    print("Virtual surround:", spatial_sound())
    others = [s.Process.name() for s in AudioUtilities.GetAllSessions() if s.Process and s.State]
    print("Other programs playing:", others or "none")
    print(f"Each piece matched is {PIECE / RATE:.0f} s of the game's sound.")
    folder = Path(os.environ["LOCALAPPDATA"]) / "soundbearing-spikes" / "line_up"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        print("| Start | Thread held up | What the pipeline found | Matches "
              "| Cost of a match, ms: median, worst "
              "| Worst time from a block arriving to its being handled, us: PC, game |")
        print("|---|---|---|---|---|---|")
        for number in range(1, STARTS + 1):
            print(one_start(number, folder), flush=True)
    finally:
        for file in folder.iterdir():
            file.unlink()
        folder.rmdir()


if __name__ == "__main__":
    main()
