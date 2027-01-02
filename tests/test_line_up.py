import os
import time

import numpy as np
import pytest

from soundbearing.capture import WholePcSource
from soundbearing.game_source import GameSource
from soundbearing.line_up import ONCE_FOUND, PIECE, SEARCH, fit
from soundbearing.pipeline import Pipeline
from soundbearing.recording import Recorder, Recording

RATE, BLOCK = 48_000, 480


def noise(frames: int, seed: int = 0, bass: float = 0) -> np.ndarray:
    """Noise whose power falls as 1 / pitch ** bass: 0 is a hiss, 1 is as most real sound is."""
    pitches = np.fft.rfft(np.random.default_rng(seed).standard_normal(frames))
    pitch = np.fft.rfftfreq(frames)
    pitch[0] = pitch[1]
    shaped = np.fft.irfft(pitches / pitch ** (bass / 2), frames)
    return shaped / np.sqrt(np.mean(shaped**2))


def note(frames: int, hz: float = 440) -> np.ndarray:
    return np.sin(2 * np.pi * hz * np.arange(frames) / RATE)


@pytest.mark.parametrize("bass", [0, 1, 2])
def test_a_piece_is_found_where_it_was_taken_from(bass):
    whole = noise(PIECE + 2 * SEARCH, bass=bass)
    found = fit(whole[1_234 : 1_234 + PIECE], whole)
    assert (found.place, round(found.score, 6)) == (1_234, 1)
    assert found.clear and found.next_best < 0.1


def test_it_is_found_under_other_sound_and_at_another_volume():
    whole = noise(PIECE + 2 * SEARCH, bass=1)
    other = noise(PIECE + 2 * SEARCH, seed=1, bass=1)
    found = fit(0.2 * whole[7_000 : 7_000 + PIECE], whole + 3 * other)
    assert found.place == 7_000 and found.clear
    assert 0.2 < found.score < 0.5  # it is about a third of what is there


def test_a_steady_note_fits_in_many_places_and_is_not_trusted():
    whole = note(PIECE + 2 * SEARCH)
    found = fit(whole[1_234 : 1_234 + PIECE], whole)
    assert found.score > 0.99 and found.next_best > 0.99
    assert not found.clear


def test_unrelated_sound_is_not_trusted():
    assert not fit(noise(PIECE, seed=1), noise(PIECE + 2 * SEARCH)).clear


def test_a_silent_piece_is_not_matched():
    assert fit(np.zeros(PIECE), noise(PIECE + 2 * SEARCH)) is None
    assert fit(np.full(PIECE, 0.5), noise(PIECE + 2 * SEARCH)) is None  # nothing in it changes


def test_nothing_is_matched_against_silence():
    within = np.zeros(PIECE + 2 * SEARCH)
    assert fit(noise(PIECE), within) is None
    # A sliver of sound at one edge leaves a few places to score and none to compare them with.
    within[-30:] = noise(30, seed=1)
    assert fit(noise(PIECE), within) is None


def test_a_fit_too_faint_to_be_sure_of_is_not_trusted():
    whole = noise(PIECE + 2 * SEARCH)
    other = noise(PIECE + 2 * SEARCH, seed=1)
    found = fit(whole[7_000 : 7_000 + PIECE], whole + 15 * other)
    # The right place, and well clear of the rest, but the game is a fifteenth of what is there.
    assert found.place == 7_000 and found.score >= 2 * found.next_best
    assert 0.05 < found.score < 0.1
    assert not found.clear


# From here on, the two streams as the pipeline sees them.


def as_blocks(sound: np.ndarray) -> list[bytes]:
    """Cut into blocks. One channel of sound is put in both ears."""
    stereo = sound if sound.ndim == 2 else np.repeat(sound, 2).reshape(-1, 2)
    return [block.tobytes() for block in stereo.astype(np.float32).reshape(-1, BLOCK, 2)]


