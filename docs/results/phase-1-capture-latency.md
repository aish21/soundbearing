# Capture latency of the finished pipeline

- **Date:** 2 January 2027
- **Commit:** `f24c720`
- **Hardware:** Ryzen 5 7600 (6 cores), 32 GB RAM, Windows 11 build 26300
- **Output:** DELL S2721QS over NVIDIA High Definition Audio, 2 channels, 48 kHz. Windows Sonic was off, and no other program was playing.
- **Follows:** [capturing the PC's audio](phase-0-capture.md) in Phase 0, which measured a bare listener. This measures the pipeline as built: both sources, the recorder, the event log and [lining up](phase-1-lining-up.md).

## Answers

1. **The whole PC's sound reaches the pipeline 20 ms after it is played:** a median of 19.6 to 19.8 ms, and 23.6 to 23.9 ms at the 99th percentile.
2. **The game-only stream takes 51 to 56 ms,** and a different time on each start: medians of 52.3, 55.7 and 50.8 ms.
3. **The pipeline adds almost nothing of its own:** under 0.1 ms at the 99th percentile. Its worst was 3.1 ms, when a block waited for the streams to be lined up.
4. **It used 1.9% of one processor core,** for capture, recording, the event log and lining up together.
5. **Nothing was lost** in three starts of 20 seconds.
6. **An earlier figure was too high.** The game-only stream's delay was published as 58 to 68 ms. Measured properly it is about 50 to 58 ms. No decision rested on the difference: see [failure 0003](../failures/0003-delay-counted-from-the-wrong-moment.md).

## What is measured

A helper program plays a faint hiss as the game, and notes the moment it hands each block of 10 ms to Windows. The hiss is random noise, which never repeats, so every block the pipeline receives can be traced to the samples it holds.

The delay of a block is measured on its oldest sample, which has waited longest. It runs from the moment that sample was due to be played, which is the hand-over of the helper's block plus the sample's place in that block, to the moment the pipeline was given the block. It includes the queue in which Windows holds sound that is waiting to be played.

## Results

Three starts of 20 seconds, 2,000 blocks of each stream in each. Milliseconds: median, 95th percentile, 99th percentile, worst.

| Start | Stream | From due to be played, to arriving | To handled by the pipeline | The pipeline's own part |
|---|---|---|---|---|
| 1 | Whole PC | 19.6, 22.4, 23.6, 24.8 | 19.7, 22.4, 23.6, 24.9 | 0.0, 0.0, 0.1, 0.1 |
| 1 | Game only | 52.3, 54.9, 55.4, 55.8 | 52.3, 55.0, 55.4, 56.8 | 0.0, 0.0, 0.0, 3.1 |
| 2 | Whole PC | 19.6, 22.8, 23.9, 24.8 | 19.7, 22.8, 23.9, 24.8 | 0.0, 0.0, 0.1, 0.3 |
| 2 | Game only | 55.7, 58.3, 58.8, 59.6 | 55.8, 58.3, 58.8, 59.7 | 0.0, 0.0, 0.1, 3.1 |
| 3 | Whole PC | 19.8, 22.8, 23.7, 24.7 | 19.8, 22.8, 23.8, 24.8 | 0.0, 0.0, 0.0, 0.2 |
| 3 | Game only | 50.8, 53.3, 53.8, 55.4 | 50.8, 53.3, 53.8, 55.4 | 0.0, 0.0, 0.1, 2.8 |

- **"Handled" means** the block has been written to the recording and to its ring, and the streams have been lined up if that was due. A later stage can read it from then on.
- **The spread of about 3 ms within a stream** has two causes, told apart [below](#delays-read-from-the-log). Blocks arrive up to 3.6 ms late, and the helper hands its sound over unevenly.
- **The worst case for the game, about 3 ms, is a match.** It was made twice in each start, in the turn of one of the game's blocks. The whole PC's blocks waited at most 0.3 ms.
- **The game-only stream ran 31 to 36 ms behind the whole PC,** which agrees with what lining up reports by a different method: 31 to 41 ms.
- **Against the targets:** the indicator has 50 ms from sound to screen ([design](../design.md#latency)). Capture of the whole PC takes 24 ms of it at the 99th percentile, and leaves 26 ms for noticing the sound, finding its direction and drawing it. The game-only stream is too late for the indicator, as [decision 0005](../decisions/0005-capture-the-pc-and-the-game.md) expected, and is used for the label, which has 300 ms.

## Delays read from the log

- **Commit:** `5d8117c`, later on the same day. Windows Sonic off, and no other program playing.

The pipeline now says in its log when each stream's frame 0 arrived, twice a second ([decision 0010](../decisions/0010-event-log.md#addition-2-january-2027-reading-latency-from-the-log)). From that, `python -m soundbearing.latency LOG` works out how long after its sound arrived each event was sent. The script was run again to check those times against the known hiss.

**Where the 18 ms goes.** Medians of three starts, for the oldest frame in each block:

| Part | Whole PC | Game only | Measured by |
|---|---|---|---|
| From due to be played, to reaching the tool | 7.2 to 7.4 ms | 40.9 to 41.6 ms | The known hiss |
| Waiting for its block of 10 ms to fill | 10.0 ms | 10.0 ms | By definition |
| The block held up on its way | 1.0 to 1.1 ms | 0.5 to 0.6 ms | The log |
| The pipeline's own part | under 0.1 ms | under 0.1 ms | The log |
| **From due to be played, to handled** | **18.3 to 18.4 ms** | **51.5 to 52.1 ms** | The known hiss |

The parts add up to the whole, which was measured on its own.

**Is the time in the log right?** If it is, the first row should be the same for every block of a start.

| | Whole PC | Game only |
|---|---|---|
| Highest less lowest of 2,000 blocks, against the helper's hand-overs as noted | 6.06 to 6.56 ms | 6.19 to 6.58 ms |
| The same, with the helper's own unevenness taken out | 0.35 to 0.40 ms | 0.47 to 0.59 ms |
| Frame 0 moved between one reading and the next: median | 16 to 29 microseconds | 17 to 28 microseconds |
| The same: worst | 122 to 166 microseconds | 119 to 250 microseconds |
| Frame 0 moved from the first reading to the last, 19 seconds later | 112 to 214 microseconds | 4 to 19 microseconds |

- **The 6 ms was the helper's,** not the log's. The helper notes when Python was asked for each block, which is a little late by a different amount each time. The sound is played on the sound hardware's even clock. Taking the least late hand-over of each half second leaves 0.35 to 0.59 ms.
- **So a delay read from the log is good to about half a millisecond.**
- **The percentiles in the first table include the helper's unevenness,** so the true spread is smaller. Blocks of the whole PC's sound were held up by 3.0 ms at the 99th percentile.

**What the log gives.** Milliseconds: median, 95th percentile, 99th percentile, worst.

| What | Whole PC | Game only |
|---|---|---|
| A block held up on its way | 1.1, 2.3, 3.0, 3.6 | 0.6, 1.1, 1.4, 7.4 |
| From a block's oldest frame reaching the tool, to the block handled | 11.1, 12.3, 13.0, 13.7 | 10.6, 11.2, 11.4, 17.4 |
| From the end of a matched piece, to the `lined_up` event (6 matches) | | 73.5 to 74.5 median, 79.8 worst |

Each cell is the worst of the three starts.

- **A match comes about 74 ms after its sound.** It waits until the whole PC's stream is 100 ms past the piece, and the game's stream runs behind that.
- **In one test the figure was 281 ms.** That test holds the game's thread up for 300 ms just as the piece ends. The log showed it.
- **The log grows by 470 bytes a second,** 1.7 MB an hour. The program used 1.6 to 2.8% of one core, against 1.9% before.
- **A replay is still identical,** with these events compared too: `spikes/replay_check.py`, 30 seconds with three forced losses, replayed twice.

The whole PC's median here is 18.3 ms where the table above has 19.6. The helper's blocks fell differently against Windows' own in the two runs: see the limitations.

## The earlier scripts, corrected

The two scripts behind the earlier figures had the same fault, and were run again with it fixed.

| Script | Whole PC, ms | One program alone, ms |
|---|---|---|
| `spikes/02_capture.py`, Phase 0: one start for each of five ways | 17.4 to 18.5 | 51.4 and 53.7, where 64.4 and 65.5 were published |
| `spikes/game_stream.py`: five starts, six ways at once | 19.2 to 19.5 as built, 18.0 to 18.2 asking Windows directly | 49.9 to 57.5, where 58 to 68 was published |

In the second, the delay of each way less how far it ran behind the whole PC now comes to 18.8 to 19.0 ms in every row, which is the whole PC's own delay, as it must be. In the published table it came to 26.0 to 26.5 ms.

## Method

```powershell
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
& $py spikes/capture_latency.py   # the table above: a faint hiss, three starts of 20 seconds
& $py spikes/game_stream.py       # six ways at once: a faint hiss, five starts of 6 seconds
& $py spikes/02_capture.py        # Phase 0's table: a faint hiss, about a minute
```

The first script writes a recording under `%LOCALAPPDATA%`, outside OneDrive, and deletes it afterwards.

## Limitations

- **The helper is not a game.** Its own queue is part of every figure, and a game's will differ. The delay moved by about 1 ms between runs in which the helper's blocks fell differently against Windows' own.
- **One minute in all, with nothing else running.** A game loading a place will hold the processor, and that was not tried here.
- **Capture only.** From a sound to the screen is what matters to a player. That waits for the stages after capture, and will be measured with the [event log](../decisions/0010-event-log.md).
- **A run can be spoiled by another program.** In one, a browser played sound during two starts, and the hiss could not be found in the whole PC's stream in 115 places. The script counts those places, and no run shown here has any.
- **Windows Sonic was off.** An earlier run put it at 50 ms more for the whole PC. That figure was measured with the fault described above, and judged by how far apart the streams ran it is nearer 43 ms. It was not measured again.
