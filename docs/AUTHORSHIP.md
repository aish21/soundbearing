# Authorship ledger

Who wrote each part of this repository. Updated in every pull request.

- **Owner:** written by Aishwarya Singh, without AI-written code.
- **AI-assisted:** written by the owner and a coding agent together.
- **AI-written:** written by a coding agent (Claude Code) at the owner's direction. The agent also reviews and merges it.

The owner directs; she does not write code ([decision 0002](decisions/0002-authorship-model.md)). For core modules, the notes column says whether her walkthrough is done.

No pipeline code exists yet. Every scaffold file is AI-written, except `CLAUDE.md` and the design and roadmap split out of it, which are AI-assisted.

| Part | Authorship | Notes |
|---|---|---|
| `CLAUDE.md` | AI-assisted | Working rules |
| `README.md` | AI-written | |
| `LICENSE` | AI-written | Standard MIT text, added by the agent |
| `.gitignore` | AI-written | |
| `pyproject.toml` | AI-written | |
| `src/soundbearing/__init__.py` | AI-written | Version only |
| `tests/test_package.py` | AI-written | Placeholder; tests no behaviour |
| `.github/workflows/ci.yml` | AI-written | |
| `.github/pull_request_template.md` | AI-written | |
| `docs/AUTHORSHIP.md` | AI-written | |
| `docs/design.md` | AI-assisted | Split out of `CLAUDE.md` |
| `docs/roadmap.md` | AI-assisted | Split out of `CLAUDE.md` |
| `docs/decisions/0001-project-name.md` | AI-written | The owner made the decision |
| `docs/decisions/0002-authorship-model.md` | AI-written | The owner made the decision |
| `docs/decisions/0003-model-licences.md` | AI-written | Licence research for issue #7 |
| `docs/decisions/0004-compare-three-classifiers.md` | AI-written | The owner raised the question and agreed the plan |
| `docs/failures/README.md` | AI-written | |
| `docs/failures/0001-one-thread-benchmark-used-four-cores.md` | AI-written | |
| `docs/results/README.md` | AI-written | |
| `docs/results/phase-0-baseline-classifier.md` | AI-written | |
| `docs/results/phase-0-sound-extraction.md` | AI-written | |
| `spikes/04_extract_sounds.py` | AI-written | Throwaway check for issue #4 |
| `spikes/06_baseline_classifier/` | AI-written | Throwaway check for issue #6; loads the models with their authors' code, which is downloaded, not included |
