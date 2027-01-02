import hashlib
import time

import numpy as np
import pytest

from soundbearing import background_file
from soundbearing.capture import Capture, WholePcSource
from soundbearing.events import EventLog, read_events
from soundbearing.recording import Recorder, Recording
from soundbearing.ring_buffer import RingBuffer

BLOCK = 480


def sound(number: int, frames: int = BLOCK) -> bytes:
    """A block that differs from every other, so that a mix-up would show."""
    return np.random.default_rng(number).standard_normal((frames, 2)).astype(np.float32).tobytes()


def replayed(path) -> list[tuple[bytes, float]]:
    blocks = []
    Recording(path).replay(lambda data, arrived: blocks.append((data, arrived)))
    return blocks


def test_blocks_and_arrival_times_come_back_exactly(tmp_path):
    sent = [(sound(n), 899_212.6917349 + n / 100 + 1e-7) for n in range(50)]
    with Recorder(tmp_path / "a.sbrec") as recorder:
        for data, arrived in sent:
            recorder.on_block(data, arrived)
    assert replayed(tmp_path / "a.sbrec") == sent


def test_blocks_of_two_streams_come_back_in_the_order_recorded_each_to_its_own(tmp_path):
    order = [0, 1, 1, 0, 0, 1, 0, 1, 1, 1]
    with Recorder(tmp_path / "a.sbrec") as recorder:
        for n, stream in enumerate(order):
            recorder.on_block(sound(n), n / 100, stream)
    came = []
    count = Recording(tmp_path / "a.sbrec").replay(
        lambda data, arrived: came.append((0, data, arrived)),
        lambda data, arrived: came.append((1, data, arrived)),
    )
    assert count == len(order)
    assert came == [(stream, sound(n), n / 100) for n, stream in enumerate(order)]


def test_a_stream_with_nothing_to_take_it_is_refused(tmp_path):
    with Recorder(tmp_path / "a.sbrec") as recorder:
        recorder.on_block(sound(0), 0.0)
        recorder.on_block(sound(1), 0.01, stream=1)
    with pytest.raises(ValueError, match="holds stream 1"):
        Recording(tmp_path / "a.sbrec").replay(lambda data, arrived: None)


def test_a_recording_knows_its_format(tmp_path):
    with Recorder(tmp_path / "a.sbrec", rate=44_100, block_frames=441, channels=2) as recorder:
        recorder.on_block(sound(0, 441), 1.0)
    recording = Recording(tmp_path / "a.sbrec")
    assert (recording.rate, recording.block_frames, recording.channels) == (44_100, 441, 2)
    assert recording.replay(lambda data, arrived: None) == 1


def test_a_block_cut_short_by_a_crash_is_left_out(tmp_path):
    with Recorder(tmp_path / "a.sbrec") as recorder:
        for n in range(3):
            recorder.on_block(sound(n), n / 100)
    whole = (tmp_path / "a.sbrec").read_bytes()
    (tmp_path / "a.sbrec").write_bytes(whole[:-100])
    assert replayed(tmp_path / "a.sbrec") == [(sound(0), 0.0), (sound(1), 0.01)]


def test_a_block_of_the_wrong_length_is_refused_before_it_can_spoil_the_file(tmp_path):
    with Recorder(tmp_path / "a.sbrec") as recorder:
        recorder.on_block(sound(0), 0.0)
        with pytest.raises(ValueError, match="expected 3840 bytes"):
            recorder.on_block(sound(1, 100), 0.01)
        recorder.on_block(sound(2), 0.02)
    assert [arrived for _, arrived in replayed(tmp_path / "a.sbrec")] == [0.0, 0.02]


@pytest.mark.parametrize("content", [b"", b"RIFF\x00\x00\x00\x00WAVEfmt " * 200, b'["a list"]\n'])
def test_a_file_that_is_not_a_recording_is_refused(tmp_path, content):
    (tmp_path / "other.wav").write_bytes(content)
    with pytest.raises(ValueError, match="not a SoundBearing recording"):
        Recording(tmp_path / "other.wav")


def test_a_recording_from_a_newer_version_is_refused(tmp_path):
    with Recorder(tmp_path / "a.sbrec"):
        pass
    content = (tmp_path / "a.sbrec").read_bytes()
    assert b'"version": 2' in content
    (tmp_path / "a.sbrec").write_bytes(content.replace(b'"version": 2', b'"version": 3'))
    with pytest.raises(ValueError, match="version 3"):
        Recording(tmp_path / "a.sbrec")


