"""Phase 0 items 1, 3 and 6: everything that needs Skyrim, with nobody at the keyboard.

Throwaway. Start the game with game.py and stop at the main menu. This script then makes a
temporary character in the game's own test room, so it never loads or writes a save.

Usage: python session.py MODELS_DIR OUT_DIR [PART ...]     (see README.md here)
       python session.py check            (desktop rehearsal of the delay test; no game)

OUT_DIR receives recordings of the game, so it must be outside the repository and OneDrive.
"""

import importlib
import os
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "06_baseline_classifier")]
import game  # noqa: E402
import surround  # noqa: E402
from overlay import Overlay, probe  # noqa: E402

capture = importlib.import_module("02_capture")

TOOLS = Path(os.environ["LOCALAPPDATA"]) / "soundbearing-spikes"
PRESENTMON = TOOLS / "presentmon" / "PresentMon-2.6.1-x64.exe"
CONDITIONS = ("nothing", "overlay", "overlay + model")
ROUNDS, FRAME_SECONDS = 3, 10
MODEL = "EfficientAT mn10, repeated to 10 s"  # the slowest candidate, so the worst case
STEAM = "3103f"  # FXSteamJet: a steady hiss, so every frequency is present at once
BANG = "f1189"  # wispDeathExplosion: one short dry sound, no damage
DISTANCE = 350


def set_up() -> None:
    """Put one sound at a known spot in an empty room, then stand west of it."""
    game.bring_forward()
    game.travel("riverwood")  # straight to the test room, the game stays silent
    game.travel("qasmoke")
    for _ in range(40):
        if game.question():
            game.answer_no()
            break
        time.sleep(1)
    stand = f"player.setpos x {-443 - DISTANCE}"
    game.console(stand, "player.setpos y 2007", "player.setangle x 0", "player.setangle z 90")
    print(f"\n{surround.HEADER}")
    print(surround.report("not there yet", surround.analyse(game.undisturbed(listen))))
    game.console("player.setpos x -443", f"player.placeatme {STEAM}", stand)
    time.sleep(2)
    print(surround.report("ahead", surround.analyse(game.undisturbed(listen))))


