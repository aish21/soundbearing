# 0011: Recording and replay

- **Date:** 1 January 2027
- **Status:** Accepted. Built in Phase 1.

## Context

A recording that replays with exactly the results of the live run is what makes every later stage testable: the same session can be run again after each change, and any difference is a difference in the code. Phase 1 is not done without it.

## Question 1: what a recording holds

| Option | For | Against |
|---|---|---|
| 1. The sound alone | Small, and any player opens it | Lost sound is found from arrival times. Without them a replay cannot find the same gaps, so its frame numbers differ |
| 2. Every block as it arrived, with its arrival time | A replay sees exactly what the live run saw | Not playable as it is |
| 3. The ring's contents, after gaps are filled | Frame numbers are already right | Capture itself is then never tested by a replay |

**Choice: option 2.**

## Question 2: the file

| Option | For | Against |
|---|---|---|
| 1. Our own file: one line of text describing the format, then each block with its arrival time | One file. Every block is the same length, so a crash can only spoil the last. No new dependency | No player opens it |
| 2. A WAV file, with the arrival times beside it | Playable | Two files to keep together. Python's own WAV support cannot write this kind of sample |
| 3. A NumPy archive | One line of code | Written in one go at the end, so a crash loses the session, and an hour is 1.4 GB in memory |

**Choice: option 1,** with the extension `.sbrec`. It is written through the same background writer as the event log ([decision 0010](0010-event-log.md)), so capture never waits for the disk.

## Question 3: how a replay is delivered

| Option | For | Against |
|---|---|---|
| 1. As fast as the file can be read, with the original arrival times | An hour replays in seconds, so tests stay quick | Cannot drive anything that must be watched in real time |
| 2. Paced, at the speed it was recorded | Needed to watch the overlay on a recording | Slow. Nothing needs it yet |

**Choice: option 1.** Option 2 is added when the overlay needs it.

## Question 4: what live sound and a replay have in common

One thing: each calls a function with a block and the time it arrived. That function's shape is the whole interface (`OnBlock` in the code). Capture, the recorder and any test all accept it, so nothing after the source can tell which it is listening to.

## Consequences

- **A rule for every later stage: decide by frame number, never by the clock,** and be driven one block at a time in a replay. A stage that reads the ring at its own pace from its own thread would not replay identically. [Measured so far](../results/phase-1-replay.md) with capture alone.
- **Size: 384 KB for each second of each stream, about 1.4 GB an hour,** uncompressed. With the game-only stream as well, twice that.
- **The writer's queue has no limit.** A stalled disk fills memory at 384 KB a second.
- **Recordings hold whatever the PC was playing,** game audio included. They stay out of the repository, where `*.sbrec` is ignored, and out of OneDrive.

## Added on 2 January 2027: two streams

The game-only stream ([decision 0012](0012-game-only-stream.md)) arrives on a thread of its own. Three things follow, and the file is now version 2:

- **Each block in the file says which stream it belongs to.**
- **Blocks of both streams are in one file, in one order.** Two files would each be right and would still lose the order between them, and later stages compare the two streams.
- **Only one block is handled at a time, and it is written to the recording first.** One lock does this. It is held for about 40 microseconds a block, [as measured](../results/phase-1-replay.md). The other ways were a queue feeding a third thread, which adds a hand-over to every block, and no lock, which lets the order handled differ from the order recorded.

## What would change it

- Recordings too large to keep: then lossless compression, such as FLAC, with the arrival times beside it.
- A need to listen to a recording: then a small exporter to WAV.
