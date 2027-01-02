# Does a recording replay with exactly the output of the live run?

- **Date:** 1 January 2027
- **Commit:** `30a8406`
- **Hardware:** Ryzen 5 7600 (6 cores), 32 GB RAM, Windows 11 build 26300, NVMe SSD. Background load was not recorded.
- **Output:** DELL S2721QS over NVIDIA High Definition Audio, 2 channels, 48 kHz
- **Used by:** [decision 0011](../decisions/0011-recording-and-replay.md)

## Answer

Yes, for the pipeline as it stands, which is capture alone. A live session of 30 seconds, in which sound was really lost three times, was replayed twice. Both replays gave the same sound, frame for frame, and the same events.

## Measurements

A faint hiss was played while capture ran for 30 seconds. Capture was held up for 300 ms three times, to lose real sound. The whole check was run twice.

| | Run 1 | Run 2 |
|---|---|---|
| Sound in the live run, seconds | 30.00 | 30.01 |
| Gaps reported in the live run, ms | 290, 290, 290 | 290, 290, 290 |
| Size of the recording, MB | 11.2 | 11.2 |
| Replay 1: same sound and events? | Yes | Yes |
| Replay 2: same sound and events? | Yes | Yes |
| Time to replay, seconds | 0.03, 0.03 | 0.029, 0.024 |
| Control: one bit of the recording changed. Same sound? | No | No |
| Time in the capture thread for each block, microseconds: median, 99th percentile, worst | 47, 92, 257 | 45, 94, 268 |

- **"Same sound"** means that a stand-in for the later stages read every frame from the ring in order, silence for lost sound included, and the fingerprint (SHA-256) of all of it matched. **"Same events"** means the same kind, frame and details. The `clock` field is not compared ([decision 0010](../decisions/0010-event-log.md)).
- **A replay runs about 1,000 times faster than real time,** so an hour of play would replay in a few seconds.
- **The time in the capture thread** covers recording, capture and that stand-in, which reads and fingerprints every frame. It is about half of one per cent of the 10 ms between blocks.
- **The recording is smaller than 30 seconds of sound** (11.5 MB) because the lost sound is not in it. Replay puts the silence back in the same places.

## With both streams

- **Date:** 2 January 2027
- **Commit:** `6bc5e98`

The whole PC and the game now arrive on two threads, and go through one [pipeline](../../src/soundbearing/pipeline.py) that takes a block at a time ([decision 0012](../decisions/0012-game-only-stream.md)). A helper program played a faint hiss as the game for 30 seconds. The whole-PC thread was held up for 300 ms twice, and the game's thread once. The whole check was run twice.

| | Run 1 | Run 2 |
|---|---|---|
| Sound in the live run, seconds: whole PC, game | 30.01, 30.00 | 30.01, 30.00 |
| Gaps reported, ms: whole PC | 290, 290 | 290, 290 |
| Gaps reported, ms: game | 270 | 270 |
| Size of the recording, MB | 22.8 | 22.8 |
| Replay 1: same sound and events, in both streams? | Yes | Yes |
| Replay 2: same sound and events, in both streams? | Yes | Yes |
| Time to replay, seconds | 0.062, 0.057 | 0.055, 0.056 |
| Control: one bit of the recording changed. Same sound? | No | No |
| From a block arriving to its being handled, microseconds, whole PC: median, 99th percentile, worst | 40, 102, 490 | 45, 112, 288 |
| The same, for the game | 39, 86, 307 | 41, 104, 3,874 |

- **The last two rows include any wait for the other stream,** since only one block is handled at a time. The worst case, 3.9 ms, is well inside what either source tolerates: about 10 ms for the whole PC and [35 ms for the game](phase-1-game-stream.md).
- **Two streams double the recording:** about 2.7 GB an hour.
- **A replay still runs about 500 times faster than real time.**

The tests cover the same ground: one, marked `local`, runs both sources with a real loss and replays the recording. Eleven bugs were planted in a copy of the recording and pipeline code, one at a time, and the tests caught all eleven, including the removal of the lock.

## With the streams lined up

- **Date:** 2 January 2027
- **Commit:** `3859478`

The pipeline now [lines the two streams up](phase-1-lining-up.md) as it goes, and says so in events. Both replays gave identical sound and events again, in two runs, and the events include the four times the streams were lined up in each. The table is on that page.

## Method

```powershell
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
& $py -m pip install --no-deps -e .
& $py spikes/replay_check.py
```

For the first table, run 1 was made just before a change to how one line is printed; run 2 is from exactly that commit. The script now runs both streams, and gives the second table. The script writes under `%LOCALAPPDATA%`, outside OneDrive, and deletes its recordings afterwards.

For one stream, the tests cover the same ground. One, marked `local`, records 3 seconds of live sound with a real loss and replays it. Fifteen bugs were planted in a copy of the code, one at a time, and the tests caught all fifteen.

## Limitations

- **Capture and lining up are the only stages so far.** The result must be shown again as each stage is added. A stage that decides anything by the clock, or reads the ring at its own pace from its own thread, would not replay identically.
- **30 seconds, without Skyrim.**
- **A replay is not paced.** It arrives as fast as the disk allows, which suits tests. Nothing yet replays in real time.
