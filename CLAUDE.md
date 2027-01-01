# CLAUDE.md — SoundBearing

Project guide for Claude Code. Read this fully before doing anything in this repository.

- **Owner:** Aishwarya Singh (GitHub: `aish21`)
- **Drafted:** 31 December 2026
- **Status:** Planning complete. No pipeline code exists yet. The next step is Phase 0.
- **Name:** "SoundBearing" (a sound and its bearing). The working name was "Earshot"; see `docs/decisions/0001-project-name.md`.

---

## 1. What this project is

SoundBearing is a Windows desktop tool that gives deaf and hard-of-hearing players **sound captions for games**. It listens to the PC's audio output and draws an overlay that says **what** a sound is, **where** it came from and **how urgent** it is. Example: "Dragon roar, behind, far".

It is inspired by the owner's earlier research project, VirtualEYE (IEEE CAI 2024), which turned sensor input into guidance for visually impaired users. SoundBearing applies the same idea in the other direction: sound into sight.

### What the project is for

SoundBearing has two purposes, and both are requirements:

1. **Help deaf and hard-of-hearing players.**
2. **Prove the owner's engineering skill.** It is a portfolio and interview-preparation project. Anyone can now generate a plausible-looking repository with a coding agent, so this one must contain evidence that cannot be generated: measurements, recorded decisions, documented failures, real users and code the owner directed and can defend line by line. Section 10 sets out how. A finished feature that the owner cannot explain on a whiteboard counts as a failure of this project, even if it works.

### Why it is not just another sound radar

