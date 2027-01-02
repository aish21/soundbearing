import os
import subprocess
import sys
import threading
import time

import comtypes
import numpy as np
import pytest

from soundbearing import capture, outputs
from soundbearing.capture import Capture, WholePcSource
from soundbearing.line_up import fit
from soundbearing.outputs import Outputs, choose
from soundbearing.ring_buffer import RingBuffer

RATE = 48_000
MONITOR, HEADSET, SURROUND = "monitor", "headset", "surround"


def seen(playing: tuple = (), default: str | None = MONITOR, present: tuple | None = None):
    return Outputs((MONITOR, HEADSET) if present is None else present, default, playing)


def test_before_the_game_makes_a_sound_the_default_is_used():
    assert choose(seen(), on=None) == MONITOR


def test_the_output_the_game_is_playing_on_is_used_whatever_the_default():
    assert choose(seen(playing=(HEADSET,)), on=None) == HEADSET
    assert choose(seen(playing=(HEADSET,)), on=MONITOR) == HEADSET


def test_a_changed_default_moves_nothing_while_the_game_stays():
    # Plug in a headset and Windows makes it the default, but a game may stay where it was.
    assert choose(seen(playing=(MONITOR,), default=HEADSET), on=MONITOR) == MONITOR


def test_a_game_on_two_outputs_keeps_the_one_being_listened_on():
    both = (MONITOR, HEADSET)
    assert choose(seen(playing=both), on=HEADSET) == HEADSET
    assert choose(seen(playing=both, default=HEADSET), on=MONITOR) == MONITOR


def test_a_game_on_two_other_outputs_is_heard_on_the_default_if_it_is_one_of_them():
    present = (MONITOR, HEADSET, SURROUND)
    two = (HEADSET, SURROUND)
    assert choose(seen(two, default=SURROUND, present=present), on=MONITOR) == SURROUND
    assert choose(seen(two, default=MONITOR, present=present), on=MONITOR) == HEADSET


def test_a_game_that_falls_silent_moves_nothing():
    assert choose(seen(default=HEADSET), on=MONITOR) == MONITOR


def test_when_the_output_is_unplugged_and_the_game_is_silent_the_default_is_used():
    assert choose(seen(default=HEADSET, present=(HEADSET,)), on=MONITOR) == HEADSET


def test_with_no_output_at_all_there_is_nothing_to_choose():
    assert choose(seen(default=None, present=()), on=MONITOR) is None


class FakeAudio:
    """Stands in for PyAudio. It has three outputs, and the third has six channels.

    The headset's microphone has the same name as its earphones, as many do.

    `log` is shared by every instance: what was opened and closed, in order.
    """

    log: list[str] = []
    channels = {MONITOR: 2, HEADSET: 2, SURROUND: 6}

    def _speaker(self, name: str) -> dict:
        return {"index": name, "name": name, "maxOutputChannels": self.channels[name],
                "maxInputChannels": 0, "defaultSampleRate": 48_000.0}  # fmt: skip

    def get_default_wasapi_device(self, d_out: bool) -> dict:
        return self._speaker(MONITOR)

    def get_device_info_generator_by_host_api(self, host_api_type: int):
        yield self._speaker(HEADSET) | {"index": "microphone", "maxOutputChannels": 0}
        yield from (self._speaker(name) for name in self.channels)

    def get_wasapi_loopback_analogue_by_dict(self, speaker: dict) -> dict:
        return speaker | {"maxInputChannels": speaker["maxOutputChannels"]}

    def open(self, _rate, _channels, _format, **how):
        device = how.get("input_device_index", how.get("output_device_index"))
        if how.get("input"):
            self.log.append(f"listen on {device}")
        return self

    def close(self) -> None:
        pass

    def terminate(self) -> None:
        self.log.append("closed")