def session(played: np.ndarray, offset: int, behind: float = 0.03, pc=None, game=None) -> list:
    """Both streams' blocks, in the order they arrive: (arrived, stream, data, number).

    The whole PC hears `played` from its start. The game-only stream starts `offset` frames
    in, and each of its blocks arrives `behind` seconds after the whole PC's copy of it.
    `pc` and `game` change a stream's sound: each is given `played` and returns what is heard.
    """
    heard_pc = (pc or (lambda sound: sound))(played)
    heard_game = (game or (lambda sound: sound))(played)[offset:]
    heard_game = heard_game[: len(heard_game) // BLOCK * BLOCK]
    blocks = [((n + 1) * BLOCK / RATE, 0, data, n) for n, data in enumerate(as_blocks(heard_pc))]
    blocks += [
        ((offset + (n + 1) * BLOCK) / RATE + behind, 1, data, n)
        for n, data in enumerate(as_blocks(heard_game))
    ]
    return sorted(blocks, key=lambda block: block[:2])


def collecting(events: list):
    """Puts what the pipeline notices in `events`, but for the twice-a-second "timed"."""

    def emit(kind: str, frame: int, _clock: float, **data) -> None:
        if kind != "timed":
            events.append((kind, frame, data))

    return emit


def run(blocks: list, recorder: Recorder | None = None) -> tuple[Pipeline, list]:
    events = []
    pipeline = Pipeline(collecting(events), recorder)
    for arrived, stream, data, _ in blocks:
        (pipeline.on_game_block if stream else pipeline.on_pc_block)(data, arrived)
    return pipeline, events


def lined_up(events: list) -> list:
    return [(frame, data["offset"]) for kind, frame, data in events if kind == "lined_up"]


@pytest.mark.parametrize(("offset", "behind"), [(12_345, 0.03), (480, 0.042), (30_000, -0.013)])
def test_the_streams_are_lined_up_to_the_frame(offset, behind):
    # Two seconds, so that both rings still hold all of it afterwards.
    pipeline, events = run(session(noise(2 * RATE, bass=1), offset, behind))
    assert pipeline.line_up.lined_up and pipeline.line_up.offset == offset
    assert [found for _, found in lined_up(events)] == [offset]
    kind, frame, data = events[0]
    assert data["stream"] == "game" and data["score"] > 0.99 and data["next_best"] < 0.1
    # The event's frame is where the matched piece ended, and the piece is in both streams.
    in_game = pipeline.game.read(frame - PIECE, PIECE)
    in_pc = pipeline.pc.read(frame - PIECE + offset, PIECE)
    assert not in_game.lost and not in_pc.lost
    assert in_game.samples.tobytes() == in_pc.samples.tobytes()


def test_a_match_is_timed_when_it_is_known_and_not_when_its_block_arrived():
    # Matching takes milliseconds. Stamped with the block's arrival, the log would hide them.
    sent = []
    pipeline = Pipeline(lambda kind, _frame, clock, **_: kind == "lined_up" and sent.append(clock))
    before = time.perf_counter()
    for arrived, stream, data, _ in session(noise(2 * RATE, bass=1), 480):
        (pipeline.on_game_block if stream else pipeline.on_pc_block)(data, arrived)
    assert len(sent) == 1 and before < sent[0] < time.perf_counter()
    assert before > 3  # the arrival times here run from 0 to 2 s, so they cannot pass for it


def test_sound_in_one_ear_only_is_enough():
    for ear in (0, 1):
        played = np.zeros((2 * RATE, 2))
        played[:, ear] = noise(2 * RATE, bass=1)
        pipeline, events = run(session(played, 12_345))
        assert [found for _, found in lined_up(events)] == [12_345]


def test_the_slow_first_match_is_made_before_any_sound_arrives(monkeypatch):
    # numpy sets itself up the first time it transforms sound of some length, and capture
    # would wait for that. A pipeline that has just been made must already have done it.
    blocks = session(noise(2 * RATE, bass=1), 12_345)
    lengths = []
    transform = np.fft.rfft

    def noting_the_length(sound: np.ndarray, size: int) -> np.ndarray:
        lengths.append(size)
        return transform(sound, size)

    monkeypatch.setattr(np.fft, "rfft", noting_the_length)
    Pipeline(lambda *_, **__: None)
    made_ready = set(lengths)
    assert made_ready
    del lengths[:]
    assert run(blocks)[0].line_up.lined_up
    assert set(lengths) == made_ready


def test_before_the_first_match_the_arrival_times_give_a_rough_answer():
    blocks = session(noise(RATE), 12_345)  # too short for a match
    pipeline, events = run(blocks)
    assert not pipeline.line_up.lined_up and not events
    assert abs(pipeline.line_up.offset - 12_345) < SEARCH
    assert Pipeline(lambda *_, **__: None).line_up.offset is None


def test_silence_and_steady_notes_leave_the_streams_not_lined_up():
    for played in (np.zeros(4 * RATE), note(4 * RATE)):
        pipeline, events = run(session(played, 12_345))
        assert not pipeline.line_up.lined_up and not events


def test_a_game_that_starts_silent_is_lined_up_when_it_makes_sound():
    played = np.concatenate((np.zeros(3 * RATE), noise(3 * RATE, bass=1)))
    pipeline, events = run(session(played, 12_345, pc=lambda s: s + noise(len(s), seed=5, bass=1)))
    assert pipeline.line_up.lined_up
    assert [found for _, found in lined_up(events)] == [12_345]


def test_the_answer_is_checked_every_ten_seconds():
    pipeline, events = run(session(noise(23 * RATE, bass=1), 12_345))
    frames = [frame for frame, _ in lined_up(events)]
    assert [found for _, found in lined_up(events)] == [12_345] * 3
    assert np.diff(frames).tolist() == [ONCE_FOUND, ONCE_FOUND]


def test_a_check_that_finds_nothing_keeps_the_last_answer():
    played = np.concatenate((noise(5 * RATE, bass=1), note(18 * RATE)))
    pipeline, events = run(session(played, 12_345))
    assert pipeline.line_up.lined_up and pipeline.line_up.offset == 12_345
    assert len(lined_up(events)) == 1


def losing(blocks: list, stream: int, first: int, count: int) -> list:
    """The session without `count` blocks of one stream, which never arrive."""
    return [b for b in blocks if not (b[1] == stream and first <= b[3] < first + count)]


@pytest.mark.parametrize("stream", [0, 1])
def test_lost_sound_puts_the_answer_in_doubt_until_it_is_matched_again(stream):
    blocks = losing(session(noise(6 * RATE, bass=1), 12_345), stream, 250, 3)
    doubted = []
    pipeline, events = run(blocks[: len(blocks) // 2])
    for arrived, which, data, _ in blocks[len(blocks) // 2 :]:
        (pipeline.on_game_block if which else pipeline.on_pc_block)(data, arrived)
        doubted.append(not pipeline.line_up.lined_up)
        assert pipeline.line_up.offset == 12_345  # the last answer is kept while in doubt
    assert any(doubted) and pipeline.line_up.lined_up
    (kind, gap_frame, gap), *_ = [event for event in events if event[0] == "gap"]
    assert [event[0] for event in events] == ["lined_up", "gap", "lined_up"]
    # Three blocks of silence stand in for the lost sound, so the streams are as far apart
    # as before.
    assert [found for _, found in lined_up(events)] == [12_345, 12_345]
    # The second match used only sound from after the gap, in both streams.
    piece_starts = lined_up(events)[1][0] - PIECE
    ends = gap_frame + gap["frames"]
    assert piece_starts >= (ends if stream else ends - 12_345 + SEARCH - 2 * BLOCK)


def test_a_stream_that_comes_back_placed_differently_is_lined_up_afresh():
    played = noise(6 * RATE, bass=1)
    # The game-only stream is opened afresh 2.5 seconds in. Three blocks never arrive, and
    # the new stream runs 100 frames nearer to the whole PC than the old one did.
    before = session(played, 12_345)
    after = session(played, 12_345 + 3 * BLOCK + 100, behind=0.03 - 100 / RATE)
    blocks = [b for b in before if b[1] == 0 or b[3] < 250]
    blocks += [b[:3] + (b[3] + 253,) for b in after if b[1] == 1 and b[3] >= 250]
    pipeline, events = run(sorted(blocks, key=lambda block: block[:2]))
    assert [event[0] for event in events] == ["lined_up", "gap", "lined_up"]
    assert [found for _, found in lined_up(events)] == [12_345, 12_445]
    assert pipeline.line_up.offset == 12_445


def test_a_replay_lines_up_in_exactly_the_same_way(tmp_path):
    blocks = losing(session(noise(5 * RATE, bass=1), 12_345), 1, 250, 3)
    with Recorder(tmp_path / "a.sbrec") as recorder:
        pipeline, events = run(blocks, recorder)
    assert len(lined_up(events)) == 2  # or it proves little
    again = []
    replayed = Pipeline(collecting(again))
    Recording(tmp_path / "a.sbrec").replay(replayed.on_pc_block, replayed.on_game_block)
    assert again == events
    assert (replayed.line_up.offset, replayed.line_up.lined_up) == (12_345, True)


@pytest.mark.local
def test_live_streams_are_lined_up_to_the_frame():
    from test_game_source import place, playing

    events = []
    pipeline = Pipeline(collecting(events))
    with playing(4) as played:
        with WholePcSource(pipeline.on_pc_block), GameSource(os.getpid(), pipeline.on_game_block):
            time.sleep(2.5)
    assert pipeline.line_up.lined_up and [kind for kind, _, _ in events] == ["lined_up"]
    # The hiss is known, so each stream can be placed against it: frame 0 of each stream is
    # some sample of the hiss, and the difference is how far apart the streams truly are.
    heard = [ring.read(ring.written - RATE, RATE) for ring in (pipeline.pc, pipeline.game)]
    pc_zero, game_zero = (place(chunk.samples[:, 0], 0, played) - chunk.start for chunk in heard)
    assert pipeline.line_up.offset == game_zero - pc_zero