Direction-only overlays already exist (Audio Radar hardware, several software overlays, Fortnite's built-in visualiser). SoundBearing's contribution is:

1. **Labels, not just arrows.** It classifies the sound.
2. **Urgency ranking**, so a noisy game does not flood the screen.
3. **Measured evidence.** Latency, direction error and label accuracy are measured against ground truth and published.

### Design principles (do not violate these)

1. **Audio only at runtime.** The shipped tool reads the PC's audio output. It never reads game memory, injects code or hooks the game's rendering. This is what lets it work on games that cannot be modded, and it keeps it clear of anti-cheat systems.
2. **Skyrim is the test bed, not the product.** A Skyrim mod is used only to produce ground truth for evaluation. Game-specific knowledge lives in a "sound pack" (section 5), never in the core.
3. **Parity, not advantage.** Never show more than a hearing player would hear. No detection of sounds below audibility, no revealing hidden information.
4. **Single-player games only.** Competitive and multiplayer games are out of scope (anti-cheat risk to users, fairness).
5. **CPU only at runtime.** The GPU belongs to the game.
6. **Honest uncertainty.** A low-confidence sound is shown as "unknown sound, left", never as a wrong label.

---

## 2. Scope

### Full feature set (built in phases, section 7)

| Feature | Description |
|---|---|
| Sound captions | Label, direction and rough distance for each important sound |
| Urgency ranking | Threats first; ambience quiet or hidden; rules in config |
| Music cues | Signal when music changes meaning (e.g. combat music starts) |
| Player controls | Categories on/off, size, position, colours, icons or text |
| Controller vibration | Directional cue through the gamepad |
| Recent-sounds list | Short history for "what was that?" |
| Unknown-sound handling | Show direction with "unknown" when confidence is low |
| Sound packs | Per-game model, labels and rules; Skyrim first, then one more game |
| Test harness | Ground-truth mod, replay harness, benchmark reports |

### Out of scope

- Dialogue captions or speech-to-text (Skyrim has subtitles; this is a separate problem).
- Multiplayer and competitive games.
- Reading game memory or any game hooking in the runtime tool.
- macOS, Linux and consoles.
- A cloud back end. Do not add servers, accounts or telemetry.

---

## 3. Latency model (important)

A classifier needs to hear enough of a sound to recognise it, so one number cannot describe latency. The pipeline is **two-stage**:

| Stage | What appears | Target (hypothesis, to be measured) |
|---|---|---|
| 1. Indicator | "Sound, left" as soon as an onset is detected | 50 ms or less at the 95th percentile, from onset to screen |
| 2. Label | The indicator is upgraded to "Trap click, left" once confident | 300 ms or less at the 95th percentile, from onset to label |

These targets are starting hypotheses. Phase 1 builds the instrumentation to measure them; revise the targets from data and record the change in the decision log.

---

## 4. Tech stack

| Layer | Choice | Status |
|---|---|---|
| Language | Python 3.12 | Decided |
| Audio capture | Windows loopback capture (WASAPI), 48 kHz, as many channels as the output device exposes | Library to be chosen in Phase 0 (candidates: `soundcard`, `PyAudioWPatch`) |
| Direction | Classical signal processing on inter-channel level and time differences (NumPy/SciPy) | Decided: no ML here. Phase 0 checks whether game output contains usable time differences |
| Sound labels | Small pretrained audio model, fine-tuned, exported to ONNX, run with ONNX Runtime on CPU | Model chosen by benchmark in Phase 3 (candidates: YAMNet, PANNs, EfficientAT) |
| Training | PyTorch, on the owner's GPU (GTX 1660 SUPER, 6 GB) | Decided |
| Urgency ranking | Rules in a YAML file inside the sound pack | Decided |
| Overlay | Transparent, always-on-top, click-through window (PySide6); game runs in borderless window mode | To verify in Phase 0 |
| Vibration | XInput | Library to be chosen in Phase 5 |
| Tests | pytest, replay harness | Decided |
| Lint/format | ruff | Decided |
| CI | GitHub Actions on `windows-latest`, offline tests only | Decided |

**Native rewrite rule:** Do not rewrite anything in Rust or C++ unless profiling shows Python cannot meet the latency targets. If a rewrite is justified, limit it to the capture-to-label hot path, use Rust, and record before-and-after measurements.

**Dependencies:** Keep them few. Check the licence of every library and pretrained model before adopting it, and record it in `docs/decisions/`.

### Owner's machine

Windows 11, Ryzen 5 7600 (6 cores), 32 GB RAM, GTX 1660 SUPER (6 GB). Tools: VS Code, Git, GitHub CLI, conda. Give commands for **PowerShell**.

---

## 5. Architecture

```
PC audio output
      │  loopback capture (ring buffer)
      ▼
  Onset detection ──► Direction estimate ──► Stage 1 event (indicator)
      │
      ▼
  Classifier (ONNX, CPU) ──► Stage 2 event (label + confidence)
      │
      ▼
  Urgency ranking (sound-pack rules) ──► Overlay / vibration / recent list
```

Every stage emits timestamped events to a structured log so latency can be measured per stage.

### Sound pack

One folder per game. The core must work with any valid pack.

```
packs/skyrim/
  pack.yaml        # name, version, label list, categories
  urgency.yaml     # ranking and display rules
  model.onnx       # see section 9 before committing weights
```

### Proposed repository layout

```
soundbearing/
  CLAUDE.md
  README.md
  LICENSE
  pyproject.toml
  src/soundbearing/
    capture/       # loopback capture, ring buffer
    onset/         # onset detection
    direction/     # direction and distance estimation
    classify/      # ONNX inference
    ranking/       # urgency rules engine
    overlay/       # PySide6 window
    haptics/       # controller vibration
    events.py      # event types and structured logging
    replay.py      # feed a recording through the pipeline
  packs/skyrim/
  spikes/          # throwaway Phase 0 checks, kept as evidence
  training/        # dataset building, fine-tuning, export
  bench/           # benchmark scripts and report generation
  mods/skyrim-testcell/   # ground-truth mod (scripts only, no game assets)
  tests/
    fixtures/      # CC0 or synthetic audio only
  docs/
    decisions/     # decision log, one file per decision
    failures/      # write-ups of things that went wrong
    results/       # published benchmark tables
    interview/     # owner's interview notes, one per phase
    AUTHORSHIP.md  # who wrote each module
  .github/
    workflows/ci.yml
    ISSUE_TEMPLATE/
    pull_request_template.md
```

---

## 6. Testing on Skyrim

Four layers, cheapest first.

1. **Offline, synthetic.** Mix known clips into multichannel tracks at known angles and levels. Exact ground truth; runs in CI using CC0 or generated audio only.
2. **Controlled test cell (local only).** A small Skyrim mod places the player in an empty room and plays a chosen sound at a set angle and distance, logging each event. Compare the mod's log with the tool's event log.
3. **Recorded sessions (local only).** Record real play audio, hand-label a sample, and replay it through the pipeline after every change. These are regression tests.
4. **Live play, then deaf and hard-of-hearing players.** Record what they said and what changed as a result.

### Clock alignment

The game log and the audio capture use different clocks. Start each test with a short marker tone and align on it. Log a high-resolution in-game timer value with each event rather than relying on the log file's own timestamps, which may be too coarse.

### Metrics to report

- Onset-to-indicator and onset-to-label latency: median, 95th and 99th percentile.
- Direction error in degrees, by true angle and by channel layout.
- Label precision and recall per sound class; a confusion table.
- Behaviour with overlapping sounds (two and three at once).
- CPU use and frame-rate impact while the game runs.

Publish tables in `docs/results/` with the method, the hardware and the commit hash.

---

## 7. Phases

Work proceeds strictly in order. **Stop at the end of each phase and wait for the owner's approval before starting the next.**

| Phase | Builds | Done when |
|---|---|---|
| 0. Feasibility | Small throwaway checks (section 8) | Every item in section 8 is answered with evidence |
| 1. Capture and replay | Loopback capture, ring buffer, event log, replay harness, latency instrumentation | A recording replays with identical output; capture latency is measured |
| 2. Onset and direction | Onset detector, direction and distance estimate, Stage 1 events | Direction error measured on synthetic tracks and in the test cell |
| 3. Labels | Dataset build, fine-tune, ONNX export, Skyrim sound pack, Stage 2 events | Per-class accuracy table; label latency measured |
| 4. Overlay and ranking | Overlay window, urgency rules, player controls | Playable end to end in Skyrim; clutter judged acceptable by the owner |
| 5. Remaining features | Music cues, vibration, recent-sounds list, unknown-sound handling | Each is measured or user-tested |
| 6. Generalise and publish | Second game's sound pack, user feedback, final write-up | Results and limitations published in the README |

### End-of-phase report (required)

- What changed, and which files.
- What was tested and how; what passed and what failed.
- Measurements, with the command used to produce them.
- What remains unresolved.
- What the owner needs to do, if anything.
- The authorship ledger, updated.
- The owner's interview notes and whiteboard check for this phase (section 10).
- The proposed next phase.

---

## 8. Phase 0 checklist (unverified assumptions)

None of the following has been verified. Answer each with evidence before Phase 1. If one fails, stop and discuss alternatives with the owner.

1. **Surround output.** Does Skyrim Special Edition output 5.1 or 7.1 on the owner's setup? Loopback capture returns the output device's channel layout, so stereo headphones give only two channels. Find out whether a surround-configured or virtual device is needed, and what stereo-only capture costs (front/back ambiguity). Also find out whether the output contains usable time differences between channels, or only level differences.
2. **Loopback capture.** Can Python capture the output device at 48 kHz with a small, stable buffer? Measure the buffer latency. Also find out whether the game's audio can be captured on its own, so that voice chat and notifications are not captioned.
3. **Overlay.** Does a transparent, always-on-top, click-through window render over Skyrim in borderless window mode without stealing focus or costing frames?
4. **Sound extraction.** Can Skyrim's audio archives be extracted and decoded to WAV with freely available tools? Which formats are involved?
5. **Test-cell mod.** Can a script play a chosen sound at a chosen position and log the event with a sub-second timer? Is the Creation Kit enough, or is a script-extender plugin needed?
6. **Baseline classifier.** Does an off-the-shelf pretrained audio model run on the CPU fast enough to leave headroom for the game? Measure inference time per window.
7. **Model licences.** Are the candidate models' licences compatible with this repository's licence?

**Who writes the checks:** Claude Code writes all of them, directed by the owner (section 10). Claude Code also reviews and merges them, then shows her the code, the design and the story behind it.

Phase 0 code is throwaway. Keep it in `spikes/` and do not build on it. The scripts are committed, because they are the evidence for each answer; their output goes in `spikes/output/`, which Git ignores.

---

## 9. Legal and data rules

- **Never commit game assets.** No extracted Skyrim audio, no recordings that contain game audio, no screenshots of copyrighted material beyond what a README demo needs. Add these paths to `.gitignore` from the first commit.
- **Commit the scripts, not the data.** Publish the extraction and dataset-building scripts so others can reproduce the data from their own copy of the game.
- **Model weights trained on game audio:** whether to publish them is an **open decision for the owner**. Until decided, keep them out of the repository.
- **CI fixtures** must be CC0 or synthetic. Record each source and licence in `tests/fixtures/SOURCES.md`.
- **The test-cell mod** contains only original scripts and data, never Bethesda assets.
- **Sources.** This project uses only personal and public material.

---

## 10. How to work in this repository

### Proof of skill (read this before writing any code)

The owner does not write code in this project. She directs it: she decides what is built and how. Claude Code writes the code, reviews it, approves it and merges it, then shows her the code, the system design and the story: what was tried, what went wrong and why the result looks as it does. This changed on 31 December 2026; the original plan was for the owner to write the core herself. See `docs/decisions/0002-authorship-model.md`.

She must still finish this project able to explain and defend every core part unaided. On the core, Claude Code is therefore **author and tutor**: writing the code is half the job, and making sure she can defend it is the other half.

#### Who does what

| Area | Written by | The owner's part |
|---|---|---|
| Ring buffer and capture loop | Claude Code | Decides the design, studies the code until she can defend it |
| Onset detection | Claude Code | Same |
| Direction and distance estimation | Claude Code | Same |
| Audio features (e.g. mel spectrogram), written from scratch once and checked against a reference before any library is used | Claude Code | Same |
| Classifier inference hot path | Claude Code | Same |
| Urgency rules engine | Claude Code | Same |
| Training loop and evaluation code | Claude Code | Same, and decides the experiments and what counts as a good result |
| Test-cell mod, dataset building, `events.py`, vibration, music cues | Claude Code | Same |
| Overlay window | Claude Code | Decides the display logic |
| Phase 0 checks | Claude Code | Reads each check and its evidence |
| Scaffolding, configuration, CI, packaging, test harness, benchmark reports | Claude Code | Reads what she wants to |
| Documentation drafts | Claude Code | Edits into her own words |
| Design decisions, interview notes, defence answers, whiteboard checks | Owner | Claude Code asks, checks and records; it never writes her answers |

Do not start a core component without an instruction from the owner. If she later decides to write a part herself, record that in the authorship ledger.

#### Directed mode for core work

For each core component, in this order:

1. **Primer.** Explain the concept from intuition to formal detail, with one worked example. Do not show an implementation yet.
2. **Design.** Draft a short design note (inputs, outputs, data structures, complexity, failure cases) that sets out the real options and their trade-offs. The owner questions it and decides. The note records her decisions and her reasons.
3. **Implementation.** Write the code in pieces small enough to read in one sitting, with tests. Claude Code reviews each pull request, fixes what it finds and merges once CI passes.
4. **Walkthrough.** Go through the code with her line by line. She asks until she can explain each line, and directs any changes. This can happen after the merge, but a core component is not finished until she can explain it. Code she cannot explain is simplified or explained again.
5. **Defence.** Ask five interview-style questions about it, each going one level deeper ("why that buffer size?", "what breaks with two sounds at once?", "what changes at ten times the load?"). Record the questions and her answers.

#### Records that make the skill visible

- **Authorship ledger** (`docs/AUTHORSHIP.md`): one row per module saying who wrote it (owner, AI-assisted or AI-written) and, for core modules, whether her walkthrough and defence are done. Update it in every pull request. The pull request template has an "Authorship" field.
- **Commit trailers:** commits containing AI-written code carry a `Co-Authored-By` trailer. Commits the owner wrote alone do not. Trailers are self-declared, so they support an authorship claim but do not prove it; the design notes, defence answers and whiteboard checks carry the rest. Merge pull requests with merge commits, never by squashing, so the split stays visible.
- **Interview notes** (`docs/interview/phase-N.md`), written by the owner at the end of each phase:
  - the design question this phase answers, as an interviewer would ask it;
  - the trade-offs made and the numbers behind them;
  - the defence questions and her answers;
  - one story of something that went wrong, told as situation, action and result;
  - what she would change at ten times the load or with a second developer.
- **Whiteboard check** at the end of each phase: the owner explains the phase's design from memory. Log any gap as an issue and close it before the next phase starts.

#### Interview topics this project should exercise

| Topic | Where it appears |
|---|---|
| Data structures and concurrency | Ring buffer, producer and consumer threads, lock choice |
| Real-time systems | Latency budgets, percentiles, back-pressure when inference falls behind |
| Signal processing and maths | Onset detection, level and time differences, spectral features |
| Applied ML | Fine-tuning, class imbalance, evaluation, export, CPU inference |
| System design | Pipeline stages, event model, plug-in sound packs, failure handling |
| Testing | Deterministic replay, ground truth, regression suites |
| Performance engineering | Profiling, measured optimisation, the native-rewrite decision |

Raise it with the owner if a phase ends without having exercised the topics it should.

#### Validation the owner does not control

Aim for at least one of each before Phase 6 closes:

- an accepted contribution to a library this project depends on;
- written feedback from deaf or hard-of-hearing players, and the changes it caused;
- a public technical write-up of the hardest problem solved.

#### Honesty

`docs/AUTHORSHIP.md` states plainly which parts were written by the owner and which by a coding agent. The README does not need to. Never describe AI-written code as the owner's, and never claim that she reviewed something before it was merged unless she did. Never inflate a result.

### Workflow

1. **Plan, get approval, implement, test, verify, report.** Do not skip approval at phase boundaries.
2. **Small pull requests.** One concern each, on a branch named `phase-N/short-description`. Never push directly to `main`; the initial scaffold commit is the only exception.
3. **Conventional commit messages** (`feat:`, `fix:`, `test:`, `docs:`, `chore:`, `perf:`).
4. **Measure before optimising.** Every performance claim needs a number and the command that produced it.
5. **Never claim something is tested, working or measured unless you ran it in this session and saw the output.** Say plainly what was not run.
6. **Root causes, not workarounds.** When something fails, diagnose it from the actual error and logs. Do not repeat an approach that has already failed without a new reason.
7. **Be resource-conscious.** Do not start model training, long benchmarks or anything needing Skyrim to be running without asking. Do not use paid APIs or rented compute without explicit approval.
8. **Ask before any outward or irreversible action:** creating the GitHub repository, pushing, changing repository settings, deleting files or branches, publishing releases.
9. **Avoid overengineering.** No abstraction without a second use. No new dependency without a reason recorded.

### Evidence habits

- **Decision log:** one short file per decision in `docs/decisions/` (`NNNN-title.md`): context, options considered, choice, reason, what would change it.
- **Failure log:** when an approach fails or a hard bug is fixed, write it up in `docs/failures/`: symptom, cause, fix, cost.
- **Results:** benchmark tables in `docs/results/`, each with method, hardware and commit hash.

### Style

- British English in documentation and comments.
- Type hints on public functions. Docstrings that say why, not what.
- Exact commands, paths and filenames in every instruction to the owner.

### Environment setup (PowerShell)

From the repository root:

```powershell
conda create -n soundbearing --override-channels -c conda-forge python=3.12 pip -y
conda run -n soundbearing python -m pip install -e ".[dev]"
conda run -n soundbearing ruff check .
conda run -n soundbearing pytest
```

`conda run` works in any shell. To use `conda activate soundbearing` instead, run `conda init powershell` once and open a new terminal.

---

## 11. Creating the project on GitHub

**Status: done on 31 December 2026.** The repository is <https://github.com/aish21/soundbearing>. Sections 11.1 to 11.5 and 11.8 have been run; do not run them again. They stay here as the record of how the repository was set up. One part of section 11.6 is still open; see the note there.

**Ask the owner before running any command in this section.**

Settings:

- **Name:** `soundbearing`. Agreed by the owner.
- **Visibility:** public from the first commit, so the commit history is itself evidence of the work. Agreed by the owner.
- **Licence:** MIT. Agreed by the owner.

### 11.1 Prerequisites

```powershell
git --version
gh --version
gh auth status      # if not signed in: gh auth login
```

The token needs the `workflow` scope, because the first push contains a CI file. If it is missing: `gh auth refresh -h github.com -s workflow`.

### 11.2 Scaffold locally

Create these before the first commit: `README.md`, `LICENSE` (MIT), `.gitignore`, `pyproject.toml`, `CLAUDE.md`, the empty package under `src/soundbearing/`, one passing placeholder test, `.github/workflows/ci.yml`, the pull request template (with an "Authorship" field), `docs/AUTHORSHIP.md` and the `docs/` folders (`decisions/`, `failures/`, `results/`, `interview/`). Git does not track empty folders, so each needs at least one file.

The `.gitignore` must include, from the first commit:

```
# Game assets and recordings: never commit
data/
recordings/
extracted/
*.bsa
*.fuz
*.xwm
# Audio anywhere except test fixtures
*.wav
*.flac
*.mp3
*.ogg
*.m4a
!tests/fixtures/**/*.wav
!tests/fixtures/**/*.flac
!tests/fixtures/**/*.mp3
!tests/fixtures/**/*.ogg
!tests/fixtures/**/*.m4a
# Model weights (pending owner's decision, section 9)
*.onnx
*.pt
# Python
__pycache__/
*.egg-info/
.venv/
.pytest_cache/
.ruff_cache/
# Phase 0 output (the scripts are tracked)
spikes/output/
```

### 11.3 Create the repository and push

Run from the repository root. The Git identity applies to this repository only, and the noreply address keeps the owner's email private.

```powershell
git init -b main
$id = gh api user --jq .id
git config user.name "Aishwarya Singh"
git config user.email "$id+aish21@users.noreply.github.com"
git add .
git status --short
git commit -m "chore: initial project scaffold" -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"

gh repo create aish21/soundbearing --public --source . --remote origin --push `
  --description "Sound captions for games: an overlay that tells deaf and hard-of-hearing players what a sound is and where it came from"

gh repo edit aish21/soundbearing `
  --add-topic accessibility --add-topic deaf --add-topic hard-of-hearing `
  --add-topic gaming --add-topic audio --add-topic onnx --add-topic python `
  --enable-issues --delete-branch-on-merge `
  --enable-merge-commit --enable-squash-merge=false --enable-rebase-merge=false
```

### 11.4 Labels

```powershell
$labels = @(
  @("phase-0","Feasibility checks"), @("phase-1","Capture and replay"),
  @("phase-2","Onset and direction"), @("phase-3","Labels"),
  @("phase-4","Overlay and ranking"), @("phase-5","Remaining features"),
  @("phase-6","Generalise and publish"),
  @("measurement","Benchmark or metric work"),
  @("decision","Needs or records a design decision"),
  @("user-feedback","From a deaf or hard-of-hearing player")
)
foreach ($l in $labels) {
  gh label create $l[0] -R aish21/soundbearing --description $l[1] --force
  if ($LASTEXITCODE -ne 0) { throw "Label failed: $($l[0])" }
}
```

### 11.5 Milestones (one per phase)

```powershell
$phases = @(
  "Phase 0: Feasibility", "Phase 1: Capture and replay",
  "Phase 2: Onset and direction", "Phase 3: Labels",
  "Phase 4: Overlay and ranking", "Phase 5: Remaining features",
  "Phase 6: Generalise and publish"
)
foreach ($p in $phases) {
  gh api repos/aish21/soundbearing/milestones -f "title=$p" --jq .title
  if ($LASTEXITCODE -ne 0) { throw "Milestone failed: $p" }
}
```

A rerun fails on milestones that already exist.

Then open one issue per item in the Phase 0 checklist (section 8), each labelled `phase-0` and assigned to the Phase 0 milestone. These are issues #1 to #7; issue #N tracks checklist item N.

### 11.6 Protect `main`

**Status on 31 December 2026:** the ruleset `protect-main` is active on the default branch with an empty bypass list. It requires a pull request (0 approvals) and blocks force pushes and deletion. A direct push to `main` was tested and rejected. **Still open:** it does not yet require the `test` status check, so a pull request can be merged while CI is failing.

Do this after the first CI run, so that the check can be selected. In the repository's **Settings → Rules → Rulesets**, add a ruleset with enforcement set to **Active**, targeting `main`, that:

- requires a pull request before merging, with **0** required approvals (the owner cannot approve her own pull requests);
- requires the CI status check (`test`) to pass;
- blocks force pushes and branch deletion;
- does not require linear history, which would block merge commits.

Do this in the web interface. Confirm that the rules are active first, then confirm that a direct push is rejected:

```powershell
gh api repos/aish21/soundbearing/rules/branches/main --jq ".[].type"
git switch -c chore/ruleset-test
git commit --allow-empty -m "test: confirm main rejects direct pushes"
git push origin HEAD:main      # must be rejected
git switch main
git branch -D chore/ruleset-test
```

### 11.7 Continuous integration

`.github/workflows/ci.yml` runs on every pull request and on pushes to `main`, on `windows-latest` with Python 3.12:

1. `pip install -e ".[dev]"`
2. `ruff check .`
3. `pytest -m "not local"`

Tests that need an audio device, Skyrim or game audio are marked `@pytest.mark.local` and never run in CI. The marker is registered in `pyproject.toml`.

### 11.8 Verify

```powershell
gh repo view aish21/soundbearing --json nameWithOwner,visibility,licenseInfo,defaultBranchRef,repositoryTopics,url

$sha = git rev-parse HEAD
$run = gh run list -R aish21/soundbearing --commit $sha --limit 1 --json databaseId --jq ".[0].databaseId"
if (-not $run) { throw "No CI run found yet for $sha" }
gh run watch $run -R aish21/soundbearing --exit-status
gh run list -R aish21/soundbearing --limit 1 --json status,conclusion,headSha,workflowName

gh label list -R aish21/soundbearing --limit 50
gh api repos/aish21/soundbearing/milestones --jq ".[].title"
gh issue list -R aish21/soundbearing --milestone "Phase 0: Feasibility"
```

Report the result of each command to the owner. Do not say the repository is set up until all of them, and the ruleset check in section 11.6, have been checked.

---

## 12. Open decisions for the owner

1. Whether to publish model weights trained on game audio.
2. The second game for Phase 6.
3. How to find deaf and hard-of-hearing testers, and when.

Already agreed: the name SoundBearing, MIT licence, public from the first commit, Python first, Skyrim as the test bed, the feature set in section 2 and the phases in section 7.

---

## 13. Current state

- Planning is complete; this file is the agreed design.
- The repository is public at <https://github.com/aish21/soundbearing>, created on 31 December 2026.
- The initial scaffold is the first commit (`30e5dde`): an empty package, one placeholder test and CI configuration. CI passed on it. The test only shows that the package installs and imports.
- Topics, merge settings (merge commits only), 10 labels and 7 milestones are in place. The Phase 0 checklist is tracked as issues #1 to #7.
- `main` is protected by the ruleset `protect-main`: changes need a pull request, and force pushes and deletion are blocked. The ruleset does not yet require the `test` status check (section 11.6).
- Phase 0 is approved and under way. Its answers are in `docs/results/` and `docs/decisions/`; the open issues show what is left.
- No pipeline code exists yet.
- **Next action:** finish Phase 0 (section 8). Separately, the owner adds the `test` status check to the ruleset.

Keep this section up to date at the end of every phase.
