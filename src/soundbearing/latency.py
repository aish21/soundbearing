"""How long after its sound arrived each event was sent, worked out from an event log.

An event says where in the sound it happened, as a frame, and when it was sent. A "timed"
event says when its stream's frame 0 arrived. Frame n arrived n / rate seconds after that,
and the event was sent later still: the difference is the delay. The reasons are in
docs/decisions/0010-event-log.md.

Usage: python -m soundbearing.latency LOG
"""

import sys
from collections.abc import Iterable
from pathlib import Path

import numpy as np

from soundbearing.events import Event, read_events


def delays(events: Iterable[Event]) -> dict[tuple[str, str], list[float]]:
    """Seconds from a frame's arrival to the event about it, for each kind and stream.

    The first event must be the header. Events that name no stream, or a stream that was
    never timed, are left out.

    Only the log of a live session gives true figures. A replay delivers hours of sound in
    seconds, so its events are sent long before the recorded arrival times say they could be.
    """
    header, *events = events
    rate = header.data["rate"]
    # The two clocks drift apart, so each event uses the latest time its stream gave before
    # it. One sent before the first uses the first: frame 0 has hardly moved by then.
    frame_zero: dict[str, float] = {}
    for event in reversed(events):
        if event.kind == "timed":
            frame_zero[event.data["stream"]] = event.data["frame_zero"]
    found: dict[tuple[str, str], list[float]] = {}
    for event in events:
        stream = event.data.get("stream")
        if event.kind == "timed":
            frame_zero[stream] = event.data["frame_zero"]
        elif stream in frame_zero:
            arrived = frame_zero[stream] + event.frame / rate
            found.setdefault((event.kind, stream), []).append(event.clock - arrived)
    return found


def table(found: dict[tuple[str, str], list[float]]) -> str:
    """The delays as a table in Markdown: the middle, and how slow the slowest few were."""
    rows = ["| Event | Stream | Count | Median ms | 95th | 99th | Worst |"]
    rows.append("|---|---|---|---|---|---|---|")
    for (kind, stream), took in sorted(found.items()):
        shares = np.percentile(np.array(took) * 1000, [50, 95, 99, 100])
        cells = " | ".join(f"{share:.1f}" for share in shares)
        rows.append(f"| {kind} | {stream} | {len(took)} | {cells} |")
    return "\n".join(rows)


def main(arguments: list[str]) -> None:
    (path,) = arguments
    print(table(delays(read_events(Path(path)))))


if __name__ == "__main__":
    main(sys.argv[1:])
