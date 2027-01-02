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
| `timed` | How many frames had arrived when it was sent | `frame_zero`: when the stream's frame 0 arrived, in seconds on the same clock as `clock`. `stream`: `pc` or `game`. See the addition below |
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

## Addition, 2 January 2027: reading latency from the log

Question 1 says that latency is the difference between an event's two times. But `frame` is a count of frames and `clock` is in seconds, and nothing in the log said when a frame arrived. So the difference could not be taken.

### Question 4: where latency is measured

| Option | For | Against |
|---|---|---|
| 1. In test scripts only | Nothing is added to the tool | No figures in ordinary use. Every new stage needs a new script |
| 2. The log says when each stream's frame 0 arrived | Any event's delay follows from the log alone. Capture already knows the figure | Covers only the time after a sound reaches the tool |
| 3. The tool plays a faint known sound and times it | Measures everything, on the player's own PC | The most code. It makes a sound. It belongs with the checks made at set-up |

**Choice: option 2,** by the owner. Option 1 stays for the part before a sound reaches the tool (`spikes/capture_latency.py`), and option 3 is left for the set-up checks.

### How it works

Capture keeps `frame_zero` to notice lost sound ([decision 0009](0009-whole-pc-capture.md)): when its stream's frame 0 arrived, going by the least late block of the last half second. It now says so:

```json
{"kind": "timed", "frame": 24480, "clock": 100.513, "data": {"stream": "pc", "frame_zero": 100.0}}
```

Frame *n* arrived *n* / rate seconds after frame 0. So for any event about that stream:

> delay = `clock` - (`frame_zero` + `frame` / rate)

**An example.** Frame 0 arrived at 100.000 s, and the rate is 48,000. An event about frame 96,000 was sent at 102.013 s. Frame 96,000 arrived at 100 + 96,000 / 48,000 = 102.000 s, so the event came 13 ms after its sound.

`python -m soundbearing.latency LOG` prints the count, median, 95th and 99th percentiles and the worst, for each kind of event and stream. Each event uses the latest `frame_zero` its stream gave before it.

### Question 5: how often the time is given

| Option | For | Against |
|---|---|---|
| 1. Once, at the start | One line | The two clocks drift apart. After lost sound, frame numbers are right only to the nearest block, so every later delay would be up to 5 ms out |
| 2. At the end of every half-second check that found no loss | No new timer and no new threshold: the check has just worked the figure out. A correction after lost sound is in the log within a second | Four lines a second |
| 3. Only when the figure has moved by more than some amount | The fewest lines | A threshold to choose and defend, and an error as large as the threshold |

**Choice: option 2,** for its simplicity and not for accuracy. Frame 0 [moved by 16 to 29 microseconds](../results/phase-1-capture-latency.md#delays-read-from-the-log) between one reading and the next, so giving it every ten seconds would be as accurate. The cost is 470 bytes a second, or 1.7 MB an hour.

### The rule for `clock`

- **A stage that works something out reads the clock when it sends the event.** `lined_up` used to carry the arrival time of its block, which hid the 3 ms that matching takes. It now reads the clock after the match.
- **Capture never reads a clock.** `gap` and `timed` carry the arrival time of the block that showed them. Capture is handed arrival times, live or replayed, and must do the same with both. Live, that is earlier than the truth by the time a block waits for its turn: under 0.1 ms at the 99th percentile, and at worst the 3 to 4 ms that a match takes.
- **Reading the clock to stamp an event is not deciding by it.** The rule of [decision 0011](0011-recording-and-replay.md) stands: decide by frame number.

### Consequences

- **The delay runs from the moment a frame reaches the tool.** The time before that is measured by script: about 7 ms for the whole PC, and 40 to 50 ms for the game alone, different on each start. Add it for the delay since the sound was due to be played.
- **A frame waits for its block.** Sound arrives 10 ms at a time, so the first frame of a block is already 10 ms old when the tool first sees it, and the last is new. The delay counts that wait.
- **It is good to about half a millisecond.** Checked against a known sound: 0.35 to 0.59 ms between the highest and lowest of 2,000 blocks.
- **Only the log of a live session gives true delays.** A replay delivers sound as fast as it can. Its `timed` events are the same as the live run's, and a stage that reads the clock is reading a different day's.
- **For half a second after lost sound, delays can be up to 5 ms out,** until the next `timed`.
- **A `gap` has no latency.** The figure for it is how far the stream had fallen behind, which is about the length lost.

### What would change it

- The size of the log mattering: then give the time less often. Accuracy would not suffer.
- A need to know the part before arrival on a player's own PC: then option 3.
