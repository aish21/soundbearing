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

## Method

```powershell
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
& $py -m pip install --no-deps -e .
& $py spikes/replay_check.py
```

Run 1 was made just before a change to how one line is printed; run 2 is from exactly this commit. The script writes under `%LOCALAPPDATA%`, outside OneDrive, and deletes its recordings afterwards.

The tests cover the same ground. One, marked `local`, records 3 seconds of live sound with a real loss and replays it. Fifteen bugs were planted in a copy of the code, one at a time, and the tests caught all fifteen.

## Limitations

- **Capture is the only stage so far.** The result must be shown again as each stage is added. A stage that decides anything by the clock, or reads the ring at its own pace from its own thread, would not replay identically.
- **30 seconds, without Skyrim.**
- **A replay is not paced.** It arrives as fast as the disk allows, which suits tests. Nothing yet replays in real time.
