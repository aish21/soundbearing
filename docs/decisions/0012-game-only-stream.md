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
| 3. Ask Windows directly | About 100 lines, all of them ours to read and explain. The lowest cost in both runs. Keeps what Windows says about each packet | After a hold-up Windows puts silence in without saying so, and the stream then runs 80 to 90 ms late. Says nothing when the game exits. Not explained: proc-tap uses the same interface and behaves differently |

**Choice: option 3.** The two faults are handled here:

- **A hold-up is plain to see:** packets normally come 10 ms apart, and after a hold-up a long wait is followed by many at once. Capture records a gap and lines the streams up again.
- **The game exiting** is noticed by watching its process.

One new dependency: comtypes, under the MIT licence, which lets Python call this part of Windows.

## Question 2: how to line the two streams up

| Option | For | Against |
|---|---|---|
| A. A fixed number in the code | Nothing to build | The game-only stream ran 33 to 40 ms behind with Windows Sonic off and 3 to 13 ms ahead with it on. Each listener also gets its own delay, within about 10 ms, when it starts |
| B. Windows' timestamps | Would work in silence | On the game-only stream the timestamp means only "10 ms before hand-over". Wrong by 14 to 34 ms |
| C. Match the sound of one stream against the other | Exact in 10 starts out of 10, with another program playing equally loudly. Works with Windows Sonic on when the front channels carry sound | Needs the game to be making sound. Not yet tried on real game sound: music and steady tones repeat, and may match in more than one place |

**Choice: option C.**

- **A match is accepted only when one place fits clearly better than any other.** Otherwise the last good answer is kept.
- **It is repeated** at a fixed count of frames, and after any gap in either stream.
- **Before the first match** the tool uses a typical figure and marks the streams as not yet lined up. Nothing is withdrawn on the strength of the game-only stream until they are.

## Consequences

- **A recording must hold both streams,** in the order their blocks arrived, or a replay would not line them up in the same way. The recording format moves to version 2, in which each block says which stream it belongs to ([decision 0011](0011-recording-and-replay.md)).
- **The game-only stream needs no silent stream.** Windows sends it zeros whenever the game is quiet, and before its first sound.
- **Its delay is 59 to 66 ms,** against 18 ms for the whole PC. The ring holds 2 seconds ([decision 0008](0008-ring-buffer.md)), so a label can wait for it.
- **Virtual surround can be asked about directly.** Windows says how many moving sounds the output allows: 128 with Windows Sonic on, 0 with it off. The warning in [decision 0005](0005-capture-the-pc-and-the-game.md) uses this and does not need to infer it from the sound.
- **With virtual surround on, a sound in the centre, side or back channels never reaches the game-only stream.** There it cannot be told apart from a sound made by another program.

## What would change it

- Real game sound that cannot be matched reliably: then match only at sharp onsets, where sound does not repeat.
- Hold-ups that are frequent in real play: then a small native reader that Python cannot hold up, which is what cspa has.
- A cause found for the difference from proc-tap, if it shows a simpler way to read the stream.
