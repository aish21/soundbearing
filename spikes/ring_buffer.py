"""Phase 1 design question: how should capture share sound with slower readers?

Throwaway. Compares ways of sharing a ring buffer between threads, with real capture running.

Usage: python ring_buffer.py tear              (no sound, about 15 s)
       python ring_buffer.py load MODELS_DIR   (faint hiss, about 1 min; after prepare.py)
       python ring_buffer.py load MODELS_DIR greedy   (one load, three rounds in rotated order)
       python ring_buffer.py silence           (faint hiss, about 30 s; nothing else may play)

"load" works whatever else is playing: a second recorder, in its own idle process, captures the
same sound, and the two recordings must match sample for sample.
"""

import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"  # read once, when NumPy is first imported

import importlib.util
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
import pyaudiowpatch as pa

HERE = Path(__file__).parent
RATE, BLOCK = 48_000, 480
SECONDS = 5  # per combination of design and load


def script(path: str):
    spec = importlib.util.spec_from_file_location(Path(path).stem, HERE / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Samples:
    """One array of samples, overwritten in place. Each subclass protects it differently."""

    def __init__(self, blocks: int, dtype=np.float32):
        self.size = blocks * BLOCK
        self.data = np.zeros((self.size, 2), dtype)
        self.reserved = self.written = 0  # frames about to be written, and finished
        self.lock = threading.Lock()

    def put(self, block: np.ndarray) -> None:
        at = self.written % self.size  # a block never wraps: size is a whole number of blocks
        self.reserved = self.written + BLOCK
        self.data[at : at + BLOCK] = block
        self.written += BLOCK

    def copy(self, start: int, count: int) -> np.ndarray:
        at = start % self.size
        return np.concatenate(
            [self.data[at : at + count], self.data[: max(0, at + count - self.size)]]
        )


class NoProtection(Samples):
    write = Samples.put

    def read(self, start: int, count: int) -> np.ndarray | None:
        return self.copy(start, count) if start >= self.written - self.size else None


class CheckTotal(Samples):
    """Looks at the finished total again after copying. Misses a block that is half written."""

    write = Samples.put

    def read(self, start: int, count: int) -> np.ndarray | None:
        result = self.copy(start, count)
        return result if start >= self.written - self.size else None


class CheckReserved(Samples):
    """As above, but the writer announces each block before touching the array."""

    write = Samples.put

    def read(self, start: int, count: int) -> np.ndarray | None:
        result = self.copy(start, count)
        return result if start >= self.reserved - self.size else None


class LockedSamples(Samples):
    """The lock is held while samples are copied."""

    def write(self, block: np.ndarray) -> None:
        with self.lock:
            self.put(block)

    def read(self, start: int, count: int) -> np.ndarray | None:
        with self.lock:
            return self.copy(start, count) if start >= self.written - self.size else None


class LockedBlocks:
    """A ring of whole blocks that are never altered. The lock covers only picking them up."""

    def __init__(self, blocks: int, dtype=np.float32):
        self.size = blocks * BLOCK
        self.slots: list[np.ndarray | None] = [None] * blocks
        self.written = 0
        self.lock = threading.Lock()

    def write(self, block: np.ndarray) -> None:
        with self.lock:
            self.slots[self.written // BLOCK % len(self.slots)] = block
            self.written += BLOCK

    def read(self, start: int, count: int) -> np.ndarray | None:
        first, last = start // BLOCK, (start + count - 1) // BLOCK
        with self.lock:
            if start < self.written - self.size:
                return None
            picked = [self.slots[i % len(self.slots)] for i in range(first, last + 1)]
        skip = start - first * BLOCK
        return np.concatenate(picked)[skip : skip + count]


def tear() -> None:
    """Write flat out while a reader takes the oldest sound. Every sample is its frame number."""
    print("| Design | Reads | Refused as too late | Wrong sound returned |\n|---|---|---|---|")
    for design in (NoProtection, CheckTotal, CheckReserved, LockedSamples, LockedBlocks):
        ring, stop = design(10, np.float64), threading.Event()

        def writer(ring=ring, stop=stop) -> None:
            while not stop.is_set():
                numbers = np.arange(ring.written, ring.written + BLOCK, dtype=np.float64)
                ring.write(np.column_stack([numbers, numbers]))

        thread = threading.Thread(target=writer)
        thread.start()
        while ring.written < ring.size:
            time.sleep(0.001)
        reads = refused = wrong = 0
        until = time.perf_counter() + 2.5
        while time.perf_counter() < until:
            start, count = ring.written - ring.size, ring.size - BLOCK
            result = ring.read(start, count)
            reads += 1
            if result is None:
                refused += 1
            elif not np.array_equal(result[:, 0], np.arange(start, start + count)):
                wrong += 1
        stop.set()
        thread.join()
        print(f"| {design.__name__} | {reads} | {refused} | {wrong} |", flush=True)


def open_loopback(audio: pa.PyAudio, callback):
    device = audio.get_default_wasapi_loopback()["index"]
    return audio.open(RATE, 2, pa.paFloat32, input=True, input_device_index=device,
                      frames_per_buffer=BLOCK, stream_callback=callback)  # fmt: skip


def record(stop_file: Path) -> None:
    """Runs in its own process, with nothing else to do: the recording to compare against."""
    blocks: list[tuple[float, bytes]] = []

    def callback(data, _frames, _time, _status):
        blocks.append((time.perf_counter(), data))  # the same clock in every process on Windows
        return None, pa.paContinue

    audio = pa.PyAudio()
    stream = open_loopback(audio, callback)
    while not stop_file.exists():
        time.sleep(0.05)
    stream.close()
    audio.terminate()
    sound = np.frombuffer(b"".join(data for _, data in blocks), np.float32).reshape(-1, 2)
    np.savez(stop_file.with_suffix(".npz"), times=[t for t, _ in blocks], sound=sound)


def compare(sound: np.ndarray, times: np.ndarray, reference) -> dict:
    """Frames lost, and how much later each block arrived than in the idle recorder."""
    near = int(np.searchsorted(reference["times"], times[0])) * BLOCK
    low = max(0, near - RATE // 2)
    piece = reference["sound"][low : near + RATE // 2]
    rows = np.flatnonzero((piece == sound[0]).all(axis=1))
    starts = [low + r for r in rows if np.array_equal(piece[r : r + BLOCK], sound[:BLOCK])]
    if len(starts) != 1:
        raise ValueError(f"the recordings match in {len(starts)} places, not 1")
    same = (reference["sound"][starts[0] : starts[0] + len(sound)] == sound).all(axis=1)
    ends = starts[0] + np.arange(1, len(times) + 1) * BLOCK - 1
    late = (times - reference["times"][ends // BLOCK]) * 1000
    return {"different": int((~same).sum()), "late": np.percentile(late, [50, 99, 100])}


def one_run(design: type, work) -> dict:
    """Real capture into a ring, an onset-like reader, and a classifier-like reader."""
    ring, stop, blocks, writes, flags = design(200), threading.Event(), [], [], []
    runs = [0]

    def callback(data, _frames, _time, status):
        arrived = time.perf_counter()
        block = np.frombuffer(data, np.float32).reshape(-1, 2)
        ring.write(block)
        writes.append(time.perf_counter() - arrived)
        blocks.append((arrived, block))
        if status:
            flags.append(status)
        return None, pa.paContinue

    def onset_reader() -> None:
        while not stop.is_set():
            if ring.written >= 5 * BLOCK:
                ring.read(ring.written - 5 * BLOCK, 5 * BLOCK)
            time.sleep(0.005)

    def heavy_reader() -> None:
        while not stop.is_set():
            if ring.written >= RATE:
                work(ring.read(ring.written - RATE, RATE))
                runs[0] += 1
            else:
                time.sleep(0.01)

    audio = pa.PyAudio()
    threads = [threading.Thread(target=t) for t in (onset_reader, heavy_reader)]
    stream = open_loopback(audio, callback)
    for thread in threads:
        thread.start()
    time.sleep(SECONDS)
    stream.close()
    stop.set()
    for thread in threads:
        thread.join()
    audio.terminate()
    times = np.array([t for t, _ in blocks])
    return {
        "times": times,
        "sound": np.concatenate([block for _, block in blocks]),
        "gap": np.diff(times).max() * 1000,
        "write": np.percentile(np.array(writes) * 1e6, [50, 99, 100]),
        "flags": len(flags),
        "runs": runs[0],
    }


def silence() -> None:
    """Hiss, a pause, hiss again. Does the number of frames still match the clock?"""
    print("| Our own silent stream | Seconds by the clock | Seconds of frames | Longest gap s "
          "| Blocks that are all zeros | Overflow flags |\n|" + "---|" * 6)  # fmt: skip
    for keep_alive in (False, True):
        blocks: list[tuple[float, bool]] = []
        flags: list[int] = []

        def callback(data, _frames, _time, status, blocks=blocks, flags=flags):
            blocks.append((time.perf_counter(), not any(data)))
            if status:
                flags.append(status)
            return None, pa.paContinue

        def zeros(_data, frames, _time, _status):
            return bytes(frames * 8), pa.paContinue

        audio = pa.PyAudio()
        if keep_alive:
            output = audio.get_host_api_info_by_type(pa.paWASAPI)["defaultOutputDevice"]
            silent = audio.open(RATE, 2, pa.paFloat32, output=True, output_device_index=output,
                                frames_per_buffer=BLOCK, stream_callback=zeros)  # fmt: skip
        stream = open_loopback(audio, callback)
        with tempfile.TemporaryDirectory() as folder:
            for pause in (6, 0):
                hiss = [sys.executable, str(HERE / "02_capture.py"), "play", "1", "2"]
                subprocess.run([*hiss, str(Path(folder) / "played.npy")], check=True)
                time.sleep(pause)
        stream.close()
        if keep_alive:
            silent.close()
        audio.terminate()
        times = np.array([t for t, _ in blocks])
        frames = (len(times) - 1) * BLOCK / RATE
        quiet = sum(empty for _, empty in blocks)
        state = "on" if keep_alive else "off"
        print(f"| {state} | {times[-1] - times[0]:.2f} | {frames:.2f} "
              f"| {np.diff(times).max():.3f} | {quiet} of {len(blocks)} "
              f"| {len(flags)} |")  # fmt: skip


def load(models: Path, only: str = "") -> None:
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
    with tempfile.TemporaryDirectory() as folder:
        stop_file = Path(folder) / "stop"
        hiss = [sys.executable, str(HERE / "02_capture.py"), "play", "1", "600"]
        playing = subprocess.Popen([*hiss, str(Path(folder) / "played.npy")])
        recording = subprocess.Popen([sys.executable, __file__, "record", str(stop_file)])
        try:
            time.sleep(3)
            designs = (CheckReserved, LockedSamples, LockedBlocks)
            runs = []
            for turn in range(3 if only else 1):
                for name, work in loads.items():
                    if only in name:
                        for design in designs[turn:] + designs[:turn]:
                            runs.append((name, design.__name__, one_run(design, work)))
            time.sleep(0.5)
        finally:
            stop_file.touch()
            recording.wait(30)
            playing.terminate()
            playing.wait()
        with np.load(stop_file.with_suffix(".npz")) as saved:
            reference = dict(saved)

    columns = (
        "Load|Design|Loads run|Seconds captured|Frames different|Overflow flags|Longest gap ms"
    )
    columns += "|Late ms, median|Late p99|Late max|Write us, median|Write p99|Write max"
    print(f"|{columns}|\n|" + "---|" * 13)
    for name, design, r in runs:
        r |= compare(r["sound"], r["times"], reference)
        late = " | ".join(f"{value:.1f}" for value in r["late"])
        write = " | ".join(f"{value:.0f}" for value in r["write"])
        captured = f"{len(r['sound']) / RATE:.2f} | {r['different']} | {r['flags']}"
        print(
            f"| {name} | {design} | {r['runs']} | {captured} | {r['gap']:.1f} | {late} | {write} |"
        )

    r = runs[0][2]  # a comparison that cannot fail would prove nothing
    damaged = np.delete(r["sound"], len(r["sound"]) // 2, axis=0)
    changed = compare(damaged, r["times"][:-1], reference)["different"]
    print(f"Control, one frame removed halfway: {changed} frames different")


if __name__ == "__main__":
    if sys.argv[1:] == ["tear"]:
        tear()
    elif sys.argv[1:] == ["silence"]:
        silence()
    elif sys.argv[1:2] == ["record"] and len(sys.argv) == 3:
        record(Path(sys.argv[2]))
    elif sys.argv[1:2] == ["load"] and len(sys.argv) in (3, 4):
        load(Path(sys.argv[2]).resolve(), *sys.argv[3:])
    else:
        sys.exit(__doc__)
