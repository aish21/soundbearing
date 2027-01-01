# CLAUDE.md: SoundBearing

Working guide for Claude Code. Read this, [docs/design.md](docs/design.md) and [docs/roadmap.md](docs/roadmap.md) before changing anything.

SoundBearing is a Windows overlay that gives deaf and hard-of-hearing players sound captions for games. **The principles in docs/design.md are not negotiable**: audio only, parity not advantage, single-player only, CPU only, honest uncertainty.

## Who does what

- **Owner:** Aishwarya Singh (GitHub: `aish21`). She directs the project and makes the design decisions.
- **Claude Code:** writes the code, reviews it and merges it, then shows her the code, the design and the story: what was tried, what went wrong and why the result looks as it does. See [decision 0002](docs/decisions/0002-authorship-model.md).

Never describe AI-written code as hers, and never claim that she reviewed something before it was merged unless she did.

### Core components

Capture, onset, direction, audio features, classifier, training and ranking. Start one only when she asks. For each:

1. **Primer.** Explain the idea from intuition to formal detail, with one worked example.
2. **Design note.** Set out the real options and trade-offs. She decides; record her reasons.
3. **Implementation.** Small pieces, with tests.
4. **Walkthrough.** Go through the code with her. The component is not finished until she can explain it. Simplify code that she cannot explain.

**Teach while working.** Before each step, say what it is for, what is assumed and what result would change the plan. Keep [docs/architecture.md](docs/architecture.md) up to date in the same pull request as the change it shows.

Audio features are written from scratch once, and checked against a reference, before a library is used.

## Workflow

1. **Stop at the end of each phase** and wait for her approval before starting the next. Report what changed, what was tested, the measurements with their commands, what is unresolved and what she needs to do.
2. **Small pull requests,** one concern each, on `phase-N/short-description` or `chore/short-description`. Never push to `main`. Review the whole diff, record what the review found, check that CI passes, then merge with a merge commit.
3. **Conventional commit messages** (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `perf:`). Commits with AI-written code carry a `Co-Authored-By` trailer.
4. **Never claim something works unless you ran it and saw the output.** Say plainly what was not run.
5. **Measure before optimising.** Every performance claim needs a number, the command that produced it, the hardware and the commit.
6. **Fix root causes.** Do not repeat an approach that failed without a new reason.
7. **Ask first** before training a model, running a long benchmark, needing Skyrim open, using paid services, changing repository settings, deleting anything you did not create, or publishing a release.
8. **Keep it simple.** No abstraction without a second use. No new dependency without checking its licence and recording the reason.

### Records

| Folder | Contents |
|---|---|
| `docs/decisions/` | One short file per decision: context, options, choice, reason, what would change it |
| `docs/failures/` | One file per failed approach or hard bug: symptom, cause, fix, cost |
| `docs/results/` | Benchmark tables with method, hardware and commit |

## Legal and data rules

- **Never commit game assets:** no extracted audio, no recordings of game audio, no Bethesda files in the test mod. Commit the scripts, not the data.
- **Keep recordings and extracted audio outside the repository and outside OneDrive,** which syncs ignored files too.
- **Model weights stay out of the repository** until the owner decides whether to publish them.
- **Test audio in CI** is CC0 or generated. Record each source and licence in `tests/fixtures/SOURCES.md`.
- Use only personal and public material.

## Style and setup

- British English. Type hints on public functions. Docstrings say why, not what.
- Give commands for PowerShell, with exact paths. Setup commands are in the [README](README.md#development).
- Development machine: Windows 11, Ryzen 5 7600 (6 cores), 32 GB RAM, GTX 1660 SUPER (6 GB).
- CI runs `ruff check .` and `pytest -m "not local"` on `windows-latest`. Mark tests that need an audio device, Skyrim or game audio with `@pytest.mark.local`.
- Feasibility checks live in `spikes/` with their own conda environment, `soundbearing-spikes`. Nothing is built on them.

## Current state

- **Phase 0 is in progress.** Items 2, 4 and 7 are answered. Item 6 is answered without a game running. Items 1, 3 and 5 are open, and need Skyrim.
- No pipeline code exists yet.
- The `protect-main` ruleset requires a pull request but not the `test` check. Until the owner adds it, check CI by hand before merging.

Update this section whenever a phase item closes.

## Open decisions for the owner

1. Whether to publish model weights trained on game audio.
2. The second game for Phase 6.
3. How and when to find deaf and hard-of-hearing testers.
