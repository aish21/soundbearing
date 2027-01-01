"""Phase 0 item 1: which direction cues does a recording contain?

Throwaway. Compares level, arrival time and tone between channels.

Usage: python surround.py            (lists output formats and tests the analysis; no game)
       python surround.py FOLDER     (compares the ears in recordings made by session.py)
"""

import sys
from pathlib import Path

import numpy as np
import pyaudiowpatch as pa

RATE = 48_000
MAX_LAG = 48  # 1 ms. Sound needs about 0.7 ms to cross a head, so real time cues are shorter
BANDS = (125, 250, 500, 1000, 2000, 4000, 8000)


def decibels(power: np.ndarray | float) -> np.ndarray | float:
    return 10 * np.log10(np.maximum(power, 1e-12))


def time_difference(left: np.ndarray, right: np.ndarray) -> tuple[float, float]:
    """How much later the right channel is, in ms, and how clear that answer is (0 to 1)."""
    size = 2 * len(left)
    cross = np.fft.rfft(right, size) * np.conj(np.fft.rfft(left, size))
    cross /= np.abs(cross) + 1e-12  # keep timing only, so loud frequencies do not dominate
    match = np.fft.irfft(cross, size)
    near = np.concatenate([match[-MAX_LAG:], match[: MAX_LAG + 1]])
    best = int(np.argmax(near))
    return (best - MAX_LAG) / RATE * 1000, float(near[best])


def analyse(sound: np.ndarray) -> dict:
    """sound is shaped (time, channels), with left first and right second."""
    levels = decibels(np.mean(sound**2, axis=0))
    lag, clarity = time_difference(sound[:, 0], sound[:, 1])
    spectrum = np.abs(np.fft.rfft(sound.mean(axis=1))) ** 2
    frequency = np.fft.rfftfreq(len(sound), 1 / RATE)
    total = spectrum.sum() + 1e-30  # silence must not divide by zero
    bands = [
        spectrum[(frequency > f / 2**0.5) & (frequency < f * 2**0.5)].sum() / total for f in BANDS
    ]
    return {
        "levels": levels,
        "right minus left dB": levels[1] - levels[0],
        "right later by ms": lag,
        "clarity": clarity,
        "tone": decibels(np.array(bands)),
    }


def report(name: str, result: dict) -> str:
    levels = " ".join(f"{level:.0f}" for level in result["levels"])
    tone = " ".join(f"{band:.0f}" for band in result["tone"])
    return (
        f"| {name} | {levels} | {result['right minus left dB']:+.1f} "
        f"| {result['right later by ms']:+.2f} | {result['clarity']:.2f} | {tone} |"
    )


HEADER = (
    "| Sound is | Level per channel dB | Right minus left dB | Right later by ms | Clarity "
    f"| Tone dB at {', '.join(map(str, BANDS))} Hz |\n|---|---|---|---|---|---|"
)


def formats() -> None:
    audio = pa.PyAudio()
    device = audio.get_device_info_by_index(
        audio.get_host_api_info_by_type(pa.paWASAPI)["defaultOutputDevice"]
    )
    print(f"{device['name']}: {device['maxOutputChannels']} channels")
    for channels in (2, 6, 8):
        try:
            audio.is_format_supported(
                RATE,
                output_device=device["index"],
                output_channels=channels,
                output_format=pa.paFloat32,
            )
            print(f"  {channels} channels: accepted")
        except ValueError as error:
            print(f"  {channels} channels: refused ({error.args[0]})")
    audio.terminate()


def check() -> None:
    """Made-up recordings with known answers."""
    noise = np.random.default_rng(0).standard_normal(5 * RATE + 24) * 0.05
    now, later = noise[24:], noise[:-24]  # 24 samples is 0.5 ms
    dull = np.convolve(now, np.ones(8) / 8, mode="same")
    print(HEADER)
    for name, left, right in (
        ("the same in both", now, now),
        ("6 dB louder on the right", now / 2, now),
        ("0.5 ms later on the right", now, later),
        ("the same, but muffled", dull, dull),
        ("unrelated in each ear", now, np.random.default_rng(1).standard_normal(len(now)) * 0.05),
    ):
        print(report(name, analyse(np.column_stack([left, right]))))


def compare_ears(folder: Path) -> None:
    """Right minus left in each band. The sound's own tone cancels out, leaving direction."""
    bands = (1000, 2000, 4000, 8000, 10_000, 12_000)
    print(f"| Sound is | {' | '.join(f'{band} Hz' for band in bands)} |\n|{'---|' * 7}")
    for angle in range(-180, 180, 45):
        sound = np.load(folder / f"direction {angle} round 1.npy")
        power = np.abs(np.fft.rfft(sound, axis=0)) ** 2
        frequency = np.fft.rfftfreq(len(sound), 1 / RATE)
        ears = [power[(frequency > f / 1.12) & (frequency < f * 1.12)].sum(axis=0) for f in bands]
        row = (f"{decibels(right) - decibels(left):+.1f}" for left, right in ears)
        print(f"| {angle:+d}° | {' | '.join(row)} |")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        compare_ears(Path(sys.argv[1]))
    else:
        formats()
        check()
