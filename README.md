# SoundBearing

Sound captions for games: a Windows overlay that tells deaf and hard-of-hearing players **what** a sound is, **where** it came from and **how urgent** it is.

Example: "Dragon roar, behind, far".

> **Status: planning complete, no working code yet.** This repository currently holds the design and the project scaffold. The next step is a set of feasibility checks.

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

Latency, direction error and label accuracy will be measured and published in [docs/results/](docs/results/). There are no results yet.

## Who wrote what

The code in this repository is written by a coding agent (Claude Code). Aishwarya Singh directs it: she decides what is built and how, and reviews every line before it is merged. The design in [CLAUDE.md](CLAUDE.md) was AI-assisted.

[docs/AUTHORSHIP.md](docs/AUTHORSHIP.md) records who wrote each part, and [decision 0002](docs/decisions/0002-authorship-model.md) explains the arrangement. The interview notes in [docs/interview/](docs/interview/) are written by her alone; there are none yet.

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
