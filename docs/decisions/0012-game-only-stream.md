# 0012: The game-only stream, and lining it up with the whole PC

- **Date:** 2 January 2027
- **Status:** Accepted. Built in Phase 1, one part at a time.

## Context

The whole-PC stream drives the direction indicator. A second stream that hears only the game gives the label, and shows which sounds came from the game ([decision 0005](0005-capture-the-pc-and-the-game.md)). [Decision 0009](0009-whole-pc-capture.md) left the way of hearing one program to be chosen after a direct test. That test is [written up here](../results/phase-1-game-stream.md), and every figure below comes from it.

To use the two streams together, the tool must know which frame of one holds the same sound as a frame of the other.

## Question 1: how to hear one program

All three options delivered a complete stream in 10 starts out of 10. They differ in what happens when something goes wrong.

| Option | For | Against |
|---|---|---|
| 1. proc-tap | Small. When its listener is held up it delivers fewer frames, and the check already built finds the loss exactly | Discards what Windows says about each packet. Wakes a Python thread every millisecond. Needs scipy. Says nothing when the game exits |
| 2. cspa | Reports lost sound itself, exactly. Ends the stream when the game exits | Two months old, and 2.3 MB of compiled code that cannot be read here. Reports a hold-up as "device changed" |
| 3. Ask Windows directly | About 100 lines, all of them ours to read and explain. The lowest cost, or equal lowest, in every run. Keeps what Windows says about each packet | A reader held up for 300 ms while it holds a packet gets a spoiled stream: fragments, silence, and then sound up to 90 ms late, with nothing to say so. Says nothing when the game exits |

**Choice: option 3.** The two faults are handled in the source:

- **Each packet is handed back to Windows before anything else is done with it.** A hold-up anywhere else only makes Windows drop sound, so fewer frames arrive, and the check already built ([decision 0009](0009-whole-pc-capture.md)) found that exactly.
- **The source times how long each packet is out.** Up to 150 ms did no harm. Past that it throws the stream away and opens a fresh one, and the frames that never came are found by the same check.
- **The game exiting** is noticed by waiting on its process as well as on the stream.

When this decision was first written, the spoiled stream was thought to follow every hold-up, and the plan was to spot one from the pattern of arrivals. Measuring packet by packet showed the two cases, and made that unnecessary.

One new dependency: comtypes, under the MIT licence, which lets Python call this part of Windows.

## Question 2: how to line the two streams up

| Option | For | Against |
|---|---|---|
| A. A fixed number in the code | Nothing to build | The game-only stream ran 33 to 42 ms behind with Windows Sonic off and 3 to 13 ms ahead with it on. Each listener also gets its own delay, within about 10 ms, when it starts |
| B. Windows' timestamps | Would work in silence | On the game-only stream the timestamp means only "10 ms before hand-over". Wrong by 14 to 34 ms |
| C. Match the sound of one stream against the other | Exact in 10 starts out of 10, with another program playing equally loudly. Works with Windows Sonic on when the front channels carry sound | Needs the game to be making sound. Not yet tried on real game sound: music and steady tones repeat, and may match in more than one place |

**Choice: option C.**

- **A match is accepted only when one place fits clearly better than any other.** Otherwise the last good answer is kept.
- **It is repeated** at a fixed count of frames, and after any gap in either stream.
- **Before the first match** the tool uses a typical figure and marks the streams as not yet lined up. Nothing is withdrawn on the strength of the game-only stream until they are.

## Consequences

- **A recording must hold both streams,** in the order their blocks arrived, or a replay would not line them up in the same way. The recording format moves to version 2, in which each block says which stream it belongs to, and only one block is handled at a time ([decision 0011](0011-recording-and-replay.md)).
- **A fresh stream has a start-up delay of its own,** so the two streams are lined up again after any gap.
- **The game-only stream needs no silent stream.** Windows sends it zeros whenever the game is quiet, and before its first sound.
- **Its delay is 58 to 68 ms,** against 18 ms for the whole PC. The ring holds 2 seconds ([decision 0008](0008-ring-buffer.md)), so a label can wait for it.
- **Virtual surround can be asked about directly.** Windows says how many moving sounds the output allows: 128 with Windows Sonic on, 0 with it off. The warning in [decision 0005](0005-capture-the-pc-and-the-game.md) uses this and does not need to infer it from the sound.
- **With virtual surround on, a sound in the centre, side or back channels never reaches the game-only stream.** There it cannot be told apart from a sound made by another program.

## What would change it

- Real game sound that cannot be matched reliably: then match only at sharp onsets, where sound does not repeat.
- Hold-ups that are frequent in real play: then a small native reader that Python cannot hold up, which is what cspa has.
- A need to know of lost sound at once, and exactly: Windows' timestamps on this stream jump by exactly the amount lost, where the present check takes up to a second.
