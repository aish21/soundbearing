"""Phase 0 item 2: can Python capture the PC's audio quickly, without gaps, one program at a time?

Throwaway. Two helper processes play different faint noise on the default output. Noise never
repeats, so matching a recording against the original shows exactly which sample was heard: that
gives the latency of every block, any lost samples, and whether another program leaked in.

Usage: python 02_capture.py [SECONDS] [METHOD]   (default: 10 s for each method, about 2 min)
       python 02_capture.py check               (no sound: proves that faults are noticed)
"""

import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

import capture_system_or_process_audio as cspa
import numpy as np
import proctap
import pyaudiowpatch as pa
import soundcard
from scipy.signal import correlate

RATE = 48_000
BLOCK = 480  # 10 ms, the interval at which Windows' mixer runs
VOLUME = 0.003  # about -50 dB: audible as a faint hiss
CHECK = 4_800  # look for lost samples every 100 ms
Blocks = list[tuple[float, np.ndarray]]  # (arrival time, samples shaped (time, 2))


def noise(seed: int, seconds: float) -> np.ndarray:
    """Different noise in each ear, so swapped or mixed channels would show."""
    shape = (int(seconds * RATE), 2)
    return (np.random.default_rng(seed).standard_normal(shape) * VOLUME).astype(np.float32)


def play(seed: int, seconds: float, log: Path) -> None:
    """Runs in its own process. Logs when each block was handed to Windows."""
    sound, times = noise(seed, seconds), []

    def callback(_in, frames, _time, _status):
        start = len(times) * BLOCK
        times.append(time.perf_counter())  # the same clock in every process on Windows
        block = sound[start : start + frames]
        return block.tobytes(), pa.paContinue if len(block) == frames else pa.paComplete

    audio = pa.PyAudio()
    device = audio.get_host_api_info_by_type(pa.paWASAPI)["defaultOutputDevice"]
    stream = audio.open(RATE, 2, pa.paFloat32, output=True, output_device_index=device,
                        frames_per_buffer=BLOCK, stream_callback=callback)  # fmt: skip
    while stream.is_active():
        time.sleep(0.05)
    np.save(log, times)


def with_pyaudiowpatch(until: float, _pid: int) -> Blocks:
    blocks: Blocks = []

    def callback(data, _frames, _time, _status):
        blocks.append((time.perf_counter(), np.frombuffer(data, np.float32).reshape(-1, 2)))
        return None, pa.paContinue

    audio = pa.PyAudio()
    device = audio.get_default_wasapi_loopback()["index"]
    stream = audio.open(RATE, 2, pa.paFloat32, input=True, input_device_index=device,
                        frames_per_buffer=BLOCK, stream_callback=callback)  # fmt: skip
    time.sleep(max(0, until - time.perf_counter()))
    stream.close()
    audio.terminate()
    return blocks


def with_soundcard(until: float, _pid: int) -> Blocks:
    speaker = soundcard.default_speaker()
    loopback = soundcard.get_microphone(speaker.id, include_loopback=True)
    blocks: Blocks = []
    with loopback.recorder(RATE, channels=2, blocksize=BLOCK) as recorder:
        while time.perf_counter() < until:
            data = recorder.record(numframes=BLOCK)
            blocks.append((time.perf_counter(), data.astype(np.float32)))
    return blocks


def with_cspa(target: Callable) -> Callable[[float, int], Blocks]:
    def capture(until: float, pid: int) -> Blocks:
        blocks: Blocks = []
        with cspa.capture(target(pid)) as stream:
            while time.perf_counter() < until:
                outcome = stream.read(frames=BLOCK, timeout_ms=100)
                now = time.perf_counter()
                blocks += [(now, block.to_numpy().copy()) for block in outcome.blocks]
        return blocks

    return capture


def with_proctap(until: float, pid: int) -> Blocks:
    blocks: Blocks = []

    def callback(data: bytes, _frames: int) -> None:
        blocks.append((time.perf_counter(), np.frombuffer(data, np.float32).reshape(-1, 2)))

    with proctap.ProcessAudioCapture(pid, on_data=callback):
        time.sleep(max(0, until - time.perf_counter()))
    return blocks


METHODS = {
    "PyAudioWPatch, whole PC": with_pyaudiowpatch,
    "soundcard, whole PC": with_soundcard,
    "cspa, whole PC": with_cspa(lambda _pid: cspa.default_output()),
    "cspa, one program": with_cspa(lambda pid: cspa.process(pid, scope="tree")),
    "proc-tap, one program": with_proctap,
}


def similarity(a: np.ndarray, b: np.ndarray) -> float:
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))


def find(recording: np.ndarray, original: np.ndarray) -> tuple[int, float]:
    """Where in the original does this recording start, and how alike are they (0 to 1)?"""
    at = int(np.argmax(correlate(original, recording, mode="valid", method="fft")))
    return at, similarity(recording, original[at : at + len(recording)])


