# Contributing

The rules this project is built by. Read [docs/design.md](docs/design.md) and [docs/roadmap.md](docs/roadmap.md) first. **The principles in the design are not negotiable:** audio only, parity not advantage, single-player only, CPU only, honest uncertainty.

Design decisions are made by the project owner, Aishwarya Singh ([@aish21](https://github.com/aish21)).

## Building a core component

Capture, onset, direction, audio features, classifier, training and ranking each follow the same steps:

1. **Design note.** Set out the real options and trade-offs, then record the choice and the reason.
2. **Implementation.** Small pieces, with tests.
3. **Walkthrough.** Simplify any code that cannot be explained line by line.

Audio features are written from scratch once, and checked against a reference, before a library is used.

## Workflow

1. **Small pull requests,** one concern each, on `phase-N/short-description`, `docs/short-description` or `chore/short-description`. Never push to `main`. Review the whole diff, record what the review found, check that CI passes, then merge with a merge commit.
2. **Conventional commit messages** (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `perf:`).
3. **Never claim something works without running it.** Say plainly what was not run.
4. **Measure before optimising.** Every performance claim needs a number, the command that produced it, the hardware and the commit.
5. **Fix root causes.** Do not repeat an approach that failed without a new reason.
6. **Keep it simple.** No abstraction without a second use. No new dependency without checking its licence and recording the reason.
7. **Keep the diagrams true.** Update [docs/architecture.md](docs/architecture.md) in the same pull request as the change it shows.

### Records

| Folder | Contents |
|---|---|
| `docs/decisions/` | One short file per decision: context, options, choice, reason, what would change it |
| `docs/failures/` | One file per failed approach or hard bug: symptom, cause, fix, cost |
| `docs/results/` | Benchmark tables with method, hardware and commit |

## Legal and data rules

- **Never commit game assets:** no extracted audio, no recordings of game audio, no Bethesda files in the test mod. Commit the scripts, not the data.
- **Keep recordings and extracted audio outside the repository,** and outside synced folders such as OneDrive, which copy ignored files too.
- **Model weights stay out of the repository** until their publication is decided.
- **Test audio in CI** is CC0 or generated. Record each source and licence in `tests/fixtures/SOURCES.md`.

## Style and setup

- British English. Type hints on public functions. Docstrings say why, not what.
- Commands are for PowerShell. Setup is in the [README](README.md#development).
- CI runs `ruff check .` and `pytest -m "not local"` on `windows-latest`. Mark tests that need an audio device, Skyrim or game audio with `@pytest.mark.local`.
- Feasibility checks live in `spikes/` with their own conda environment, `soundbearing-spikes`. Nothing is built on them.
