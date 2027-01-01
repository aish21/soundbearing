import time
from typing import NamedTuple

import numpy as np
import pytest

from soundbearing.capture import Capture, WholePcSource
from soundbearing.events import EventLog, read_events
from soundbearing.ring_buffer import RingBuffer

RATE, BLOCK = 48_000, 480
SOUND = np.ones((BLOCK, 2), np.float32).tobytes()


class Gap(NamedTuple):
    start: int
    frames: int
    found: float


def captured(arrivals) -> tuple[list[Gap], RingBuffer]:
    """Feed one block for each arrival time, in seconds, and collect the gaps reported."""
    ring, gaps = RingBuffer(), []

    def emit(kind: str, frame: int, clock: float, **data) -> None:
        assert kind == "gap"
        gaps.append(Gap(frame, data["frames"], clock))

    capture = Capture(ring, emit)
    for arrived in arrivals:
        capture.on_block(SOUND, arrived)
    return gaps, ring


def every_10_ms(start_s: float, end_s: float) -> list[float]:
    return [n / 100 for n in range(round(start_s * 100), round(end_s * 100))]


def test_blocks_on_time_are_counted_and_nothing_is_reported():
    gaps, ring = captured(every_10_ms(0, 3))
    assert gaps == []
    assert ring.written == 300 * BLOCK


def test_ordinary_unevenness_is_not_loss():
    rng = np.random.default_rng(0)
    gaps, _ = captured(t + rng.uniform(0, 0.003) for t in every_10_ms(0, 10))
    assert gaps == []


def test_sound_that_arrives_late_in_a_burst_is_not_loss():
    held_back = [1.06] * 7  # the blocks due from 1.00 to 1.06 all arrive together
    gaps, ring = captured(every_10_ms(0, 1) + held_back + every_10_ms(1.07, 3))
    assert gaps == []
    assert ring.written == 300 * BLOCK


def test_a_busy_spell_where_only_some_blocks_are_prompt_is_not_loss():
    # Four blocks at a time, every 40 ms: the first of each four is 30 ms late, the last is not.
    in_fours = [(n - n % 4 + 3) / 100 for n in range(100, 200)]
    gaps, _ = captured(every_10_ms(0, 1) + in_fours + every_10_ms(2, 3))
    assert gaps == []


@pytest.mark.parametrize("missing", [1, 3])
def test_lost_blocks_are_found_within_a_second_and_replaced_by_silence(missing):
    rng = np.random.default_rng(1)
    resumes = 1 + missing / 100
    arrivals = every_10_ms(0, 1) + every_10_ms(resumes, 2.5)
    gaps, ring = captured(t + rng.uniform(0, 0.003) for t in arrivals)
    assert len(gaps) == 1
    gap = gaps[0]
    assert gap.frames == missing * BLOCK
    assert RATE <= gap.start <= 2 * RATE  # lost after 1 s of sound, found within a second
    assert ring.written == 250 * BLOCK  # frame numbers match the clock again
    assert not ring.read(gap.start, gap.frames).samples.any()
    assert ring.read(gap.start - 1, 1).samples.all()


def test_loss_is_measured_only_after_the_blocks_that_were_held_back_have_arrived():
    held_back = [1.10] * 5  # the blocks due from 0.51 to 0.55. The 55 due after them were lost
    gaps, ring = captured(every_10_ms(0, 0.51) + held_back + every_10_ms(1.11, 3))
    assert [gap.frames for gap in gaps] == [55 * BLOCK]
    assert ring.written == 300 * BLOCK


@pytest.mark.parametrize("clock_error", [1.001, 0.999])
def test_two_clocks_drifting_apart_is_not_loss(clock_error):
    # Over a minute the clocks part by 60 ms, which is six blocks.
    gaps, _ = captured(t * clock_error for t in every_10_ms(0, 60))
    assert gaps == []


def test_a_late_first_block_is_not_loss():
    gaps, _ = captured([0.008] + every_10_ms(0.01, 3))
    assert gaps == []


def test_a_long_silence_becomes_one_gap_even_if_longer_than_the_ring():
    gaps, ring = captured(every_10_ms(0, 1) + every_10_ms(11, 13))
    assert [gap.frames for gap in gaps] == [10 * RATE]
    assert ring.written == 13 * RATE


def test_a_gap_event_says_where_the_silence_was_put_and_when_it_was_found():
    gaps, ring = captured(every_10_ms(0, 1) + every_10_ms(1.05, 1.8))
    assert gaps == [Gap(start=gaps[0].start, frames=5 * BLOCK, found=gaps[0].found)]
    blocks_before = gaps[0].start // BLOCK  # 100 arrived before the loss, the rest after
    assert gaps[0].found == pytest.approx(1.05 + (blocks_before - 101) / 100)
    assert not ring.read(gaps[0].start, 5 * BLOCK).samples.any()


@pytest.mark.local
def test_hears_what_the_pc_plays():
    import pyaudiowpatch as pa

    ring, gaps = RingBuffer(), []
    capture = Capture(ring, lambda *event, **data: gaps.append(event))
    rng = np.random.default_rng(0)
    hiss = (rng.standard_normal((2 * RATE, 2)) * 0.003).astype(np.float32).tobytes()
    audio = pa.PyAudio()
    device = audio.get_host_api_info_by_type(pa.paWASAPI)["defaultOutputDevice"]
    out = audio.open(RATE, 2, pa.paFloat32, output=True, output_device_index=device)
    try:
        started = time.perf_counter()
        with WholePcSource(capture.on_block):
            time.sleep(1)  # silence, unless something else is playing
            out.write(hiss)  # returns when the two seconds have been handed to Windows
            time.sleep(0.5)
            elapsed = time.perf_counter() - started
    finally:
        out.close()
        audio.terminate()
    assert abs(ring.written / RATE - elapsed) < 0.15  # opening the streams takes a moment
    assert ring.read(ring.written - RATE, RATE).samples.any()
    assert gaps == []


@pytest.mark.local
def test_keeps_counting_when_nothing_is_playing():
    ring, gaps = RingBuffer(), []
    capture = Capture(ring, lambda *event, **data: gaps.append(event))
    started = time.perf_counter()
    with WholePcSource(capture.on_block):
        time.sleep(2)
        elapsed = time.perf_counter() - started
    assert abs(ring.written / RATE - elapsed) < 0.15
    assert gaps == []


@pytest.mark.local
def test_a_hold_up_of_capture_ends_up_in_the_log(tmp_path):
    ring, blocks = RingBuffer(), [0]
    with EventLog(tmp_path / "log.jsonl") as log:
        capture = Capture(ring, log.emit)

        def on_block(data: bytes, arrived: float) -> None:
            capture.on_block(data, arrived)
            blocks[0] += 1
            if blocks[0] == 100:
                time.sleep(0.3)  # holds up the thread that the sound arrives on

        with WholePcSource(on_block):
            time.sleep(3)
    found = [event for event in read_events(tmp_path / "log.jsonl") if event.kind == "gap"]
    assert len(found) == 1
    assert 0.2 * RATE < found[0].data["frames"] <= 0.3 * RATE
    assert 1.0 * RATE <= found[0].frame < 2.1 * RATE