def analyse(blocks: Blocks, played: np.ndarray, times: np.ndarray, other: np.ndarray) -> dict:
    recording = np.concatenate([samples for _, samples in blocks])
    middle = len(recording) // 2
    start, match = find(recording[middle : middle + CHECK, 0], played[:, 0])
    if match < 0.3:
        raise ValueError("the left channel does not contain the sound played on the left")
    start -= middle
    offsets = []
    for i in range(0, len(recording) - CHECK, CHECK):
        low = max(0, start + i - CHECK)  # allow for up to 100 ms of lost or repeated sound
        piece = played[low : start + i + 2 * CHECK, 0]
        offsets.append(low + find(recording[i : i + CHECK, 0], piece)[0] - i)
    # Latency of the first sample in each block: the one that waited longest.
    # Wrong if any sound was lost, because it counts samples from a single matching point.
    # A sample part of the way into a block the helper handed over is not due to be played
    # until its turn comes. Counting from the hand-over alone charged it up to 10 ms too much.
    position, latency = 0, []
    for arrival, samples in blocks:
        oldest = start + position
        due = times[oldest // BLOCK] + (oldest % BLOCK) / RATE
        latency.append((arrival - due) * 1000)
        position += len(samples)
    piece = recording[middle : middle + RATE]
    left, right = (played[start + middle : start + middle + RATE, c] for c in (0, 1))
    return {
        "latency": np.percentile(latency, [50, 95, 99, 100]),
        "gap": np.diff([t for t, _ in blocks]).max() * 1000,
        "jumps": int(np.count_nonzero(np.diff(offsets))),
        "seconds": len(recording) / RATE,
        "left": similarity(piece[:, 0], left),
        "crossed": abs(similarity(piece[:, 0], right)),
        "other": find(piece[:, 0], other[:, 0])[1],
    }


def measure(capture: Callable[[float, int], Blocks], seconds: float) -> dict:
    with tempfile.TemporaryDirectory() as folder:
        logs = [Path(folder) / "wanted.npy", Path(folder) / "other.npy"]
        length = seconds + 4  # the noise starts before the recording and ends after it
        players = [
            subprocess.Popen([sys.executable, __file__, "play", str(seed), str(length), str(log)])
            for seed, log in enumerate(logs, 1)
        ]
        time.sleep(2)
        blocks = capture(time.perf_counter() + seconds, players[0].pid)
        for player in players:
            player.wait()
        return analyse(blocks, noise(1, length), np.load(logs[0]), noise(2, length))


def silence(capture: Callable[[float, int], Blocks]) -> str:
    """With no sound being played, does a method deliver zeros, nothing at all, or hang?"""
    result: list[Blocks] = []
    own_pid = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(4)"]).pid
    until = time.perf_counter() + 2
    worker = threading.Thread(target=lambda: result.append(capture(until, own_pid)), daemon=True)
    worker.start()
    worker.join(4)
    if worker.is_alive():
        return "hangs"
    frames = sum(len(samples) for _, samples in result[0]) if result else 0
    peak = max((np.abs(samples).max() for _, samples in result[0]), default=0) if result else 0
    return f"{frames / RATE:.2f} s delivered in 2 s, peak {peak:.4f}"


def check() -> None:
    """Feed in recordings with known faults. A test that cannot fail would prove nothing."""
    wanted, other = noise(1, 8), noise(2, 8)
    times = np.arange(len(wanted) // BLOCK + 1) * 0.01
    at = 100_000
    faults: dict[str, Callable[[np.ndarray], np.ndarray]] = {
        "intact": lambda x: x,
        "1 sample lost": lambda x: np.delete(x, at, axis=0),
        "10 ms lost": lambda x: np.delete(x, slice(at, at + BLOCK), axis=0),
        "10 ms repeated": lambda x: np.insert(x, at, x[at - BLOCK : at], axis=0),
        "channels swapped": lambda x: x[:, ::-1],
    }
    for name, damage in faults.items():
        recording = damage((wanted + other)[50 * BLOCK : 550 * BLOCK])
        pieces = [recording[i : i + BLOCK] for i in range(0, len(recording) - BLOCK + 1, BLOCK)]
        blocks = [(times[50 + i] + 0.018, piece) for i, piece in enumerate(pieces)]
        try:
            r = analyse(blocks, wanted, times, other)
            print(f"{name}: {r['jumps']} jumps, median latency {r['latency'][0]:.1f} ms (true: 18)")
        except ValueError as error:
            print(f"{name}: rejected, {error}")


def main() -> None:
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 10
    wanted = sys.argv[2] if len(sys.argv) > 2 else ""
    methods = {name: capture for name, capture in METHODS.items() if wanted in name}
    print("Output:", soundcard.default_speaker().name)
    print("\n| Method | Median ms | p95 | p99 | Max | Longest gap ms | Seconds | Jumps "
          "| Left = left | Left = right | Other program |")  # fmt: skip
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for name, capture in methods.items():
        r = measure(capture, seconds)
        latency = " | ".join(f"{value:.1f}" for value in r["latency"])
        matches = f"{r['left']:.2f} | {r['crossed']:.2f} | {r['other']:.2f}"
        counts = f"{r['gap']:.1f} | {r['seconds']:.1f} | {r['jumps']}"
        print(f"| {name} | {latency} | {counts} | {matches} |", flush=True)
    print("\nWith nothing played by this script:")
    for name, capture in methods.items():
        print(f"  {name}: {silence(capture)}", flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["play"]:
        play(int(sys.argv[2]), float(sys.argv[3]), Path(sys.argv[4]))
    elif sys.argv[1:2] == ["check"]:
        check()
    else:
        main()
