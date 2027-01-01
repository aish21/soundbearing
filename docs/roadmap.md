# Roadmap

Phases run in order, and each ends with evidence. Progress is tracked in the [issues](https://github.com/aish21/soundbearing/issues) and [milestones](https://github.com/aish21/soundbearing/milestones).

| Phase | Builds | Done when |
|---|---|---|
| 0. Feasibility | Small throwaway checks, listed below | Every question is answered with evidence |
| 1. Capture and replay | Loopback capture, ring buffer, event log, replay, latency measurement | A recording replays with identical output; capture latency is measured |
| 2. Onset and direction | Onset detector, direction and rough distance, Stage 1 events | Direction error is measured on synthetic tracks and in the test cell |
| 3. Labels | Dataset, three approaches compared, ONNX export, Skyrim sound pack, Stage 2 events | The comparison is published; label latency is measured |
| 4. Overlay, ranking and **version 1.0** | Overlay window, urgency rules, unknown-sound handling, player controls, packaged download, demo video | Playable from start to finish in Skyrim; version 1.0 is released with its results and limitations |
| 5. More features | Music cues, vibration, recent-sounds list | Each is measured or tested with players |
| 6. More games | Second game's sound pack, changes from player feedback, technical write-up | The same core works with both games; results are published |

Version 1.0 comes after Phase 4, so that a small, finished tool exists before anything is added to it. Phases 5 and 6 are updates.

## Phase 0 questions

| # | Question | Status |
|---|---|---|
| [1](https://github.com/aish21/soundbearing/issues/1) | Does Skyrim output surround sound with usable direction cues? | [Left and right, yes. Ahead and behind are identical on two channels](results/phase-0-skyrim-session.md). [Virtual surround helps only partly](results/phase-0-virtual-surround.md) |
| [2](https://github.com/aish21/soundbearing/issues/2) | Can Python capture the PC's audio at 48 kHz with a small, stable buffer, and one program's audio on its own? | [Yes, but one program alone takes 50 to 65 ms against 18 ms](results/phase-0-capture.md) |
| [3](https://github.com/aish21/soundbearing/issues/3) | Does a click-through overlay draw over Skyrim without taking focus or costing frames? | [Yes. No frame cost was detected, in a noisy test](results/phase-0-skyrim-session.md) |
| [4](https://github.com/aish21/soundbearing/issues/4) | Can Skyrim's sound archives be extracted and decoded? | [Yes](results/phase-0-sound-extraction.md) |
| [5](https://github.com/aish21/soundbearing/issues/5) | Can a mod play a sound at a set position and log it precisely? | [Yes for position, without a mod. The time must come from the recording](results/phase-0-skyrim-session.md) |
| [6](https://github.com/aish21/soundbearing/issues/6) | Does a pretrained model run fast enough on the CPU? | [Yes, also with Skyrim running](results/phase-0-skyrim-session.md) |
| [7](https://github.com/aish21/soundbearing/issues/7) | Are the candidate models' licences compatible with MIT? | [Yes, with one open question](decisions/0003-model-licences.md) |

If an answer is "no", work stops until an alternative is agreed.