def frames(pid: int, seconds: float) -> dict:
    """Frame times from PresentMon, which watches Windows' own events and never the game."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "frames.csv"
        options = f"--process_id {pid} --timed {seconds} --terminate_after_timed --v1_metrics"
        options += " --no_console_stats --stop_existing_session --session_name soundbearing"
        query = ["nvidia-smi", "--query-gpu=utilization.gpu,clocks.gr", "-lms", "500"]
        query += ["--format=csv,noheader,nounits"]
        gpu = subprocess.Popen(query, stdout=subprocess.PIPE, text=True)
        subprocess.run([PRESENTMON, *options.split(), "--output_file", path], capture_output=True)
        gpu.terminate()
        readings = [line.split(",") for line in gpu.communicate()[0].splitlines()]
        lines = path.read_text().splitlines() if path.exists() else []
    if len(lines) < 10:
        raise SystemExit("PresentMon saw no frames")
    columns = {name.lower(): i for i, name in enumerate(lines[0].split(","))}
    rows = [line.split(",") for line in lines[1:]]
    modes = [row[columns["presentmode"]] for row in rows]
    return {
        "mode": max(set(modes), key=modes.count),
        "frame": np.array([float(row[columns["msbetweenpresents"]]) for row in rows]),
        # Vertical sync caps the frame rate, so a cost may show only as extra graphics card load.
        "gpu": np.array([[float(x) for x in reading] for reading in readings if len(reading) == 2]),
    }


def run_model(models: Path) -> None:
    """Classify ten windows a second, as the finished tool would."""
    import benchmark

    _, size, classify = benchmark.load(models, 1)[MODEL]
    window = np.random.default_rng(0).standard_normal(size).astype(np.float32) * 0.05
    while True:
        begin = time.perf_counter()
        classify(window)
        time.sleep(max(0, 0.1 - (time.perf_counter() - begin)))


def keep_busy(overlay: Overlay, done: threading.Event) -> None:
    """Change the text four times a second, as a still picture would cost almost nothing."""
    while not done.wait(0.25):
        overlay.say(f"Steam, right. {time.perf_counter() % 100:.1f}")


def test_frames(pid: int, models: Path) -> None:
    def measure() -> dict:
        return game.undisturbed(lambda: frames(pid, FRAME_SECONDS))

    seen: dict[str, list[dict]] = {name: [] for name in CONDITIONS}
    for turn in range(ROUNDS):
        order = CONDITIONS[turn:] + CONDITIONS[:turn]  # so slow drift does not favour one
        for name in order:
            model = None
            if "model" in name:
                model = subprocess.Popen([sys.executable, __file__, "model", str(models)])
                time.sleep(5)  # loading it must not count
            if "overlay" in name:
                with Overlay() as overlay, ThreadPoolExecutor() as pool:
                    done = threading.Event()
                    pool.submit(keep_busy, overlay, done)
                    try:
                        seen[name].append(measure())
                    finally:
                        done.set()
            else:
                time.sleep(1)
                seen[name].append(measure())
            if model:
                if model.poll() is not None:
                    raise SystemExit("The model stopped early, so this condition is not valid")
                model.terminate()
    print("\n| Condition | Frames a second, each round | Frame ms p50 | p95 | p99 | GPU % "
          "| GPU MHz | Shown as |\n|---|---|---|---|---|---|---|---|")  # fmt: skip
    for name, rounds in seen.items():
        each = ", ".join(f"{1000 / r['frame'].mean():.1f}" for r in rounds)
        p50, p95, p99 = np.percentile(np.concatenate([r["frame"] for r in rounds]), [50, 95, 99])
        load, clock = np.concatenate([r["gpu"] for r in rounds]).mean(axis=0)
        modes = ", ".join(sorted({r["mode"] for r in rounds}))
        times = f"{p50:.1f} | {p95:.1f} | {p99:.1f}"
        print(f"| {name} | {each} | {times} | {load:.0f} | {clock:.0f} | {modes} |")


def test_delay(pid: int, seconds: float = 10) -> None:
    """Record the PC and the program together. How much later is the same sound in the second?"""

    def record() -> tuple[list, list]:
        until = time.perf_counter() + seconds
        with ThreadPoolExecutor() as pool:
            whole_job = pool.submit(capture.with_pyaudiowpatch, until, pid)
            alone_job = pool.submit(capture.with_proctap, until, pid)
            return whole_job.result(), alone_job.result()

    streams = game.undisturbed(record) if pid == game.process_id() else record()
    if not all(streams):
        raise SystemExit("One of the streams was empty. Was the program making any sound?")
    whole, alone = (np.concatenate([s for _, s in blocks])[:, 0] for blocks in streams)
    starts = [np.cumsum([0] + [len(s) for _, s in blocks[:-1]]) for blocks in streams]
    arrivals = [np.array([t for t, _ in blocks]) for blocks in streams]
    middle, size = len(alone) // 2, capture.RATE
    at, match = capture.find(alone[middle : middle + size], whole)
    points = np.arange(middle - 2 * size, middle + 2 * size, 97)  # one moment alone is jittery
    later = np.interp(points, starts[1], arrivals[1]) - np.interp(
        points + at - middle, starts[0], arrivals[0]
    )
    low, mid, high = np.percentile(later * 1000, [5, 50, 95])
    print(f"\nSame sound, program only against whole PC: {mid:.0f} ms later (5th to 95th "
          f"percentile {low:.0f} to {high:.0f}). Match {match:.2f}, must exceed 0.5")  # fmt: skip


def listen(seconds: float = 3) -> np.ndarray:
    time.sleep(0.5)  # let the turn and the console finish
    blocks = capture.with_pyaudiowpatch(time.perf_counter() + seconds, 0)
    if not blocks:
        raise SystemExit("No sound was captured. Is the game using the default output?")
    return np.concatenate([samples for _, samples in blocks])


def test_directions(out: Path, step: int, rounds: int) -> None:
    """Angles say where the sound is: 0 is ahead, 90 is right, -90 is left."""
    circle = list(range(-180, 180, step))
    print(f"\n{surround.HEADER}")
    for turn in range(1, rounds + 1):
        for angle in circle if turn % 2 else circle[::-1]:  # drift would split the rounds

            def turn_and_listen(angle: int = angle) -> np.ndarray:
                # The sound is due east, which is heading 90.
                game.console(f"player.setangle z {(90 - angle) % 360}")
                return listen()

            sound = game.undisturbed(turn_and_listen)
            np.save(out / f"direction {angle} round {turn}.npy", sound)
            name = f"{angle:+d}°, round {turn}"
            print(surround.report(name, surround.analyse(sound)), flush=True)


def test_event(repeats: int = 10) -> None:
    """Trigger one sound at a known place. How exactly is its moment known?"""
    game.bring_forward()
    game.console("player.setangle z 135")  # steam 45 degrees left, so the right channel is silent

    def once(command: str | None) -> float | None:
        game.set_console(True)  # this pauses the game, so the sound waits for the console to close
        for char in command or "":
            game.press(char)
        game.press("enter")
        time.sleep(0.5)
        with ThreadPoolExecutor() as pool:
            job = pool.submit(capture.with_pyaudiowpatch, time.perf_counter() + 2.5, 0)
            time.sleep(0.7)
            pressed = time.perf_counter()
            game.press("console")
            blocks = job.result()
        for arrived, samples in blocks:
            loud = np.flatnonzero(np.abs(samples[:, 1]) > 1e-3)
            if arrived > pressed and len(loud):
                heard = arrived - (len(samples) - loud[0]) / capture.RATE
                return (heard - pressed) * 1000
        return None

    print("\nControl, no sound triggered:", game.undisturbed(lambda: once(None)))
    delays = []
    for _ in range(repeats):
        delays.append(game.undisturbed(lambda: once(f"player.placeatme {BANG}")))
        time.sleep(1.5)  # let it fade
    print("Key press to sound, ms:", ", ".join("none" if d is None else f"{d:.0f}" for d in delays))


def test_channels(pid: int) -> None:
    """Ask for the game's own mix in eight channels. Which of them carry the sound?"""
    import process_loopback

    print(f"\n| Sound is | {' | '.join(process_loopback.NAMES)} |\n|{'---|' * 9}")
    for angle in range(-180, 180, 45):

        def turn_and_listen(angle: int = angle) -> list:
            game.console(f"player.setangle z {(90 - angle) % 360}")
            time.sleep(0.5)
            return process_loopback.record(pid, time.perf_counter() + 1.5, 8)

        sound = np.concatenate([samples for _, samples in game.undisturbed(turn_and_listen)])
        levels = surround.decibels(np.mean(sound**2, axis=0))
        print(f"| {angle:+d}° | {' | '.join(f'{level:.0f}' for level in levels)} |", flush=True)


