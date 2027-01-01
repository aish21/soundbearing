"""Phase 0 item 6, step 2: time each model on the CPU, from audio samples to class scores.

Throwaway. Usage: python benchmark.py WORK_DIR   (after prepare.py; takes about a minute)
"""

import os

# NumPy's matrix library has its own thread pool, which the models' thread settings do not
# reach. It reads this once, when NumPy is first imported, so it must be set here.
os.environ["OPENBLAS_NUM_THREADS"] = "1"

import csv
import platform
import sys
import time
import zipfile
from collections.abc import Callable
from pathlib import Path

import numpy as np
import onnxruntime as ort
from ai_edge_litert.interpreter import Interpreter
from scipy.io import wavfile
from scipy.signal import resample_poly

Classifier = Callable[[np.ndarray], np.ndarray]
RUNS = 200  # enough for a 95th percentile: 10 runs lie above it
PACED_RUNS = 150
PACE_S = 0.03


def onnx_session(path: Path, threads: int) -> ort.InferenceSession:
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    # By default idle threads spin, which would take CPU time from the game.
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    return ort.InferenceSession(path, options, providers=["CPUExecutionProvider"])


def make_mel(bank: np.ndarray) -> Classifier:
    """EfficientAT's log-mel features in NumPy: the same steps as its AugmentMelSTFT."""
    window = np.zeros(1024, dtype=np.float32)
    window[112:912] = np.hanning(800)  # an 800-sample window centred in a 1024-point FFT

    def mel(audio: np.ndarray) -> np.ndarray:
        emphasised = audio[1:] - 0.97 * audio[:-1]  # boost high frequencies
        padded = np.pad(emphasised, 512, mode="reflect")
        frames = np.lib.stride_tricks.sliding_window_view(padded, 1024)[::320] * window
        power = np.abs(np.fft.rfft(frames, axis=1)) ** 2
        return ((np.log(bank @ power.T + 1e-5) + 4.5) / 5).astype(np.float32)

    return mel


def load(work: Path, threads: int) -> dict[str, tuple[int, int, Classifier]]:
    """Return name -> (sample rate, window length in samples, classifier)."""
    mel = make_mel(np.load(work / "mel.npz")["bank"])
    panns = onnx_session(work / "panns_mobilenetv2.onnx", threads)
    yamnet = Interpreter(model_path=str(work / "yamnet.tflite"), num_threads=threads)
    yamnet.allocate_tensors()
    yamnet_in = yamnet.get_input_details()[0]["index"]
    yamnet_out = yamnet.get_output_details()[0]["index"]

    def run_yamnet(audio: np.ndarray) -> np.ndarray:
        yamnet.set_tensor(yamnet_in, audio)
        yamnet.invoke()
        return yamnet.get_tensor(yamnet_out)[0]

    def efficientat(name: str, repeats: int) -> Classifier:
        session = onnx_session(work / f"{name}_{repeats}s.onnx", threads)

        def run(audio: np.ndarray) -> np.ndarray:
            features = mel(np.tile(audio, repeats))[None, None]
            logits = session.run(None, {"x": features})[0].ravel()
            return 1 / (1 + np.exp(-logits))  # the other two models already return 0 to 1

        return run

    return {
        "YAMNet": (16_000, 15_600, run_yamnet),
        "PANNs MobileNetV2": (32_000, 32_000, lambda a: panns.run(None, {"x": a[None]})[0][0]),
        "EfficientAT mn04, 1 s": (32_000, 32_000, efficientat("mn04", 1)),
        "EfficientAT mn10, 1 s": (32_000, 32_000, efficientat("mn10", 1)),
        "EfficientAT mn04, repeated to 10 s": (32_000, 32_000, efficientat("mn04", 10)),
        "EfficientAT mn10, repeated to 10 s": (32_000, 32_000, efficientat("mn10", 10)),
    }


