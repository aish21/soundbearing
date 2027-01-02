import threading
import time

import numpy as np
import pytest

from soundbearing.capture import WholePcSource
from soundbearing.events import EventLog, read_events
from soundbearing.game_source import GameSource
from soundbearing.latency import delays
from soundbearing.pipeline import Pipeline
from soundbearing.recording import Recorder, Recording

RATE, BLOCK = 48_000, 480


def sound(number: int) -> bytes:
    """A block that differs from every other, so that a mix-up would show."""
    return np.random.default_rng(number).standard_normal((BLOCK, 2)).astype(np.float32).tobytes()


def state(pipeline: Pipeline, events: list) -> tuple:
    """Everything a later stage could see: the events, and all the sound in both rings."""
    rings = [ring.read(max(0, ring.written - ring.capacity), min(ring.written, ring.capacity))
             for ring in (pipeline.pc, pipeline.game)]  # fmt: skip
    return events, [(chunk.start, chunk.samples.tobytes()) for chunk in rings]


def collecting() -> tuple[list, object]:
    events = []
    return events, lambda kind, frame, _clock, **data: events.append((kind, frame, data))


def test_each_stream_has_a_ring_of_its_own():
    _, emit = collecting()
    pipeline = Pipeline(emit)
    pipeline.on_pc_block(sound(1), 0.00)
    pipeline.on_game_block(sound(2), 0.00)
    pipeline.on_game_block(sound(3), 0.01)
    assert pipeline.pc.read(0, BLOCK).samples.tobytes() == sound(1)
    assert pipeline.game.read(0, 2 * BLOCK).samples.tobytes() == sound(2) + sound(3)


def test_lost_sound_is_reported_with_the_stream_it_was_lost_from():
    events, emit = collecting()
    pipeline = Pipeline(emit)
    for n in range(300):
        pipeline.on_pc_block(sound(n), n / 100)
        # Three blocks of the game's sound never come, a second in.
        pipeline.on_game_block(sound(1_000 + n), n / 100 + (0.03 if n >= 100 else 0))
    assert [(kind, data) for kind, _, data in events if kind != "timed"] == [
        ("gap", {"stream": "game", "frames": 3 * BLOCK})
    ]


def test_each_stream_says_when_its_own_frame_zero_arrived():
    events, emit = collecting()
    pipeline = Pipeline(emit)
    for n in range(120):
        pipeline.on_pc_block(sound(n), n / 100)
        pipeline.on_game_block(sound(1_000 + n), n / 100 + 0.03)
    timed = {data["stream"]: data["frame_zero"] for kind, _, data in events if kind == "timed"}
    assert timed == {"pc": pytest.approx(-0.01), "game": pytest.approx(0.02)}


def test_blocks_are_handled_in_the_order_they_are_recorded_in(tmp_path, monkeypatch):
    handled = []

    class Slow(Recorder):
        def on_block(self, data: bytes, arrived: float, stream: int = 0) -> None:
            super().on_block(data, arrived, stream)
            time.sleep(0.0002)  # room for the other thread to slip in, if anything lets it

    with Slow(tmp_path / "a.sbrec") as recorder:
        pipeline = Pipeline(lambda *event, **data: None, recorder)
        for stream, capture in enumerate(pipeline._captures):
            store = capture.on_block
            monkeypatch.setattr(
                capture, "on_block",
                lambda data, arrived, stream=stream, store=store: (
                    handled.append((stream, arrived)), store(data, arrived)),
            )  # fmt: skip

        def feed(on_block, first: int) -> None:
            for n in range(first, first + 150):
                on_block(sound(n), float(n))

        threads = [threading.Thread(target=feed, args=(pipeline.on_pc_block, 0)),
                   threading.Thread(target=feed, args=(pipeline.on_game_block, 1_000))]  # fmt: skip
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    recorded = []
    Recording(tmp_path / "a.sbrec").replay(
        lambda data, arrived: recorded.append((0, arrived)),
        lambda data, arrived: recorded.append((1, arrived)),
    )
    assert len(recorded) == 300
    assert {stream for stream, _ in recorded[:150]} == {0, 1}  # or the threads never overlapped
    assert handled == recorded


