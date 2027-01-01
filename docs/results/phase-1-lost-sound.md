# Does capture notice lost sound?

- **Date:** 1 January 2027
- **Commit:** `e43174b`
- **Hardware:** Ryzen 5 7600 (6 cores), 32 GB RAM, Windows 11 build 26300. Background load was not recorded.
- **Output:** DELL S2721QS over NVIDIA High Definition Audio, 2 channels, 48 kHz
- **Used by:** [decision 0009](../decisions/0009-whole-pc-capture.md)

## Answer

Yes. Every real loss was reported, with totals that were 6 to 8 ms out (1 to 2 ms for each gap), and nothing was reported when nothing was lost.

## Measurements

Real capture of the whole PC for 7 seconds, with a load for the middle 4 seconds. One run for each row.

| Load | Truly lost, ms | Capture reported, ms | Gaps reported | Frame numbers off by, ms |
|---|---|---|---|---|
| Nothing | 0 | 0 | 0 | 0 |
| Slowest model, back to back | 0 | 0 | 0 | 0 |
| One plain Python loop that never pauses | 0 | 0 | 0 | 0 |
| Three such loops | 252 | 260 | 8 | +8 |
| Capture held up for 300 ms, three times | 864 | 870 | 3 | +6 |
| The same again | 864 | 870 | 3 | +6 |

- **The slowest model** is EfficientAT mn10 with its input repeated to 10 seconds, run about 43 times a second.
- **Why the small differences?** Sound is not lost in whole blocks: each hold-up of 300 ms lost 288 ms. The ring can only hold whole blocks of silence, so every gap is rounded to the nearest 10 ms. Each gap can therefore be up to 5 ms out, and the errors add up.
- **A hold-up of 300 ms lost 288 ms each time,** which suggests that the library keeps only about 12 ms of sound waiting.
- **One greedy loop lost nothing here.** In the [earlier comparison](phase-1-ring-buffer.md) the same load lost sound in 2 runs of 4.

## Method

A second recorder runs in its own idle process and captures the same sound. Capture's first and last blocks are found in that recording. Whatever lies between them there, beyond what capture received, was lost.

```powershell
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
& $py -m pip install --no-deps -e .
& $py spikes/capture_loss.py "$env:LOCALAPPDATA\soundbearing-spikes\06"
```

The tests were also checked: ten bugs were planted in a copy of the code, one at a time, and the tests caught all ten.

## Limitations

- **One run for each load,** of 7 seconds, without Skyrim.
- **The idle recorder is trusted** to lose nothing itself.
- **When a loss was reported was not measured,** only how much. By design it is found 0.5 to 1 second after it happens.
- **At this commit a real silence was also reported as a gap.** The [silent stream](phase-1-silent-stream.md), built next, removes that.
