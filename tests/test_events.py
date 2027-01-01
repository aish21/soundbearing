import threading
import time

import numpy as np
import pytest

from soundbearing import events
from soundbearing.events import Event, EventLog, read_events


def test_the_first_line_describes_the_log(tmp_path):
    with EventLog(tmp_path / "log.jsonl", rate=44_100, block_frames=441, channels=2):
        pass
    header = read_events(tmp_path / "log.jsonl")[0]
    assert (header.kind, header.frame) == ("header", 0)
    assert header.data["version"] == 1
    assert (header.data["rate"], header.data["block_frames"], header.data["channels"]) == (
        44_100,
        441,
        2,
    )
    assert header.data["started"].startswith("20")  # the date, for a person reading the file


def test_events_come_back_as_they_were_sent_and_in_order(tmp_path):
    with EventLog(tmp_path / "log.jsonl") as log:
        log.emit("gap", 96_000, 12.5, frames=1_440)
        log.emit("onset", 100_000, 12.75, level=-20.5, side="left")
    assert read_events(tmp_path / "log.jsonl")[1:] == [
        Event("gap", 96_000, 12.5, {"frames": 1_440}),
        Event("onset", 100_000, 12.75, {"level": -20.5, "side": "left"}),
    ]


def test_each_event_is_one_line_of_json(tmp_path):
    with EventLog(tmp_path / "log.jsonl") as log:
        log.emit("gap", 96_000, 12.5, frames=1_440)
    lines = (tmp_path / "log.jsonl").read_text(encoding="utf-8").splitlines()
    assert lines[1] == '{"kind": "gap", "frame": 96000, "clock": 12.5, "data": {"frames": 1440}}'


def test_closing_writes_everything_still_waiting(tmp_path):
    with EventLog(tmp_path / "log.jsonl") as log:
        for number in range(5_000):
            log.emit("onset", number, 0.0)
    assert [event.frame for event in read_events(tmp_path / "log.jsonl")[1:]] == list(range(5_000))


def test_events_reach_the_file_without_closing_the_log(tmp_path):
    with EventLog(tmp_path / "log.jsonl") as log:
        log.emit("gap", 1, 0.0, frames=480)
        deadline = time.perf_counter() + 2
        while len(read_events(tmp_path / "log.jsonl")) < 2 and time.perf_counter() < deadline:
            time.sleep(0.01)
        assert len(read_events(tmp_path / "log.jsonl")) == 2  # a crash now would lose nothing


def test_emitting_does_not_wait_for_a_slow_disk(tmp_path, monkeypatch):
    class SlowFile:
        def __init__(self, file):
            self.file = file

        def write(self, text):
            time.sleep(0.02)
            self.file.write(text)

        def __getattr__(self, name):
            return getattr(self.file, name)

    def slow_open(path, mode="r", **options):
        file = open(path, mode, **options)
        return SlowFile(file) if "w" in mode else file

    monkeypatch.setattr(events, "open", slow_open, raising=False)
    with EventLog(tmp_path / "log.jsonl") as log:
        started = time.perf_counter()
        for number in range(20):
            log.emit("onset", number, 0.0)
        assert time.perf_counter() - started < 0.1  # writing them takes 0.4 s
    assert len(read_events(tmp_path / "log.jsonl")) == 21


def test_events_from_several_threads_are_all_written_whole(tmp_path):
    with EventLog(tmp_path / "log.jsonl") as log:

        def stage(name: str) -> None:
            for number in range(2_000):
                log.emit(name, number, 0.0, detail="x" * 50)

        threads = [threading.Thread(target=stage, args=(name,)) for name in ("a", "b", "c")]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    written = read_events(tmp_path / "log.jsonl")[1:]
    for name in ("a", "b", "c"):  # each thread's events are complete and in its own order
        assert [e.frame for e in written if e.kind == name] == list(range(2_000))


def test_a_value_that_cannot_be_written_fails_where_it_was_sent(tmp_path):
    with EventLog(tmp_path / "log.jsonl") as log:
        with pytest.raises(TypeError):
            log.emit("onset", 1, 0.0, samples={1, 2, 3})
        log.emit("onset", 2, 0.0)
    assert [event.frame for event in read_events(tmp_path / "log.jsonl")[1:]] == [2]


def test_numbers_from_numpy_are_accepted_for_the_frame_and_the_clock(tmp_path):
    with EventLog(tmp_path / "log.jsonl") as log:
        log.emit("gap", np.int64(96_000), np.float64(12.5), frames=1_440)
    assert read_events(tmp_path / "log.jsonl")[1] == Event("gap", 96_000, 12.5, {"frames": 1_440})


def test_a_folder_that_does_not_exist_fails_at_once(tmp_path):
    with pytest.raises(FileNotFoundError):
        EventLog(tmp_path / "missing" / "log.jsonl")


def test_emitting_after_closing_is_an_error_not_a_silent_loss(tmp_path):
    log = EventLog(tmp_path / "log.jsonl")
    log.close()
    with pytest.raises(ValueError, match="closed"):
        log.emit("gap", 1, 0.0)
