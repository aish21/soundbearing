"""Phase 0 items 1, 3 and 6: everything that needs Skyrim, in one sitting of about seven minutes.

Throwaway. Instructions appear on the overlay, so the player never leaves the game. Needs an
administrator terminal, because PresentMon reads frame times from Windows, not from the game.

Usage: python session.py MODELS_DIR OUT_DIR     (see README.md here)
       python session.py check                  (desktop rehearsal of the delay test; no game)

OUT_DIR receives recordings of the game, so it must be outside the repository and OneDrive.
"""

import ctypes
import importlib
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "06_baseline_classifier")]
import surround  # noqa: E402
from overlay import Overlay, probe, user32  # noqa: E402

capture = importlib.import_module("02_capture")

GAME = "SkyrimSE.exe"
PRESENTMON = Path(r"C:\Program Files\NVIDIA Corporation\FrameViewSDK\bin\PresentMon_x64.exe")
F10 = 0x79
CONDITIONS = ("nothing", "overlay", "overlay + model")
ROUNDS, FRAME_SECONDS = 3, 10
MODEL = "EfficientAT mn10, repeated to 10 s"  # the slowest candidate, so the worst case
POSITIONS = ("straight ahead", "to your left", "behind you", "to your right")


def process_id(name: str) -> int | None:
    command = ["tasklist", "/fi", f"imagename eq {name}", "/fo", "csv", "/nh"]
    row = subprocess.run(command, capture_output=True, text=True).stdout.strip().split('","')
    return int(row[1]) if len(row) > 1 else None


def wait_for_key(overlay: Overlay, text: str) -> None:
    overlay.say(f"{text}  Then press F10.")
    while user32.GetAsyncKeyState(F10) & 0x8000:
        time.sleep(0.02)  # wait for the last press to end
    while not user32.GetAsyncKeyState(F10) & 0x8000:
        time.sleep(0.02)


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
        raise SystemExit("PresentMon saw no frames. Is this an administrator terminal?")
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


def test_frames(pid: int, models: Path) -> None:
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
                    time.sleep(1)
                    job = pool.submit(frames, pid, FRAME_SECONDS)
                    while not job.done():  # a busy overlay, not a still picture
                        overlay.say(f"Stand still. {time.perf_counter() % 100:.1f}")
                        time.sleep(0.25)
                    seen[name].append(job.result())
            else:
                time.sleep(1)
                seen[name].append(frames(pid, FRAME_SECONDS))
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
    until = time.perf_counter() + seconds
    with ThreadPoolExecutor() as pool:
        whole_job = pool.submit(capture.with_pyaudiowpatch, until, pid)
        alone_job = pool.submit(capture.with_proctap, until, pid)
        streams = whole_job.result(), alone_job.result()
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


def test_directions(out: Path) -> None:
    print(f"\n{surround.HEADER}")
    with Overlay() as overlay:
        wait_for_key(overlay, "Stand near one steady sound, such as a fire or waterfall.")
        for name in POSITIONS:
            time.sleep(0.5)
            wait_for_key(overlay, f"Turn so that the sound is {name}.")
            overlay.say("Keep still. Listening.")
            time.sleep(0.7)
            blocks = capture.with_pyaudiowpatch(time.perf_counter() + 5, 0)
            if not blocks:
                raise SystemExit("No sound was captured. Is the game using the default output?")
            sound = np.concatenate([samples for _, samples in blocks])
            np.save(out / f"direction {name}.npy", sound)
            print(surround.report(name, surround.analyse(sound)), flush=True)


def main(models: Path, out: Path) -> None:
    repository = HERE.parent.parent
    if out.is_relative_to(repository) or "onedrive" in str(out).lower():
        raise SystemExit("OUT_DIR must be outside the repository and OneDrive")
    out.mkdir(parents=True, exist_ok=True)
    pid = process_id(GAME)
    if pid is None:
        raise SystemExit(f"{GAME} is not running")
    if not ctypes.windll.shell32.IsUserAnAdmin():
        raise SystemExit("Open PowerShell with 'Run as administrator' first")
    frames(pid, 2)  # fail now, not after the player has set everything up
    print("Ready. Go to the game and follow the overlay.", flush=True)
    with Overlay() as overlay:
        wait_for_key(overlay, "Load a save and stand still outdoors, near a steady sound.")
        game = user32.GetForegroundWindow()
    with Overlay() as overlay:
        overlay.say("Checking this window.")
        for question, answer in probe(overlay, game).items():
            print(f"Overlay, {question}: {'yes' if answer else 'NO'}")
    test_frames(pid, models)
    test_delay(pid)
    test_directions(out)
    with Overlay() as overlay:
        overlay.say("Last part. Play normally until this message goes.")
        script = HERE.parent / "06_baseline_classifier" / "benchmark.py"
        done = subprocess.run([sys.executable, script, models], capture_output=True, text=True)
    print(f"\nModel speed with the game running:\n{done.stdout}{done.stderr[-500:]}")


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
        main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