@pytest.fixture
def windows(monkeypatch):
    """A made-up PC. Set `windows.now` to what Windows should say when asked."""

    class Windows:
        now: Outputs | Exception = seen()
        asked = 0

    def look(_pid: int) -> Outputs:
        Windows.asked += 1
        if isinstance(Windows.now, Exception):
            raise Windows.now
        return Windows.now

    FakeAudio.log = []
    monkeypatch.setattr(capture.pa, "PyAudio", FakeAudio)
    monkeypatch.setattr(outputs, "look", look)
    monkeypatch.setattr(outputs, "name", lambda output: output)
    return Windows


def following(**more) -> WholePcSource:
    return WholePcSource(lambda *_: None, game=1234, check_s=0.005, **more)


def until(happened, seconds: float = 2) -> bool:
    """Wait for something that another thread does."""
    give_up = time.perf_counter() + seconds
    while not happened() and time.perf_counter() < give_up:
        time.sleep(0.002)
    return happened()


def checked_again(windows) -> bool:
    asked = windows.asked
    return until(lambda: windows.asked >= asked + 3)


def test_it_opens_on_the_output_the_game_is_playing_on(windows):
    windows.now = seen(playing=(HEADSET,))
    with following() as source:
        assert (source.output, source.error) == (HEADSET, None)
    assert FakeAudio.log == [f"listen on {HEADSET}", "closed"]


def test_it_moves_when_the_game_moves(windows):
    windows.now = seen(playing=(MONITOR,))
    with following() as source:
        assert source.output == MONITOR
        windows.now = seen(playing=(HEADSET,))
        assert until(lambda: source.output == HEADSET)
        assert checked_again(windows)
    assert FakeAudio.log == [f"listen on {MONITOR}", "closed", f"listen on {HEADSET}", "closed"]


def test_it_stays_when_only_the_default_changes(windows):
    windows.now = seen(playing=(MONITOR,))
    with following() as source:
        windows.now = seen(playing=(MONITOR,), default=HEADSET)
        assert checked_again(windows)
        assert source.output == MONITOR
    assert FakeAudio.log == [f"listen on {MONITOR}", "closed"]


def test_an_output_it_cannot_use_is_refused_once_and_left_when_the_game_moves_on(windows):
    present = (MONITOR, HEADSET, SURROUND)
    windows.now = seen(playing=(MONITOR,), present=present)
    with following() as source:
        windows.now = seen(playing=(SURROUND,), present=present)
        assert until(lambda: source.error is not None)
        assert source.output is None
        assert "48000 Hz with 6 channels" in str(source.error)
        assert checked_again(windows)
        assert FakeAudio.log == [f"listen on {MONITOR}", "closed", "closed"]  # tried only once
        windows.now = seen(playing=(HEADSET,), present=present)
        assert until(lambda: source.output == HEADSET)
        assert source.error is None


def test_starting_on_an_output_it_cannot_use_is_not_the_end(windows):
    windows.now = seen(playing=(SURROUND,), present=(MONITOR, SURROUND))
    with following() as source:
        assert source.output is None and isinstance(source.error, ValueError)
        windows.now = seen(playing=(MONITOR,), present=(MONITOR, SURROUND))
        assert until(lambda: source.output == MONITOR)


def test_an_output_the_capture_library_does_not_know_is_named_in_the_reason(windows):
    windows.now = seen(playing=("elsewhere",), present=(MONITOR, "elsewhere"))
    with following() as source:
        assert source.output is None and "elsewhere" in str(source.error)


def test_with_no_output_at_all_it_waits_for_one(windows):
    windows.now = seen(default=None, present=())
    with following() as source:
        assert source.output is None and isinstance(source.error, LookupError)
        windows.now = seen()
        assert until(lambda: source.output == MONITOR)
        assert source.error is None


@pytest.mark.parametrize("failure", [OSError("busy"), comtypes.COMError(-1, "busy", ())])
def test_a_question_windows_cannot_answer_is_asked_again(windows, failure):
    windows.now = seen(playing=(MONITOR,))
    with following() as source:
        windows.now = failure
        assert checked_again(windows)
        assert (source.output, source.error) == (MONITOR, None)  # it keeps what it has
        windows.now = seen(playing=(HEADSET,))
        assert until(lambda: source.output == HEADSET)


