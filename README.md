# SoundBearing

**Sound captions for games.** A Windows overlay that tells deaf and hard-of-hearing players **what** a sound is, **where** it came from and **how urgent** it is.

> "Dragon roar, left, far"

**Status:** in development. The feasibility checks are finished and audio capture is next; there is no working tool to download yet.

## Why

Games tell players a lot through sound alone: a trap clicking, a wolf behind you, footsteps in the next room. Subtitles cover speech, not these. Existing sound radars show an arrow. SoundBearing aims to name the sound, rank it by urgency and publish how accurate and how fast it is.

## How it works

```mermaid
flowchart LR
    A[Whole PC's audio] --> C{Sound starts?}
    A2[Game's audio only] --> F
    C --> D[Direction]
    D --> E["Indicator: 'Sound, left'"]
    C --> F[Classifier]
    F --> G["Label: 'Trap click, left'"]
    E --> H[Urgency ranking]
    G --> H
    H --> I[Overlay]
```

Recognising a sound means hearing enough of it first. So the direction appears at once (target: 50 ms) and the name follows when the classifier is confident (target: 300 ms). If it is not confident, the sound stays "unknown".

The fast stream carries every program, so it is used only for the direction. The name comes from a slower stream that contains nothing but the game.

The full design is in [docs/design.md](docs/design.md), with more diagrams in [docs/architecture.md](docs/architecture.md).

## Design rules

- **Audio only.** It never reads game memory, injects code or hooks the game's rendering.
- **Parity, not advantage.** It never shows more than a hearing player would hear. Single-player games only.
- **CPU only.** The graphics card belongs to the game.
- **Honest uncertainty.** "Unknown sound, left" is better than a wrong label.

## Findings so far

| Question | Answer |
|---|---|
| Can a game's own sounds be used to build training data? | Yes: 5,929 uncompressed effects in Skyrim's archive, and every sampled file decoded. [Details](docs/results/phase-0-sound-extraction.md) |
| Can the PC's audio be captured fast enough? | Yes: about 20 ms through the finished pipeline, with nothing lost in a minute. Capturing one program alone takes 50 to 58 ms. [Details](docs/results/phase-1-capture-latency.md) |
| Can an audio model run on the CPU alone? | Yes: with Skyrim running, 38 ms or less per one-second window for every model tested, at the 95th percentile. [Details](docs/results/phase-0-skyrim-session.md) |
| Does the game's audio reveal direction? | Left and right, very clearly. On a stereo output, ahead and behind are identical. [Details](docs/results/phase-0-skyrim-session.md) |
| Can an overlay sit on top of the game? | Yes: visible, click-through, and the game keeps focus. [Details](docs/results/phase-0-skyrim-session.md) |
| Which model licences fit an MIT project? | All three candidates, with one open question. [Details](docs/decisions/0003-model-licences.md) |

What went wrong along the way is in the [failure log](docs/failures/), starting with [a "one thread" benchmark that used four and a half cores](docs/failures/0001-one-thread-benchmark-used-four-cores.md) and [a game that recorded as silence for three reasons at once](docs/failures/0002-skyrim-was-silent.md).

## Roadmap

| Phase | Builds | Status |
|---|---|---|
| 0 | Feasibility checks | Done |
| 1 | Audio capture and replay | In progress |
| 2 | Sound detection and direction | |
| 3 | Sound recognition: dataset, three models compared, the best one shipped | |
| 4 | Overlay, urgency ranking and **version 1.0** | |
| 5 | Music cues, controller vibration, recent-sounds list | |
| 6 | Second game, changes from player feedback | |

Details are in [docs/roadmap.md](docs/roadmap.md).

## Development

Requires Windows 11 and conda. In PowerShell, from the repository root:

```powershell
conda create -n soundbearing --override-channels -c conda-forge python=3.12 pip -y
conda run -n soundbearing python -m pip install -e ".[dev]"
conda run -n soundbearing ruff check .
conda run -n soundbearing pytest
```

| Folder | Contents |
|---|---|
| [src/soundbearing/](src/soundbearing/) | The tool. So far: the ring buffer, whole-PC capture, the game-only source, the event log, recording and replay, the pipeline that takes both streams, lining the two up, reading delays from the log, and following the game from one output to another |
| [spikes/](spikes/) | Throwaway feasibility checks, kept as evidence |
| [docs/](docs/) | Design, roadmap, decisions, results and failures |

The rules the project is built by are in [CONTRIBUTING.md](CONTRIBUTING.md). No game audio, recordings or model weights are stored here. The scripts rebuild the data from your own copy of the game.

## Licence

[MIT](LICENSE)