def test_recording_does_not_wait_for_a_slow_disk(tmp_path, monkeypatch):
    class SlowFile:
        def __init__(self, file):
            self.file = file

        def write(self, content):
            time.sleep(0.02)
            self.file.write(content)

        def __getattr__(self, name):
            return getattr(self.file, name)

    monkeypatch.setattr(
        background_file, "open", lambda path, mode: SlowFile(open(path, mode)), raising=False
    )
    with Recorder(tmp_path / "a.sbrec") as recorder:
        started = time.perf_counter()
        for n in range(20):
            recorder.on_block(sound(n), n / 100)
        assert time.perf_counter() - started < 0.1  # writing them takes 0.4 s
    assert len(replayed(tmp_path / "a.sbrec")) == 20


def test_a_replay_gives_the_same_sound_and_the_same_events_as_the_live_run(tmp_path):
    # One second on time, three blocks lost, then another second and a half.
    arrivals = [n / 100 for n in range(100)] + [1.03 + n / 100 for n in range(150)]

    def run(feed) -> tuple[list, bytes]:
        ring, events = RingBuffer(), []
        capture = Capture(ring, lambda *event, **data: events.append((event, data)))
        feed(capture.on_block)
        return events, ring.read(ring.written - ring.capacity, ring.capacity).samples.tobytes()

    def live(on_block) -> None:
        with Recorder(tmp_path / "a.sbrec") as recorder:
            for n, arrived in enumerate(arrivals):
                recorder.on_block(sound(n), arrived)
                on_block(sound(n), arrived)

    original = run(live)
    # Or the comparison proves little: sound was lost, and the stream was timed.
    assert {event[0] for event, _ in original[0]} == {"gap", "timed"}
    assert run(Recording(tmp_path / "a.sbrec").replay) == original
    assert run(Recording(tmp_path / "a.sbrec").replay) == original


@pytest.mark.local
def test_a_live_session_replays_with_identical_sound_and_events(tmp_path):
    import pyaudiowpatch as pa

    def run(name: str, deliver) -> tuple[list, str, int]:
        """Capture, with a stand-in for the later stages that hears every frame in order."""
        ring, heard, position = RingBuffer(), hashlib.sha256(), [0]
        with EventLog(tmp_path / name) as log:
            capture = Capture(ring, log.emit)

            def on_block(data: bytes, arrived: float) -> None:
                capture.on_block(data, arrived)
                while position[0] < ring.written:
                    count = min(ring.written - position[0], ring.capacity)
                    chunk = ring.read(position[0], count)
                    heard.update(chunk.samples.tobytes())
                    position[0] = chunk.end

            deliver(on_block)
        events = [(e.kind, e.frame, e.data) for e in read_events(tmp_path / name)[1:]]
        return events, heard.hexdigest(), position[0]

    def live(on_block) -> None:
        blocks = [0]

        def recorded_and_held_up(data: bytes, arrived: float) -> None:
            recorder.on_block(data, arrived)
            on_block(data, arrived)
            blocks[0] += 1
            if blocks[0] == 100:
                time.sleep(0.3)  # loses real sound, so that there is a gap to reproduce

        rng = np.random.default_rng(0)
        hiss = (rng.standard_normal((120_000, 2)) * 0.003).astype(np.float32).tobytes()
        audio = pa.PyAudio()
        device = audio.get_default_wasapi_device(d_out=True)["index"]
        out = audio.open(48_000, 2, pa.paFloat32, output=True, output_device_index=device)
        try:
            with Recorder(tmp_path / "a.sbrec") as recorder, WholePcSource(recorded_and_held_up):
                out.write(hiss)  # returns when 2.5 seconds have been handed to Windows
                time.sleep(0.5)
        finally:
            out.close()
            audio.terminate()

    try:
        original = run("live.jsonl", live)
        again = run("replay.jsonl", Recording(tmp_path / "a.sbrec").replay)
    finally:
        (tmp_path / "a.sbrec").unlink(missing_ok=True)  # it holds whatever the PC was playing
    assert sorted({kind for kind, _, _ in original[0]}) == ["gap", "timed"]
    assert [kind for kind, _, _ in original[0]].count("gap") == 1
    assert original[2] > 2.5 * 48_000
    assert again == original
