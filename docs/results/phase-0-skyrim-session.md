# Phase 0 items 1, 3, 5 and 6: measurements inside Skyrim

- **Date:** 1 January 2027
- **Issues:** [#1](https://github.com/aish21/soundbearing/issues/1), [#3](https://github.com/aish21/soundbearing/issues/3), [#5](https://github.com/aish21/soundbearing/issues/5), [#6](https://github.com/aish21/soundbearing/issues/6)
- **Commit:** `8a738cc`
- **Hardware:** Ryzen 5 7600 (6 cores), 32 GB RAM, GTX 1660 SUPER, Windows 11. Another program kept the CPU about 69% busy.
- **Game:** Skyrim Special Edition 1.7.104, borderless window, 3840×2160, vertical sync on
- **Output:** DELL S2721QS, **2 channels**, 48 kHz

## Answers

| Question | Answer |
|---|---|
| Does the output contain direction cues? | Left and right: yes, very clearly. **Ahead and behind: no** |
| Does the overlay work over the game? | Yes: visible, click-through, and the game keeps focus. No frame-rate cost was detected, but the test was noisy |
| Can a sound be played at a set position and time? | Position: yes, from the game's console, without a mod. Time: only to within about 40 ms |
| Do the models run fast enough during play? | Yes: 38 ms or less at the 95th percentile |

## Direction

One steam jet, a steady hiss, 350 units away in an otherwise silent room. The character turns to exact headings. 0° means the sound is ahead, 90° means it is on the right.

| Sound is at | Right minus left dB | Sound is at | Right minus left dB |
|---|---|---|---|
| **0° (ahead)** | **0.0** | 105° | 8.8 |
| 15° | 5.2 | 120° | 6.6 |
| 30° | 10.8 | 135° | 4.3 |
| 45° | 73, far side silent | 150° | 2.4 |
| 60° | 19.0 | 165° | 1.1 |
| 75° | 14.0 | **180° (behind)** | **0.0** |
| 90° | 11.0 | | |

The left side mirrors these values to within 0.5 dB. Eight of the angles were measured four times, over two separate starts of the game, and agreed to within 0.1 dB, except at 45°, where one channel is silent and the figure only reflects the floor used in the calculation.

- **No time difference:** 0.00 ms at every angle where both channels carry sound.
- **No change of tone:** the same spectrum at every angle, so nothing is muffled when it is behind.
- **No change of total loudness** beyond about 1 dB.

Skyrim places a sound by turning two volume levels up and down, and nothing else. Two consequences follow:

1. **Ahead and behind are identical.** No algorithm can separate them from this output. A hearing player with the same stereo output is given no cue either.
2. **The side is certain, but the exact angle is not.** The difference rises to 45° and falls again, so 11 dB means either 30° or 90°.

## Overlay

| Check | Result |
|---|---|
| Visible on screen over the game | Yes |
| Clicks pass through | Yes |
| The game keeps focus | Yes |

Three rounds of 10 seconds per condition, in rotating order. Text changed four times a second, and the model ran ten times a second.

| Condition | Frames a second, each round | Frame ms p50 | p95 | p99 | GPU % |
|---|---|---|---|---|---|
| Nothing | 44.1, 44.6, 43.7 | 16.8 | 33.5 | 33.6 | 63 |
| Overlay | 47.0, 46.5, 46.4 | 16.7 | 33.4 | 33.6 | 65 |
| Overlay and the slowest model | 43.9, 43.6, 43.2 | 16.9 | 33.5 | 33.7 | 62 |

The overlay cannot really make the game faster, so unexplained differences of 2 to 3 frames a second exist in this test. **A cost smaller than that would not have been seen.** The game kept its direct path to the screen ("Independent Flip") in every condition.

## Two capture streams

The game-only stream arrived 38, 40, 41 and 41 ms after the whole-PC stream, steady to about 1 ms within each run. That agrees with the 33 to 47 ms [measured without the game](phase-0-capture.md), so [decision 0005](../decisions/0005-capture-the-pc-and-the-game.md) stands.

## Triggering a sound

The console places a short sound while the game is paused, and a key press resumes it. Twenty triggers over two starts were heard **226 to 305 ms** after the key press. A control without a sound recorded nothing.

The position and the identity of a sound are therefore exact, but the key press is not good enough to time a 50 ms target. The recording is: in a silent room, its first non-zero sample marks the start.

## Model speed with the game running

One thread, 200 runs per model, back to back.

| Model | Median ms | p95 ms | Max ms | p95 without the game |
|---|---|---|---|---|
| YAMNet (0.975 s window) | 1.5 | 1.8 | 2.3 | 1.6 |
| PANNs MobileNetV2 | 6.0 | 6.7 | 7.7 | 5.6 |
| EfficientAT mn04, 1 s | 2.8 | 3.4 | 4.2 | 2.7 |
| EfficientAT mn10, 1 s | 4.9 | 5.6 | 6.2 | 4.5 |
| EfficientAT mn04, repeated to 10 s | 22.7 | 24.4 | 25.8 | 20.1 |
| EfficientAT mn10, repeated to 10 s | 35.8 | 38.2 | 39.2 | 31.9 |

Each used at most 1.00 cores. The background load differed between the two sets, so the increase is not caused by Skyrim alone.

## Method

The script, its safety rules and the commands are in the [session guide](../../spikes/skyrim_session/README.md). The set-up, overlay, eight directions, delay and trigger tests were run from a cold start at the commit above. The 15° curve, frame rate and model speed were run shortly before, with the same test code.

## Limitations

- **Two channels only.** Virtual surround was [tested later the same day](phase-0-virtual-surround.md). A real surround output was not.
- **One sound, one room, one distance,** first-person view. Sounds the game plays as stereo may behave differently. Echo and overlapping sounds will blur these clean values in real play.
- **The PC was busy,** and without any overlay the game already missed about a quarter of its 60 frames a second. The frame-rate test should be repeated on a quiet PC.
- **The character stood still.** Busy scenes may slow the models more.
