import threading

import numpy as np
import pytest

from soundbearing.ring_buffer import RingBuffer


def block(number: int, frames: int) -> bytes:
    """Sound whose samples are their own frame numbers: positive on the left, negative right."""
    numbers = np.arange(number * frames, (number + 1) * frames, dtype=np.float32)
    return np.column_stack([numbers, -numbers]).tobytes()


def filled(written: int, blocks: int = 4, frames: int = 2) -> RingBuffer:
    ring = RingBuffer(blocks, frames)
    for number in range(written):
        ring.write(block(number, frames))
    return ring


def test_returns_the_frames_asked_for_across_a_block_edge():
    chunk = filled(3).read(start=1, count=4)
    assert chunk.samples.tolist() == [[1, -1], [2, -2], [3, -3], [4, -4]]
    assert (chunk.start, chunk.end, chunk.lost) == (1, 5, 0)


def test_returns_nothing_until_every_frame_has_arrived():
    ring = filled(2)
    assert ring.read(start=3, count=2) is None
    ring.write(block(2, 2))
    assert ring.read(start=3, count=2).samples[:, 0].tolist() == [3, 4]


def test_a_reader_exactly_one_ring_behind_has_lost_nothing():
    chunk = filled(6).read(start=4, count=8)  # 12 frames written, and the ring holds 8
    assert chunk.lost == 0
    assert chunk.samples[:, 0].tolist() == [4, 5, 6, 7, 8, 9, 10, 11]


def test_a_slow_reader_is_told_how_much_it_lost_and_gets_the_oldest_sound_left():
    chunk = filled(6).read(start=1, count=2)
    assert chunk.lost == 3  # frames 1, 2 and 3
    assert chunk.start == 4
    assert chunk.samples[:, 0].tolist() == [4, 5]


def test_sound_already_picked_up_survives_capture_overtaking_the_reader(monkeypatch):
    ring = filled(4)
    newer = [block(number, 2) for number in range(4, 8)]
    join = np.concatenate

    def overtaken_then_join(picked):
        for data in newer:  # replaces every block; would hang if read() still held the lock
            ring.write(data)
        return join(picked)

    monkeypatch.setattr(np, "concatenate", overtaken_then_join)
    assert ring.read(start=0, count=4).samples[:, 0].tolist() == [0, 1, 2, 3]
    assert ring.written == 16


def test_rejects_a_block_of_the_wrong_length():
    with pytest.raises(ValueError, match="expected 2 frames"):
        filled(1).write(block(0, 3))


@pytest.mark.parametrize(("start", "count"), [(-1, 2), (0, 0), (0, 9)])
def test_rejects_a_request_that_can_never_be_met(start, count):
    with pytest.raises(ValueError):
        filled(4).read(start, count)


def test_no_frame_is_mixed_up_or_unaccounted_for_while_capture_is_writing():
    blocks, frames = 20_000, 16
    ring = RingBuffer(8, frames)
    writer = threading.Thread(target=lambda: [ring.write(block(n, frames)) for n in range(blocks)])
    position = received = lost = 0
    writer.start()
    while position < blocks * frames:
        chunk = ring.read(position, count=40)  # not a whole number of blocks
        if chunk is None:
            if not writer.is_alive() and position + 40 > ring.written:
                break  # fewer than 40 frames are left
            continue
        expected = np.arange(chunk.start, chunk.end)
        assert np.array_equal(chunk.samples, np.column_stack([expected, -expected]))
        received += len(chunk.samples)
        lost += chunk.lost
        position = chunk.end
    writer.join()
    assert ring.written == blocks * frames
    assert received + lost == position
    assert received > 0
    assert lost > 0  # otherwise the reader was never overtaken, and this proved little


def test_skipping_moves_the_count_on_and_leaves_silence():
    ring = filled(3)
    ring.skip(2)
    assert ring.written == 10
    chunk = ring.read(start=4, count=6)
    assert chunk.samples[:, 0].tolist() == [4, 5, 0, 0, 0, 0]


def test_skipping_more_than_the_ring_holds_leaves_only_silence():
    ring = filled(4)
    ring.skip(10)
    assert ring.written == 28
    chunk = ring.read(start=0, count=8)
    assert (chunk.start, chunk.lost) == (20, 20)
    assert not chunk.samples.any()
