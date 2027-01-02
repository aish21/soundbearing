"""Phase 1: what is the cheapest way to keep Windows sending sound when nothing is playing?

Throwaway. Nothing else may be playing, or the stream never stops and the test proves nothing.

Usage: python silent_stream.py           (no sound, about 40 s)
       python silent_stream.py package   (no sound, about 20 s: the finished capture)
"""

import sys
import time

import numpy as np
import pyaudiowpatch as pa
from pycaw.pycaw import AudioUtilities

from soundbearing.capture import Capture, WholePcSource
from soundbearing.ring_buffer import RingBuffer

RATE, BLOCK = 48_000, 480
SECONDS = 8


def silent_output(audio: pa.PyAudio, way: str):
    device = audio.get_host_api_info_by_type(pa.paWASAPI)["defaultOutputDevice"]
    common = dict(output=True, output_device_index=device)
    if way == "opened, never written to":
        return audio.open(RATE, 2, pa.paFloat32, **common)
    frames = BLOCK if way == "zeros every 10 ms" else 10 * BLOCK
    zeros = bytes(frames * 8)
    return audio.open(RATE, 2, pa.paFloat32, **common, frames_per_buffer=frames,
                      stream_callback=lambda *_: (zeros, pa.paContinue))  # fmt: skip


def measure(way: str) -> str:
    arrivals: list[float] = []
    loud = [0.0]

    def callback(data, _frames, _time, _status):
        arrivals.append(time.perf_counter())
        loud[0] = max(loud[0], float(np.abs(np.frombuffer(data, np.float32)).max()))
        return None, pa.paContinue

    audio = pa.PyAudio()
    output = silent_output(audio, way) if way != "none" else None
    loopback = audio.get_default_wasapi_loopback()["index"]
    stream = audio.open(RATE, 2, pa.paFloat32, input=True, input_device_index=loopback,
                        frames_per_buffer=BLOCK, stream_callback=callback)  # fmt: skip
    started, cpu = time.perf_counter(), time.process_time()
    time.sleep(SECONDS)
    elapsed, cpu = time.perf_counter() - started, time.process_time() - cpu
    stream.close()
    if output:
        output.close()
    audio.terminate()
    gap = np.diff(arrivals).max() * 1000 if len(arrivals) > 1 else float("nan")
    return (f"| {way} | {elapsed:.2f} | {len(arrivals) * BLOCK / RATE:.2f} | {gap:.1f} "
            f"| {cpu / elapsed * 1000:.1f} | {loud[0]:.4f} |")  # fmt: skip


def package() -> None:
    ring, first, gaps = RingBuffer(), [], []
    capture = Capture(
        ring, lambda *event, **details: event[0] == "gap" and gaps.append((event, details))
    )

    def on_block(data: bytes, arrived: float) -> None:
        if not first:
            first.append(arrived - BLOCK / RATE)  # when the first block began
        capture.on_block(data, arrived)

    with WholePcSource(on_block):
        time.sleep(20)
        elapsed, written = time.perf_counter() - first[0], ring.written
    print(f"{elapsed:.2f} s by the clock, {written / RATE:.2f} s of frames, gaps: {gaps}")


if __name__ == "__main__":
    playing = [s.Process.name() for s in AudioUtilities.GetAllSessions() if s.Process and s.State]
    print("Other programs playing:", playing or "none")
    if sys.argv[1:] == ["package"]:
        sys.exit(package())
    print("| Silent stream | Seconds by the clock | Seconds of frames | Longest gap ms "
          "| CPU ms per second | Loudest sample |\n|" + "---|" * 6)  # fmt: skip
    for way in ("none", "zeros every 10 ms", "zeros every 100 ms", "opened, never written to"):
        print(measure(way), flush=True)
