# 0010: The event log

- **Date:** 1 January 2027
- **Status:** Accepted. Built in Phase 1.

## Context

Every stage records what it noticed. The record has three uses: measuring how long each stage took, checking that a replayed recording gives the same results as the live run, and explaining problems such as lost sound.

Capture sends events too, and capture must never wait.

## Question 1: what an event contains

| Option | For | Against |
|---|---|---|
| 1. One timestamp | Simple | Cannot serve both uses: a replay happens at a different time |
| 2. Two times: where in the sound, and when the tool knew | Latency is the difference. A replay is right if everything but the second matches | Two fields to explain |

**Choice: option 2.**

| Field | Meaning | The same on replay? |
|---|---|---|
| `kind` | What happened | Yes |
| `frame` | Where in the sound it happened | Yes |
| `clock` | When the tool knew, in seconds | No |
| `data` | Details, which depend on the kind | Yes |

Kinds so far:

| Kind | `frame` | `data` |
|---|---|---|
| `header` | 0 | Format version, sample rate, block length, channels, and the date and time |
| `gap` | First frame of the silence that replaced lost sound | `frames`: how much was lost. `stream`: `pc` or `game` |
| `lined_up` | The game-only stream's frame where the matched piece ended ([decision 0012](0012-game-only-stream.md)) | `offset`: add it to a game-only frame number for the whole PC's frame number of the same sound. `score` and `next_best`: how well that place fits, and the best of any other. `stream`: `game` |

## Question 2: the file format

| Option | For | Against |
|---|---|---|
| 1. JSON Lines: one event to a line, as text | Readable in any editor. Two logs compare line by line. No new dependency. A crash cannot damage earlier lines | Larger than binary |
| 2. SQLite | Can be queried | More machinery than a few events a second needs |
| 3. A binary format | Smallest | Unreadable without a tool, and a new dependency |

**Choice: option 1.** Events are small and few, so size does not matter.

## Question 3: how events reach the disk

| Option | For | Against |
|---|---|---|
| 1. The stage writes to the file | No extra thread | The stage waits for the disk: up to 6 ms [measured](../results/phase-1-event-log.md), on a quiet disk |
| 2. The stage hands the event to a queue, and one thread writes | The stage never waits for the disk: 2.4 microseconds, 0.6 ms at worst | One more thread. A crash loses events still waiting |
| 3. Keep events in memory and write at the end | Fastest | A crash loses everything |

**Choice: option 2.** The stage turns the event into a line of text before handing it over, so a value that cannot be written fails in the stage that sent it, not silently in the writer.

## Consequences

- **The file is flushed whenever the queue empties,** so a crash loses only events that were still waiting.
- **The queue has no limit.** Events are small and rare, so a stalled disk fills memory very slowly. This is unlike the ring buffer, where sound arrives whether or not anyone is ready.
- **If writing fails, for example on a full disk, the writer stops and nothing reports it.** To be handled with the other failure cases.
- **The first line is a header** with a format version, so that an old log can still be read after the format changes.
- **The caller chooses where the file goes.** Logs contain no audio, but belong outside the repository and OneDrive.

## What would change it

- Events becoming frequent enough for size or speed to matter: then a binary format.
- A need to search across many sessions: then SQLite, filled from these files.