def test_overlay() -> None:
    def ask() -> dict[str, bool]:
        with Overlay() as overlay:
            overlay.say("Steam, right")
            answers = probe(overlay, game.window())
            game.screenshot().save(str(Path(tempfile.gettempdir()) / "soundbearing-overlay.png"))
            return answers

    for question, answer in game.undisturbed(ask).items():
        print(f"Overlay, {question}: {'yes' if answer else 'NO'}")


def test_model(models: Path) -> None:
    script = HERE.parent / "06_baseline_classifier" / "benchmark.py"
    command = [sys.executable, script, models]
    done = game.undisturbed(lambda: subprocess.run(command, capture_output=True, text=True))
    print(f"\nModel speed with the game running:\n{done.stdout}{done.stderr[-500:]}")


def main(models: Path, out: Path, parts: list[str]) -> None:
    repository = HERE.parent.parent
    if out.is_relative_to(repository) or "onedrive" in str(out).lower():
        raise SystemExit("OUT_DIR must be outside the repository and OneDrive")
    out.mkdir(parents=True, exist_ok=True)
    pid = game.process_id()
    tests = {
        "setup": set_up,
        "overlay": test_overlay,
        "directions": lambda: test_directions(out, 45, 2),
        "curve": lambda: test_directions(out, 15, 1),
        "event": test_event,
        "channels": lambda: test_channels(pid),
        "delay": lambda: test_delay(pid),
        "frames": lambda: test_frames(pid, models),
        "model": lambda: test_model(models),
    }
    for part in parts or [name for name in tests if name != "channels"]:
        tests[part]()


def rehearse() -> None:
    """The delay test with a small player in place of the game. Expected: 40 to 50 ms."""
    with tempfile.TemporaryDirectory() as folder:
        log = str(Path(folder) / "log.npy")
        player = subprocess.Popen([sys.executable, capture.__file__, "play", "1", "9", log])
        time.sleep(2)
        test_delay(player.pid, 5)
        player.wait()


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        rehearse()
    elif sys.argv[1:2] == ["model"]:
        run_model(Path(sys.argv[2]))
    else:
        main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3:])
