# Keeping the stream running in silence

- **Date:** 1 January 2027
- **Commit:** `2552e1d`
- **Hardware:** Ryzen 5 7600 (6 cores), 32 GB RAM, Windows 11 build 26300. Background load was not recorded.
- **Output:** DELL S2721QS over NVIDIA High Definition Audio, 2 channels, 48 kHz
- **Used by:** decisions [0008](../decisions/0008-ring-buffer.md) and [0009](../decisions/0009-whole-pc-capture.md)

## Answer

Playing silence keeps Windows sending blocks. With the finished capture, 20 seconds of silence gave 20.00 seconds of frames in each of two runs (20.00 and 20.01 seconds by the clock), and no reported gap.

## Three ways to play silence

Nothing else was playing. 8 seconds for each row, and the whole table was run twice.

| Silent stream | Seconds of frames in 8.00 | Longest gap between blocks, ms, in each run | CPU ms per second, run 1 | Run 2 |
|---|---|---|---|---|
| None | 0.00 | | 2.0 | 3.9 |
| Zeros handed over every 10 ms | 8.00 | 12.7, 12.8 | 5.9 | 13.7 |
| Zeros handed over every 100 ms | 8.00 | 13.0, 13.0 | 3.9 | 5.9 |
| Opened, and never written to | 8.00 | 12.9, 12.6 | 13.7 | 7.8 |

- **All three work.** The loudest sample recorded was 0.0000 in every row, so the silence adds nothing to the sound.
- **The CPU figures are too coarse to rank them.** Windows counts CPU time in steps of about 16 ms, which is 2 ms per second here, and the two runs disagree. Every figure includes capture itself, and all are below 1.4% of one core.
- **Chosen: every 100 ms.** It wakes Python 10 times a second instead of 100, and it was the lowest of the three in both runs.

## Method

```powershell
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
& $py spikes/silent_stream.py
& $py spikes/silent_stream.py package
```

The script first lists any other program that is playing. If there is one, the stream never stops and the test proves nothing. Both times it found none.

Two tests marked `local` cover the same ground: one captures a silence, a faint hiss and a silence, and one captures silence alone. In both, the count of frames must match the clock to within 0.15 seconds, with no gap. They passed three times in a row.

## Limitations

- **Seconds, not hours,** and one output device.
- **Whether the silent stream keeps the audio device or the PC awake** was not checked.
- **Another program playing would hide a failure** of the silent stream, in these tests and in use.