def self_check(work: Path, models: dict, clips: dict[int, np.ndarray]) -> None:
    """Fast but wrong would be useless: check the features, then the labels on a real clip."""
    saved = np.load(work / "mel.npz")
    error = np.abs(make_mel(saved["bank"])(saved["audio"]) - saved["features"]).max()
    print(f"NumPy features against EfficientAT's own: largest difference {error:.1e}")
    print("Mean scores over the one-second windows of a metro station recording:")
    with (work / "EfficientAT/metadata/class_labels_indices.csv").open(encoding="utf-8") as f:
        audioset = [row["display_name"] for row in csv.DictReader(f)]
    with zipfile.ZipFile(work / "yamnet.tflite") as z:  # the labels are packed in the model file
        yamnet = z.read("yamnet_label_list.txt").decode().splitlines()
    for name, (rate, size, classify) in models.items():
        clip = clips[rate]
        starts = range(0, len(clip) - size + 1, rate)
        scores = np.mean([classify(clip[s : s + size]) for s in starts], axis=0)
        labels = yamnet if name == "YAMNet" else audioset
        top = ", ".join(f"{labels[i]} {scores[i]:.2f}" for i in np.argsort(scores)[::-1][:3])
        # A working model scores few classes highly. Nearly all of them means it is saturated.
        print(f"  {name}: {top} | classes above 0.5: {(scores > 0.5).sum()} of {len(scores)}")


def cores_used(classify: Classifier, window: np.ndarray) -> float:
    """CPU time over elapsed time. Above 1, something is using threads it was not given."""
    classify(window)
    wall, cpu = time.perf_counter(), time.process_time()
    while time.perf_counter() - wall < 1.0:  # long enough for Windows' 16 ms CPU clock
        classify(window)
    return (time.process_time() - cpu) / (time.perf_counter() - wall)


def measure(models: dict, clips: dict, runs: int, pace_s: float) -> dict[str, np.ndarray]:
    """Time every model in turn within each round, so background load affects them equally."""
    rng = np.random.default_rng(0)
    times: dict[str, list[float]] = {name: [] for name in models}
    for i in range(-10, runs):  # the ten negative rounds warm up and are not recorded
        for name, (rate, size, classify) in models.items():
            start = rng.integers(len(clips[rate]) - size)
            window = clips[rate][start : start + size].copy()
            if pace_s:
                time.sleep(pace_s)
            begin = time.perf_counter()
            classify(window)
            elapsed = time.perf_counter() - begin
            if i >= 0:
                times[name].append(elapsed * 1000)
    return {name: np.array(values) for name, values in times.items()}


def main() -> None:
    work = Path(sys.argv[1]).resolve()
    rate, wav = wavfile.read(work / "EfficientAT/resources/metro_station-paris.wav")
    mono = wav.reshape(len(wav), -1).mean(axis=1) / np.iinfo(wav.dtype).max
    clips = {
        target: resample_poly(mono, target, rate).astype(np.float32) for target in (16_000, 32_000)
    }
    print(f"{platform.processor()} | {platform.platform()} | ONNX Runtime {ort.__version__}")
    models = load(work, 1)
    self_check(work, models, clips)
    print("Cores used when given one thread:")
    for name, (rate, size, classify) in models.items():
        print(f"  {name}: {cores_used(classify, clips[rate][:size]):.2f}")

    print("\n| Mode | Threads | Model | Median ms | p95 ms | Max ms |")
    print("|---|---|---|---|---|---|")
    for mode, threads, runs, pace in (
        ("back to back", 1, RUNS, 0.0),
        ("back to back", 2, RUNS, 0.0),
        ("paced", 1, PACED_RUNS, PACE_S),
    ):
        for name, t in measure(load(work, threads), clips, runs, pace).items():
            p50, p95 = np.percentile(t, [50, 95])
            print(f"| {mode} | {threads} | {name} | {p50:.1f} | {p95:.1f} | {t.max():.1f} |")


if __name__ == "__main__":
    main()
