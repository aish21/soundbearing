# 0009: How sound is taken from Windows

- **Date:** 1 January 2027
- **Status:** Accepted. Built in Phase 1, one part at a time.

## Context

Capture has three jobs: take each block as it arrives, number every frame so that the number says when it happened, and notice when something goes wrong.

Four libraries were [tried in Phase 0](../results/phase-0-capture.md). A closer look on 1 January 2027 showed what each reports about a block:

- **PyAudioWPatch** reports nothing useful. Its timestamp is the current time plus 10 ms, and its warning flag stayed at zero while [sound was being lost](../results/phase-1-ring-buffer.md).
- **capture-system-or-process-audio (cspa)** numbers every block and can report gaps and device changes. In a short trial it delivered 8 blocks and then only repeated "device changed" messages, and it refused its precise timing mode on the test monitor. This was not investigated, and may be a mistake in how it was called.

## Question 1: which library, for the whole-PC stream

| Option | For | Against |
|---|---|---|
| 1. PyAudioWPatch | The most tested here: no sound lost in any run except under deliberately greedy loads. Can also play the silent stream | Reports nothing about lost sound. Whole PC only |
| 2. cspa | One library for both streams. Reports gaps itself | Two months old. Behaved oddly in the trial above |
| 3. Talk to Windows directly | Windows' own position for every block, so loss is known exactly | Much more code, and harder to explain |

**Choice: option 1.** Apache 2.0, which an MIT project may depend on. The library for the game-only stream is chosen later, after a direct test ([decision 0012](0012-game-only-stream.md)).

## Question 2: how to notice lost sound

| Option | For | Against |
|---|---|---|
| A. Trust the library's warning flag | No code | The flag stayed at zero during real losses |
| B. Compare the count of frames with the clock | Works with any library, and with a replayed recording | Takes up to a second to be sure. Not exact |
| C. Use Windows' position for each block | Exact and immediate | Needs option 2 or 3 above |

**Choice: option B.** Sound that is only late catches up; lost sound never does. So capture looks at half a second of blocks at a time. If even the least late block in that time is a block or more behind, that much sound is lost. Silence is put in the ring in its place, and the gap is recorded as an event ([decision 0010](0010-event-log.md)). Its totals [agreed with the truth](../results/phase-1-lost-sound.md) to within 1 to 2 ms for each gap.

Between checks, capture follows the least late block, because the PC's clock and the sound hardware's clock drift apart slowly.

## Question 3: the shape of the code

Capture accepts a block and the time it arrived, from anywhere. Live sound is one source. A recording played back with its original arrival times will be another, and will produce the same frame numbers and the same gaps. A shared interface for sources is written when that second source exists, not before.

## Consequences

- **A loss is found 0.5 to 1 second after it happens.** Until then, frame numbers run early by the lost amount. The silence goes where the loss was found, not where it happened.
- **Each gap is rounded to whole blocks,** so frame numbers can be up to 5 ms out for each gap, and the errors add up.
- **Under long, heavy starvation a false gap is possible:** if every block is held up by 5 ms or more for half a second. No test has produced one.
- **A false onset is possible at a gap,** since silence appears in the middle of sound. The onset detector must ignore onsets at a recorded gap.
- **Capture plays silence while it runs,** so that blocks keep coming when nothing is playing ([decision 0008](0008-ring-buffer.md), [measured](../results/phase-1-silent-stream.md)). A gap therefore means lost sound, not a quiet game.
- **Only a 2-channel, 48 kHz output is accepted so far.** Anything else is refused with a clear message.
- **The stream is one output's sound.** Which output, and what happens when the game moves to another, is [decision 0013](0013-output-changes.md).

## What would change it

- Gaps that are frequent in real play, or whose timing matters: then option C, with cspa or Windows directly.
- A false gap in a long session.
