import contextlib
import ctypes
import os
import subprocess
import sys
import time

import numpy as np
import pytest

from soundbearing import game_source
from soundbearing.capture import Capture
from soundbearing.game_source import GameSource
from soundbearing.ring_buffer import RingBuffer

RATE, BLOCK = 48_000, 480


def sound(frames: int, seed: int = 0) -> bytes:
    return np.random.default_rng(seed).standard_normal((frames, 2)).astype(np.float32).tobytes()


def test_packets_of_any_size_are_passed_on_as_whole_blocks():
    blocks = []
    source = GameSource(0, lambda data, arrived: blocks.append((data, arrived)))
    whole = sound(3 * BLOCK)
    cuts = [0, 300 * 8, 1_000 * 8, 1_000 * 8, 3 * BLOCK * 8]  # 300 frames, 700, none, 440
    for n, (start, end) in enumerate(zip(cuts, cuts[1:], strict=False)):
        source._deliver(whole[start:end], float(n))
    assert b"".join(data for data, _ in blocks) == whole
    assert [len(data) for data, _ in blocks] == [BLOCK * 8] * 3
    # Each block carries the arrival time of the packet that completed it.
    assert [arrived for _, arrived in blocks] == [1.0, 1.0, 3.0]


def test_a_program_that_is_not_running_is_refused():
    with pytest.raises(ProcessLookupError, match="999999"):
        with GameSource(999_999, lambda data, arrived: None):
            pass


@contextlib.contextmanager
def playing(seconds: float):
    """Play a faint hiss from this process, and give back the left channel of what is played."""
    import pyaudiowpatch as pa

    hiss = (np.frombuffer(sound(int(seconds * RATE)), np.float32) * 0.003).reshape(-1, 2)
    sent = [0]

    def callback(_in, frames, _time, _status):
        block = hiss[sent[0] : sent[0] + frames]
        sent[0] += frames
        return block.tobytes(), pa.paContinue if len(block) == frames else pa.paComplete

    audio = pa.PyAudio()
    device = audio.get_host_api_info_by_type(pa.paWASAPI)["defaultOutputDevice"]
    out = audio.open(RATE, 2, pa.paFloat32, output=True, output_device_index=device,
                     stream_callback=callback)  # fmt: skip
    try:
        time.sleep(0.3)  # let it start, so that the whole of each recording holds the hiss
        yield hiss[:, 0]
    finally:
        out.close()
        audio.terminate()


def place(recording: np.ndarray, start: int, played: np.ndarray) -> int:
    """Which played sample lines up with frame 0 of the recording, judged from 100 ms of it."""
    piece = recording[start : start + RATE // 10]
    size = len(played) + len(piece)
    match = np.fft.irfft(np.fft.rfft(played, size) * np.conj(np.fft.rfft(piece, size)), size)
    return int(match[: len(played) - len(piece) + 1].argmax()) - start


def listened(pid: int, seconds: float, wrap=lambda on_block: on_block):
    """Capture a program for a while. Returns all of it as one channel, the gaps, the clock."""
    ring, gaps = RingBuffer(blocks=1_000), []  # ten seconds: room for the whole test

    def emit(kind: str, frame: int, _clock: float, **data) -> None:
        if kind == "gap":
            gaps.append((frame, data["frames"]))

    capture = Capture(ring, emit)
    started = time.perf_counter()
    with GameSource(pid, wrap(capture.on_block)) as source:
        time.sleep(seconds)
        elapsed = time.perf_counter() - started
    assert source.error is None
    return ring.read(0, ring.written).samples[:, 0], gaps, elapsed


@pytest.mark.local
def test_hears_the_program_it_is_given_with_nothing_lost():
    with playing(4) as played:
        heard, gaps, elapsed = listened(os.getpid(), 3)
    assert abs(len(heard) / RATE - elapsed) < 0.05
    assert gaps == []
    # The same sound sits at the same place from start to finish: not a frame went missing.
    assert place(heard, RATE // 2, played) == place(heard, len(heard) - RATE // 2, played)


@pytest.mark.local
def test_does_not_hear_another_program_and_keeps_counting_in_silence():
    quiet = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(4)"])
    try:
        with playing(3):
            heard, gaps, elapsed = listened(quiet.pid, 2)
    finally:
        quiet.kill()
    assert abs(len(heard) / RATE - elapsed) < 0.05
    assert gaps == []
    assert not heard.any()


@pytest.mark.local
def test_a_hold_up_between_packets_loses_sound_and_is_found_as_a_gap():
    def holding_up(on_block):
        blocks = [0]

        def held(data: bytes, arrived: float) -> None:
            on_block(data, arrived)
            blocks[0] += 1
            if blocks[0] == 100:
                time.sleep(0.3)  # holds up the thread that reads from Windows

        return held

    with playing(4) as played:
        heard, gaps, _ = listened(os.getpid(), 3, holding_up)
    assert len(gaps) == 1
    assert 0.2 * RATE < gaps[0][1] <= 0.3 * RATE
    # With silence where the sound was lost, what follows is where its frame number says.
    moved = place(heard, len(heard) - RATE // 2, played) - place(heard, RATE // 2, played)
    assert abs(moved) <= BLOCK


@pytest.mark.local
def test_a_stream_spoiled_by_a_packet_held_too_long_is_replaced(monkeypatch):
    copies = [0]

    def slow_copy(data: int, size: int) -> bytes:
        copies[0] += 1
        packet = ctypes.string_at(data, size)
        if copies[0] == 100:
            time.sleep(0.3)  # while the packet is still checked out from Windows
        return packet

    monkeypatch.setattr(game_source, "_copy", slow_copy)
    with playing(4) as played:
        heard, gaps, elapsed = listened(os.getpid(), 3)
    assert 0.2 * RATE < sum(frames for _, frames in gaps) < 0.5 * RATE
    assert abs(len(heard) / RATE - elapsed) < 0.05
    # The fresh stream has a start-up delay of its own, so allow 20 ms.
    moved = place(heard, len(heard) - RATE // 2, played) - place(heard, RATE // 2, played)
    assert abs(moved) <= 0.02 * RATE


@pytest.mark.local
def test_notices_when_the_program_exits():
    player = subprocess.Popen([sys.executable, "-c", (
        "import numpy as np, pyaudiowpatch as pa\n"
        "audio = pa.PyAudio()\n"
        "device = audio.get_host_api_info_by_type(pa.paWASAPI)['defaultOutputDevice']\n"
        "out = audio.open(48000, 2, pa.paFloat32, output=True, output_device_index=device)\n"
        "hiss = np.random.default_rng(0).standard_normal((48000, 2)) * 0.003\n"
        "out.write(hiss.astype(np.float32).tobytes())\n"
    )])  # fmt: skip
    blocks = []
    with GameSource(player.pid, lambda data, arrived: blocks.append(data)) as source:
        assert source.ended.wait(15)
        count = len(blocks)
        time.sleep(0.3)
    assert source.error is None
    assert len(blocks) == count  # nothing more comes once it has ended
    assert np.frombuffer(b"".join(blocks), np.float32).any()
