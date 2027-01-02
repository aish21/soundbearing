# System design

What SoundBearing is, how its parts fit together and how each part is tested. Built so far: the [ring buffer](../src/soundbearing/ring_buffer.py), [whole-PC capture](../src/soundbearing/capture.py), the [game-only source](../src/soundbearing/game_source.py), the [event log](../src/soundbearing/events.py), [recording and replay](../src/soundbearing/recording.py), the [pipeline](../src/soundbearing/pipeline.py) that takes both streams in turn, [lining the two up](../src/soundbearing/line_up.py), [reading delays from the log](../src/soundbearing/latency.py), and [following the game from one output to another](../src/soundbearing/outputs.py). Elsewhere, a linked result means that a check showed something can work. The order of work is in the [roadmap](roadmap.md).

## Principles

1. **Audio only at runtime.** The tool reads the PC's audio output. It never reads game memory, injects code or hooks the game's rendering. This lets it work on games that cannot be modded, and keeps it clear of anti-cheat systems.
2. **Skyrim is the test bed, not the product.** Its console is used only to produce ground truth. Anything specific to a game lives in a sound pack, never in the core.
3. **Parity, not advantage.** Never show more than a hearing player would hear.
4. **Single-player games only.**
5. **CPU only at runtime.**
6. **Honest uncertainty.** A low-confidence sound is shown as "unknown sound, left", never as a wrong label.

## Pipeline

The parts and how data moves between them are drawn in [architecture.md](architecture.md).

Every stage emits timestamped events to a structured log, so latency can be measured per stage and a recording can be replayed with identical results ([decision 0010](decisions/0010-event-log.md)).

| Part | Choice | Status |
|---|---|---|
| Language | Python 3.12 | Decided |
| Capture | WASAPI loopback, 48 kHz, every channel the output device exposes | [Works](results/phase-0-capture.md). Whole PC for the indicator, game only for the label ([decision 0005](decisions/0005-capture-the-pc-and-the-game.md)). PyAudioWPatch for the whole PC ([decision 0009](decisions/0009-whole-pc-capture.md)). Windows asked directly for the game alone, and the two lined up by matching their sound ([decision 0012](decisions/0012-game-only-stream.md)). The whole PC is heard on whichever output the game is playing on ([decision 0013](decisions/0013-output-changes.md)) |
| Direction | Level and time differences between channels, in NumPy. No machine learning | [Skyrim uses level only](results/phase-0-skyrim-session.md), on two channels. A sound that is equal in both is shown as "ahead or behind" ([decision 0006](decisions/0006-direction-on-two-channels.md)) |
| Recognition | Three approaches compared, the best exported to ONNX and run with ONNX Runtime | [Decision 0004](decisions/0004-compare-three-classifiers.md) |
| Training | PyTorch on a GTX 1660 SUPER (6 GB) | Decided |
| Ranking | Rules in a YAML file in the sound pack | Decided |
| Overlay | Transparent, click-through PySide6 window over a borderless game | [Works over Skyrim](results/phase-0-skyrim-session.md) |
| Vibration | XInput | Library chosen in Phase 5 |

Nothing is rewritten in a compiled language unless profiling shows that Python misses the latency targets. Then only the path from capture to label moves, to Rust, with measurements before and after.

## Latency

| Stage | What appears | Target, 95th percentile |
|---|---|---|
| 1. Indicator | "Sound, left" | 50 ms from onset to screen |
| 2. Label | "Trap click, left" | 300 ms from onset to label |

These are starting hypotheses, to be revised from data. Until the overlay exists in Phase 4, Stage 1 is measured from onset to event, not to screen.

CPU time is measured beside latency, because elapsed time alone hides what the game loses ([failure 0001](failures/0001-one-thread-benchmark-used-four-cores.md)).

## Recognition

The same dataset and the same tests serve all three approaches, so the comparison is fair.

1. **Labels.** Chosen by what matters to a player who cannot hear the sound, not by what is easy to classify.
2. **Collection and cleaning.** Extract the game's effects, use folder names as draft labels, remove duplicates and placeholders, and check a sample by ear.
3. **Variations.** Mix each recording at different distances and levels, with echo and overlapping sounds, to imitate what the game outputs.
4. **Splits.** By original recording. If variations of one recording were in both training and test data, the score would mean nothing.
5. **Training.** A: a small layer on a fixed pretrained model. B: a pretrained model, fine-tuned. C: a small network designed and trained from scratch.
6. **Comparison.** Precision and recall per sound, a confusion table, calibration of the "unknown" threshold, latency, CPU time, size, and accuracy as training data shrinks.
7. **Optimisation and final test.** Shrink the winner, then test it on recorded gameplay that no model has seen.

## Sound packs

One folder per game. The core works with any valid pack.

```
packs/skyrim/
  pack.yaml        # name, version, labels, categories
  urgency.yaml     # ranking and display rules
  model.onnx       # not in the repository: publishing weights is undecided
```

## Testing

Cheapest first.

1. **Synthetic.** Known clips mixed at known angles and levels. Exact ground truth; runs in CI with CC0 or generated audio.
2. **Controlled test cell.** A script plays a chosen sound at a set angle and distance in an empty room, and the result is compared with the tool's own log. The game's console is enough for this ([decision 0007](decisions/0007-console-instead-of-a-test-mod.md)).
3. **Recorded sessions.** Real play, partly labelled by hand and replayed after every change ([decision 0011](decisions/0011-recording-and-replay.md)).
4. **Live play,** then feedback from deaf and hard-of-hearing players.

The game and the audio capture use different clocks. In the silent test room, the first non-zero sample of a recording marks when a sound began.

Reported for each release: latency (median, 95th and 99th percentile), direction error by angle and channel layout, recognition per sound, behaviour with two and three sounds at once, CPU use and frame-rate impact.

## Known limits

- **Stereo cannot separate front from back.** In Skyrim the two are [identical](results/phase-0-skyrim-session.md) in level, timing and tone. [Windows Sonic adds some clues](results/phase-0-virtual-surround.md), but makes the game-only stream lose most sounds.
- **Loudness is not distance.** A loud sound far away can match a quiet one nearby. Distance stays rough: "near" or "far".

## Out of scope

Dialogue captions or speech-to-text, multiplayer games, macOS, Linux, consoles, and any server, account or telemetry.