def test_if_the_first_question_fails_it_says_why_and_asks_again(windows):
    windows.now = OSError("busy")
    with following() as source:
        assert source.output is None and str(source.error) == "busy"
        windows.now = seen()
        assert until(lambda: source.output == MONITOR)
        assert source.error is None


def test_closing_ends_the_following(windows):
    before = threading.active_count()
    with following() as source:
        assert threading.active_count() == before + 1
    assert threading.active_count() == before
    assert source.output is None
    assert FakeAudio.log[-1] == "closed"


def test_without_a_game_it_listens_on_the_default_and_asks_windows_nothing(windows):
    windows.now = RuntimeError("must not be asked")
    with WholePcSource(lambda *_: None) as source:
        assert source.output == MONITOR
        time.sleep(0.02)
    assert windows.asked == 0
    assert FakeAudio.log == [f"listen on {MONITOR}", "closed"]


@pytest.mark.local
def test_windows_says_which_outputs_there_are_and_where_this_program_is_playing():
    from test_game_source import playing

    quiet = outputs.look(os.getpid())
    assert quiet.default in quiet.present and quiet.playing == ()
    assert outputs.name(quiet.default)
    with playing(1):
        time.sleep(0.3)
        assert outputs.look(os.getpid()).playing == (quiet.default,)


# A game in a process of its own: a faint hiss on each of the outputs named, one after another.
GAME = """
import sys, time
import numpy as np
import pyaudiowpatch as pa

seed, seconds, names = int(sys.argv[1]), float(sys.argv[2]), sys.argv[3:]
frames = int(seconds * 48_000) * len(names)
hiss = (np.random.default_rng(seed).standard_normal((frames, 2)) * 0.003).astype(np.float32)
sent = [0]

def callback(_in, frames, _time, _status):
    block = hiss[sent[0] : sent[0] + frames]
    sent[0] += frames
    return block.tobytes(), pa.paContinue

for name in names:
    audio = pa.PyAudio()
    every = audio.get_device_info_generator_by_host_api(host_api_type=pa.paWASAPI)
    output = next(o for o in every if o["name"] == name and o["maxOutputChannels"])
    out = audio.open(48_000, 2, pa.paFloat32, output=True, output_device_index=output["index"],
                     stream_callback=callback)
    time.sleep(seconds)
    out.close()
    audio.terminate()
"""


@pytest.mark.local
def test_it_follows_a_game_from_one_output_to_another():
    import pyaudiowpatch as pa

    audio = pa.PyAudio()
    first = audio.get_default_wasapi_device(d_out=True)["name"]
    every = audio.get_device_info_generator_by_host_api(host_api_type=pa.paWASAPI)
    others = [o["name"] for o in every if o["name"] != first and not o["isLoopbackDevice"]
              and (o["maxOutputChannels"], o["defaultSampleRate"]) == (2, 48_000)]  # fmt: skip
    audio.terminate()
    if not others:
        pytest.skip("needs a second output with 2 channels at 48 kHz")

    ring, gaps = RingBuffer(blocks=1_000), []
    capture = Capture(ring, lambda kind, *_, **__: kind == "gap" and gaps.append(kind))
    game = subprocess.Popen([sys.executable, "-c", GAME, "7", "3", first, others[0]])
    try:
        time.sleep(1.5)  # the game starts, and makes its first sound
        with WholePcSource(capture.on_block, game=game.pid, check_s=0.2) as source:
            assert source.output == first
            assert until(lambda: source.output == others[0], seconds=5)
            time.sleep(1.5)
            heard = ring.read(ring.written - RATE // 2, RATE // 2)
    finally:
        game.wait(timeout=10)
    # What it hears on the second output is the game's hiss, and the move cost some sound.
    played = np.random.default_rng(7).standard_normal((6 * RATE, 2))[:, 0]
    assert not heard.lost and fit(heard.samples[:, 0].astype(np.float64), played).clear
    assert gaps
