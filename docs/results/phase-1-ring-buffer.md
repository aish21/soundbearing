# Sharing captured sound between threads

- **Date:** 1 January 2027
- **Commit:** `cb99273`
- **Hardware:** Ryzen 5 7600 (6 cores), 32 GB RAM, Windows 11 build 26300. CPU 13 to 26% busy before the tests.
- **Output:** DELL S2721QS over NVIDIA High Definition Audio, 2 channels, 48 kHz
- **Used by:** [decision 0008](../decisions/0008-ring-buffer.md)

## Answer

- **Capture keeps up while the slowest model runs in the same program.** 12 runs of 5 seconds, and not one frame differed from a second recorder.
- **Plain Python work that never pauses makes capture lose sound,** whichever design is used. A ring of whole blocks loses far less than the others.
- **The capture library did not report the loss.** SoundBearing must detect it for itself.
- **Playing silence keeps the stream running,** so frame numbers match the clock.

## Designs compared

| Name in the script | How it works |
|---|---|
| `NoProtection` | One array, overwritten in place |
| `CheckTotal` | As above. The reader checks the count of finished frames again after copying |
| `CheckReserved` | As above, but the writer announces each block before writing it |
| `LockedSamples` | One array. A lock is held while sound is copied in or out |
| `LockedBlocks` | A ring of whole blocks that are never altered. A lock is held only to put in or pick up references to them |

## Can a reader get mixed-up sound?

A writer runs flat out while a reader asks for the oldest sound, the part about to be overwritten. Each sample holds its own frame number, so any mix-up shows. 2.5 seconds per design.

| Design | Reads | Refused as too late | Wrong sound returned |
|---|---|---|---|
| NoProtection | 3,355 | 0 | **1,597** |
| CheckTotal | 3,096 | 297 | **1,184** |
| CheckReserved | 11,947 | 10,200 | 0 |
| LockedSamples | 4,110 | 1,182 | 0 |
| LockedBlocks | 4,108 | 0 | 0 |

`CheckTotal` looks correct and is not: it misses a block that is half written. Real capture writes far more slowly, so the fault would be rare there, and hard to find.

## Does capture lose sound?

Real capture of the whole PC in 10 ms blocks, with one reader taking the newest 50 ms every 5 ms and another taking the last second and working on it. Runs of 5 seconds.

| Work in the second reader | Design | Runs | Runs with any loss | Seconds captured of 5 | Longest gap ms |
|---|---|---|---|---|---|
| None | each of the three | 1 each | 0 | 5.00 | 12.9 |
| Slowest model, back to back | CheckReserved | 4 | 0 | 5.00 | 13.1 |
| | LockedSamples | 4 | 0 | 5.00 to 5.01 | 13.0 |
| | LockedBlocks | 4 | 0 | 5.00 to 5.01 | 13.0 |
| Plain Python loop that never pauses | CheckReserved | 4 | 4 | 3.84 to 4.08 | 76.3 |
| | LockedSamples | 4 | 4 | 3.42 to 3.66 | 68.3 |
| | LockedBlocks | 4 | 2 | 4.98 to 5.00 | 31.7 |

The slowest model is EfficientAT mn10 with its input repeated to 10 seconds. It ran about 33 times a second.

**Why the difference between the model and the loop?** Python lets one thread at a time run Python code. ONNX Runtime lets go of that permission while it calculates; a plain loop holds it until it is made to give way. Why the two designs with one array lose so much more than the ring of blocks was not confirmed.

**Time to store one block:** median 9 to 20 microseconds in every run, against 10,000 between blocks. Under the plain loop, `LockedSamples` sometimes took 20 to 33 ms, because capture was waiting for a reader that held the lock.

## Does the frame count match the clock?

A faint hiss for 2 seconds, a pause, then the hiss again, with nothing else playing. Run twice, with the same result to within 0.2 seconds.

| Our own silent stream | Seconds by the clock | Seconds of frames | Longest gap between blocks |
|---|---|---|---|
| Off | 11.57 | 4.45 | 7.1 s |
| On | 13.77 | 13.77 | 13 ms |

The silent stream contains only zeros, so it adds nothing to the sound: 976 of the 1,378 blocks recorded with it on were entirely zero.

## Method

A second recorder runs in its own idle process and captures the same sound. The two recordings must match sample for sample, so the test works whatever is playing. As a control, one frame was removed from a good recording, and the comparison noticed every time.

```powershell
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
$models = "$env:LOCALAPPDATA\soundbearing-spikes\06"
& $py spikes/ring_buffer.py tear
& $py spikes/ring_buffer.py silence
& $py spikes/ring_buffer.py load $models
& $py spikes/ring_buffer.py load $models model
& $py spikes/ring_buffer.py load $models greedy
```

Only the `model` command was run from exactly this commit. `silence` was added afterwards. The others were run shortly before; later edits changed the printed table, the order and number of runs, and the layout of the code, not what is measured.

## Limitations

- **Short runs, without Skyrim.** Hours of play may show more.
- **The silent stream was tested for seconds, not hours,** on one output device. Whether it stops the device from sleeping was not checked.
- **One stream.** The game-only stream uses another library, and was not tested here.
- **The plain loop is a worst case.** No planned part works that way, but a slow piece of ordinary Python would behave like a milder version of it.
- **The lateness columns are not used** for runs that lost sound: they assume that nothing is missing.
