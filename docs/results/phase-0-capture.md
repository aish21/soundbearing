# Phase 0 item 2: capturing the PC's audio

- **Date:** 1 January 2027
- **Issue:** [#2](https://github.com/aish21/soundbearing/issues/2)
- **Commit:** `3fe5cd4`
- **Hardware:** Ryzen 5 7600 (6 cores), 32 GB RAM, Windows 11 build 26300. Another program kept the CPU 66 to 87% busy.
- **Output:** DELL S2721QS over NVIDIA High Definition Audio, 2 channels, 48 kHz

## Answer

Yes to both parts, but not both at full speed.

- **Whole PC:** captured at 48 kHz in 10 ms blocks, about 18 ms after the sound is played, with nothing lost in 60 seconds.
- **One program only:** works, with the other program almost completely absent, but takes about **50 to 65 ms**, depending on the run. That alone uses up the 50 ms target for the direction indicator.

## Correction, 2 January 2027

**The figures for one program alone are about 12 ms too high.** They were counted from the wrong moment: see [failure 0003](../failures/0003-delay-counted-from-the-wrong-moment.md). Run again with the fault fixed, the two ways of hearing one program gave medians of 51.4 and 53.7 ms, where 64.4 and 65.5 are shown below. The whole PC's figures were 17.4 to 18.5 ms again. The answer stands: one program alone still uses up the 50 ms target. The [pipeline as built](phase-1-capture-latency.md) has been measured since.

## Measurements

10 seconds per method. Latency runs from handing a sound to Windows until Python has it, so it includes Windows' own playback queue. It is measured on the oldest sample in each block.

| Method | Median ms | p95 ms | p99 ms | Max ms | Longest gap ms | Sound lost | Contains the other program? |
|---|---|---|---|---|---|---|---|
| PyAudioWPatch, whole PC | 18.5 | 21.1 | 21.9 | 22.6 | 12.9 | None | Yes (0.70) |
| soundcard, whole PC | 18.0 | 20.8 | 21.3 | 24.7 | 12.4 | None | Yes (0.70) |
| cspa, whole PC | 17.5 | 19.9 | 20.0 | 21.3 | 13.3 | None | Yes (0.70) |
| cspa, one program | 65.5 | 68.1 | 68.7 | 68.9 | 11.8 | None | No (0.02) |
| proc-tap, one program | 64.4 | 67.3 | 68.0 | 68.5 | 13.8 | None | No (0.03) |

- **60-second run,** PyAudioWPatch: median 18.5 ms, p99 21.9 ms, max 23.2 ms, nothing lost.
- **Channels:** what was played on the left was found on the left in every run, and matched the right-hand sound at 0.00.
- **The number in brackets** is how closely the recording matches the other program's sound, from 0 to 1. Two equally loud sounds mixed together each score about 0.71.

**Why is one program slower?** Two unrelated implementations agree to within about 1 ms, so the extra delay most likely comes from Windows and not from a library. This was not confirmed from Microsoft's documentation.

**The extra delay changes with every start.** Added later the same day: both streams were recorded together and compared five times with `session.py check`. The one-program stream came 42, 39, 34, 40 and 33 ms after the whole-PC stream. Within each run it stayed steady to about 1 ms. The table above is one start per method, where the gap was about 46 ms. So the gap must be measured each time capture starts; it cannot be a fixed number in the code.

## When nothing is playing

| Method | What arrives |
|---|---|
| PyAudioWPatch, cspa (whole PC) | Nothing at all |
| soundcard (whole PC) | Zeros |
| cspa, proc-tap (one program) | Zeros |

"No data" must therefore be treated as silence, not as a fault.

## What this means for the design

There is a choice to make in Phase 1:

| Option | Indicator speed | Captions voice chat and notifications? |
|---|---|---|
| Whole PC | Fast | Yes |
| Game only | Misses the 50 ms target | No |
| Both: whole PC for the indicator, game only for the label | Fast | An indicator may flash, then be withdrawn |

## How it works

Two helper processes play different random noise, very quietly. Random noise never repeats, so matching a recording against the original shows exactly which sample was heard. That gives the latency of every block, and a jump in the matching position means lost sound.

`python 02_capture.py check` feeds in recordings with known faults. It notices a single lost sample in 240,000, lost and repeated blocks, and swapped channels.

```powershell
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
& $py -m pip install PyAudioWPatch==0.2.12.9 soundcard==0.4.6 capture-system-or-process-audio==1.4.2 proc-tap==1.1.1 numpy==2.5.5 scipy==1.18.1
& $py spikes/02_capture.py
& $py spikes/02_capture.py 60 PyAudioWPatch
& $py spikes/02_capture.py check
& $py spikes/skyrim_session/session.py check
```

The self-check and a warning were added after the measurements. They do not change how anything is measured.

## Libraries

| Library | Licence | First release | Note |
|---|---|---|---|
| PyAudioWPatch | Apache 2.0 | 2022 | Whole PC only |
| soundcard | BSD 3-Clause | | Whole PC only |
| capture-system-or-process-audio (cspa) | MIT or Apache 2.0 | November 2026 | Both modes in one library, but very new. Same author as PyAudioWPatch |
| proc-tap | MIT | November 2025 | One program only |

## Limitations

- **Latency was not measured with Skyrim.** The sounds came from a small test program. The gap between the two streams was later [confirmed with the game](phase-0-skyrim-session.md).
- **One output device, two channels.** Surround output is untested.
- **Short runs.** Hours of play may show faults that 60 seconds does not.
