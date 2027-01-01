# 0008: How capture shares sound with the rest of the tool

- **Date:** 1 January 2027
- **Status:** Accepted. Built in Phase 1.

## Context

Sound arrives every 10 ms and capture must never wait. Its readers are sometimes slow: the slowest model takes up to 38 ms. A ring buffer sits between them, keeping the newest sound and dropping the oldest.

Two questions are open: how to stop a reader copying sound while it is being overwritten, and what to do when nothing is playing.

## Question 1: how the threads share the ring

| Option | For | Against |
|---|---|---|
| 1. One array, with a lock held while copying | The easiest to explain | Capture can wait for a reader: up to 33 ms in the worst case measured |
| 2. One array, no lock, check again after copying | Capture never waits | Easy to get subtly wrong: the obvious version returned wrong sound in 1,184 of 3,096 reads |
| 3. A ring of whole blocks that are never altered, with a lock held only to pick them up | A mix-up is impossible. Lost the least sound under the worst load | Readers must join blocks together. Every block must be the same length |
| 4. A separate queue for each reader | Familiar | Each reader needs its own copy, and looking back in time is awkward |
| 5. The model in a separate process | Safe even from badly behaved Python code | More memory, more parts, and sound must be passed between programs. Not needed so far |

Numbers are from the [comparison](../results/phase-1-ring-buffer.md). Options 4 and 5 were not measured.

**Choice: option 3.** Once stored, a block never changes. When the ring comes round, its slot is pointed at a new block, and a reader still holding the old one keeps it intact. The lock covers a few references, not the sound itself.

## Question 2: what happens in silence

When nothing is playing, the whole-PC stream [delivers nothing at all](../results/phase-0-capture.md), so a count of frames would fall behind the clock.

| Option | For | Against |
|---|---|---|
| A. Play silence, so that the stream never stops | Frame numbers always match time. Any gap then means lost sound | One more stream to run. May stop the audio device from sleeping |
| B. Fill gaps with zeros, using the clock | Nothing extra is played | Cannot tell silence from lost sound |
| C. Store a time with each block | Nothing is invented | Every reader must handle gaps |

**Choice: option A.** In a [test with nothing else playing](../results/phase-1-ring-buffer.md), 11.57 seconds gave only 4.45 seconds of frames without it. With it, 13.77 seconds gave 13.77.

## Details that follow

- **Length: 2 seconds,** or 200 blocks. The label needs about 1 second, the game-only stream is about 40 ms late, and the rest is spare. About 768 KB for each stream.
- **One ring for each stream.** Either can be switched off ([decision 0005](0005-capture-the-pc-and-the-game.md)).
- **Each reader keeps its own position.** A reader that falls too far behind is told how many frames it lost, and the loss is logged.
- **Capture checks for lost sound itself.** The library gave no warning when sound was lost.
- **NumPy is the first dependency.** It holds and joins blocks quickly, and every later stage needs it. Its licences (BSD-3-Clause, 0BSD, MIT and CC0) are all compatible with MIT.
- **No long-running plain Python beside capture.** Heavy work goes through NumPy or ONNX Runtime.

## What would change it

- Lost sound in a long session with Skyrim running. Option 5 is the next step.
- The silent stream causing trouble on some audio devices. Option C is the fallback.
- A capture library that delivers blocks of varying length.
