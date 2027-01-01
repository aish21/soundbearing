# SoundBearing

Sound captions for games: a Windows overlay that tells deaf and hard-of-hearing players **what** a sound is, **where** it came from and **how urgent** it is.

Example: "Dragon roar, behind, far".

> **Status: feasibility checks under way, no working tool yet.** This repository currently holds the design, the project scaffold and the first checks.

## How it is meant to work

SoundBearing will listen to the PC's audio output and respond in two stages:

1. **Indicator:** "Sound, left", as soon as a sound starts.
2. **Label:** "Trap click, left", once the classifier is confident. If it is not confident, the sound stays "unknown".

Urgent sounds will be ranked first, so that a noisy game does not flood the screen.

## Limits by design

- **Audio only.** It will not read game memory, inject code or hook the game's rendering.
- **Single-player games only.**
- **Parity, not advantage.** It should never show more than a hearing player would hear.
- **Windows only.** Skyrim Special Edition is the test bed; other games will be supported through sound packs.

Latency, direction error and label accuracy will be measured and published in [docs/results/](docs/results/). So far it holds feasibility results only.

## Development setup

Requires Windows 11 and conda. In PowerShell, from the repository root:

```powershell
conda create -n soundbearing --override-channels -c conda-forge python=3.12 pip -y
conda run -n soundbearing python -m pip install -e ".[dev]"
conda run -n soundbearing ruff check .
conda run -n soundbearing pytest
```

## Licence

[MIT](LICENSE)
