import pytest

from soundbearing.events import Event, EventLog, read_events
from soundbearing.latency import delays, main, table


def header(rate: int = 48_000) -> Event:
    return Event("header", 0, 0.0, {"rate": rate})


def timed(stream: str, frame_zero: float) -> Event:
    return Event("timed", 0, 0.0, {"stream": stream, "frame_zero": frame_zero})


def onset(stream: str, frame: int, clock: float) -> Event:
    return Event("onset", frame, clock, {"stream": stream})


def test_a_delay_runs_from_the_arrival_of_the_frame_to_the_sending_of_the_event():
    # Frame 0 arrived at 100 s, so frame 48,000 arrived at 101 s. The event came 20 ms later.
    found = delays([header(), timed("pc", 100.0), onset("pc", 48_000, 101.02)])
    assert found == {("onset", "pc"): [pytest.approx(0.02)]}


def test_the_rate_comes_from_the_header():
    found = delays([header(44_100), timed("pc", 100.0), onset("pc", 44_100, 101.02)])
    assert found == {("onset", "pc"): [pytest.approx(0.02)]}


def test_each_event_uses_the_latest_time_its_stream_gave_before_it():
    log = [header(), timed("pc", 100.0), onset("pc", 48_000, 101.02),
           timed("pc", 100.001), onset("pc", 96_000, 102.021)]  # fmt: skip
    assert delays(log) == {("onset", "pc"): [pytest.approx(0.02), pytest.approx(0.02)]}


def test_an_event_sent_before_its_stream_was_timed_uses_the_first_time_given():
    log = [header(), onset("pc", 4_800, 100.12), timed("pc", 100.0), timed("pc", 500.0)]
    assert delays(log) == {("onset", "pc"): [pytest.approx(0.02)]}


def test_the_streams_are_kept_apart():
    log = [header(), timed("pc", 100.0), timed("game", 100.03),
           onset("game", 48_000, 101.05), onset("pc", 48_000, 101.05)]  # fmt: skip
    assert delays(log) == {
        ("onset", "game"): [pytest.approx(0.02)],
        ("onset", "pc"): [pytest.approx(0.05)],
    }


def test_each_kind_of_event_is_kept_apart_and_listed_in_order():
    label = Event("label", 48_000, 101.25, {"stream": "pc"})
    found = delays([header(), timed("pc", 100.0), onset("pc", 48_000, 101.02), label])
    assert found == {("onset", "pc"): [pytest.approx(0.02)], ("label", "pc"): [pytest.approx(0.25)]}
    assert [row.split(" | ")[0] for row in table(found).splitlines()[2:]] == ["| label", "| onset"]


def test_events_that_cannot_be_timed_are_left_out():
    log = [header(), timed("pc", 100.0), Event("note", 48_000, 101.0, {}),
           onset("game", 48_000, 101.0)]  # fmt: skip
    assert delays(log) == {}


def test_the_table_gives_the_middle_and_the_slow_end_in_milliseconds():
    took = [n / 1000 for n in range(1, 102)]  # 1 ms to 101 ms
    assert table({("onset", "pc"): took}).splitlines() == [
        "| Event | Stream | Count | Median ms | 95th | 99th | Worst |",
        "|---|---|---|---|---|---|---|",
        "| onset | pc | 101 | 51.0 | 96.0 | 100.0 | 101.0 |",
    ]


def test_a_log_on_disk_is_reported_from_the_command_line(tmp_path, capsys):
    with EventLog(tmp_path / "log.jsonl") as log:
        log.emit("timed", 0, 0.0, stream="pc", frame_zero=100.0)
        log.emit("onset", 48_000, 101.02, stream="pc")
    assert delays(read_events(tmp_path / "log.jsonl")) == {("onset", "pc"): [pytest.approx(0.02)]}
    main([str(tmp_path / "log.jsonl")])
    row = capsys.readouterr().out.splitlines()[2]
    assert row == "| onset | pc | 1 | 20.0 | 20.0 | 20.0 | 20.0 |"