def test_the_streams_are_lined_up_in_a_block_s_turn(monkeypatch):
    # Matching reads both rings, so it must not run while the other stream's block is handled.
    pipeline = Pipeline(lambda *event, **data: None)
    in_turn = []
    monkeypatch.setattr(
        pipeline.line_up, "step", lambda apart: in_turn.append(pipeline._turn.locked())
    )
    for n in range(3):
        pipeline.on_pc_block(sound(n), n / 100)
        pipeline.on_game_block(sound(n), n / 100)
    assert in_turn == [True] * 3


def test_a_replay_of_both_streams_gives_the_same_sound_and_events(tmp_path):
    def live(pipeline: Pipeline) -> None:
        for n in range(250):
            late_pc = 0.02 if n >= 150 else 0  # two blocks of the whole PC lost, 1.5 s in
            late_game = 0.03 if n >= 100 else 0  # three of the game lost, 1 s in
            pipeline.on_game_block(sound(1_000 + n), n / 100 + 0.004 + late_game)
            pipeline.on_pc_block(sound(n), n / 100 + late_pc)

    events, emit = collecting()
    with Recorder(tmp_path / "a.sbrec") as recorder:
        pipeline = Pipeline(emit, recorder)
        live(pipeline)
    original = state(pipeline, events)
    # Or it proves little: sound was lost from both streams, and both were timed.
    for told in ("gap", "timed"):
        assert {data["stream"] for kind, _, data in events if kind == told} == {"game", "pc"}

    for _ in range(2):
        events, emit = collecting()
        again = Pipeline(emit)
        Recording(tmp_path / "a.sbrec").replay(again.on_pc_block, again.on_game_block)
        assert state(again, events) == original


@pytest.mark.local
def test_a_live_session_of_both_streams_replays_identically(tmp_path):
    import os

    import pyaudiowpatch as pa

    audio = pa.PyAudio()
    device = audio.get_host_api_info_by_type(pa.paWASAPI)["defaultOutputDevice"]
    out = audio.open(RATE, 2, pa.paFloat32, output=True, output_device_index=device)
    hiss = np.random.default_rng(0).standard_normal((2 * RATE, 2)) * 0.003
    try:
        with EventLog(tmp_path / "live.jsonl") as log, Recorder(tmp_path / "a.sbrec") as recorder:
            pipeline = Pipeline(log.emit, recorder)
            held = [False]

            def game_block_held_up_once(data: bytes, arrived: float) -> None:
                pipeline.on_game_block(data, arrived)
                if pipeline.game.written >= RATE and not held[0]:
                    held[0] = True
                    time.sleep(0.3)  # loses real sound from the game's stream

            with WholePcSource(pipeline.on_pc_block):
                with GameSource(os.getpid(), game_block_held_up_once):
                    out.write(hiss.astype(np.float32).tobytes())
                    time.sleep(1)
    finally:
        out.close()
        audio.terminate()

    def seen(path) -> list:
        return [(e.kind, e.frame, e.data) for e in read_events(path)[1:]]

    original = state(pipeline, seen(tmp_path / "live.jsonl"))
    # The streams were lined up, then the game's stream lost sound. Whether they were lined
    # up again before the hiss ended depends on how soon the loss was found.
    every = [(kind, data["stream"]) for kind, _, data in original[0]]
    assert {("timed", "pc"), ("timed", "game")} <= set(every)
    kinds = [told for told in every if told[0] != "timed"]
    assert kinds[:2] == [("lined_up", "game"), ("gap", "game")]
    assert kinds[2:] in ([], [("lined_up", "game")])
    # The log alone says how long after its sound arrived each match was made. A match waits
    # until the whole PC's stream is 100 ms past the piece, and the game's runs behind it. The
    # first also waits out the hold-up above, which begins as its piece ends.
    took = delays(read_events(tmp_path / "live.jsonl"))["lined_up", "game"]
    assert 0.2 < took[0] < 0.5 and all(0.03 < seconds < 0.2 for seconds in took[1:])
    assert pipeline.pc.written > 2 * RATE and pipeline.game.written > 2 * RATE
    with EventLog(tmp_path / "replay.jsonl") as log:
        again = Pipeline(log.emit)
        Recording(tmp_path / "a.sbrec").replay(again.on_pc_block, again.on_game_block)
    assert state(again, seen(tmp_path / "replay.jsonl")) == original
