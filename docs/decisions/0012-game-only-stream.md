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
| C. Match the sound of one stream against the other | Exact in 10 starts out of 10, with another program playing equally loudly. Works with Windows Sonic on when the front channels carry sound | Needs the game to be making sound. Music and steady tones repeat, and may match in more than one place. (Since tried on real game sound: see the addition below) |

**Choice: option C.**

- **A match is accepted only when one place fits clearly better than any other.** Otherwise the last good answer is kept.
- **It is repeated** at a fixed count of frames, and after any gap in either stream.
- **Before the first match** the tool uses a typical figure and marks the streams as not yet lined up. Nothing is withdrawn on the strength of the game-only stream until they are.

## Added on 2 January 2027: how a match is scored, and when

A piece of the game-only stream, one second long, is slid along the whole-PC stream. Every place gets a score from 0 to 1. Three ways of scoring were [compared on made-up sounds](../results/phase-1-lining-up.md).

| Option | For | Against |
|---|---|---|
| 1. Match the sound itself | The simplest | Most sound is mostly bass, which fits nearly as well a little to either side. Right answers were refused: 838 accepted of 1,960 |
| 2. Match the change from each sample to the next | 1,135 accepted, and none more than 8 frames out | Worse when the game is all bass and another program is as loud |
| 3. The phase transform, which gives every pitch the same weight | The textbook method. 1,127 accepted | 159 answers accepted that were more than 1 ms out, and up to 198 ms. Pitches with no sound in them decide the answer |

**Choice: option 2.**

- **An answer is trusted if it scores at least 0.1, and at least twice the best score anywhere more than 1 ms away.** The second part does nearly all the work. On made-up sounds the first stopped no wrong answer in 3,640 trials and refused 435 right ones. On real game sound it stopped the only wrong answer seen: one in 2,432 matches against sound that did not hold the piece, scoring 0.074.
- **No answer is given for a silent piece, or when the whole PC is silent under any place** the piece is tried at. Too few places are then left to show that one is better than the rest.
- **Where to look:** 100 ms either side of the place the arrival times suggest, less the 37 ms by which the game-only stream usually runs behind. That rough answer is also the offset until the first match, and it was within 6 ms of the truth in every live start.
- **When:** every second until the streams are lined up, then every 10 seconds as a check. After lost sound in either stream the answer is in doubt, and the next match uses only sound from after the loss. The last answer is kept meanwhile. The check every 10 seconds is for a loss of less than half a block, which capture does not notice.
- **Matching happens in the turn of the block that completes the piece,** under the pipeline's one lock. It is decided by frame numbers and recorded arrival times alone, so a replay lines up identically. It costs about 3 ms, and capture waits for it.
- **The slow first match is made when the pipeline is created,** before any sound arrives.

On a live hiss this was exact to the frame in 12 matches out of 12. On seven and a half minutes of Skyrim it lined up 43 times, always at the true offset, and a second-by-second judgement gave 301 right, none wrong and 3 refused. It also showed why matching again after a loss is needed: capture reports lost sound to the nearest block, so after the whole PC lost 288 ms the streams were 2 ms further apart than before.

## Consequences

- **A recording must hold both streams,** in the order their blocks arrived, or a replay would not line them up in the same way. The recording format moves to version 2, in which each block says which stream it belongs to, and only one block is handled at a time ([decision 0011](0011-recording-and-replay.md)).
- **A fresh stream has a start-up delay of its own,** so the two streams are lined up again after any gap.
- **The game-only stream needs no silent stream.** Windows sends it zeros whenever the game is quiet, and before its first sound.
- **Its delay is about 50 to 58 ms,** against 18 to 20 ms for the whole PC. (First written as 58 to 68 ms, which was [counted from the wrong moment](../failures/0003-delay-counted-from-the-wrong-moment.md).) The ring holds 2 seconds ([decision 0008](0008-ring-buffer.md)), so a label can wait for it.
- **Virtual surround can be asked about directly.** Windows says how many moving sounds the output allows: 128 with Windows Sonic on, 0 with it off. The warning in [decision 0005](0005-capture-the-pc-and-the-game.md) uses this and does not need to infer it from the sound.
- **With virtual surround on, a sound in the centre, side or back channels never reaches the game-only stream.** There it cannot be told apart from a sound made by another program.

## What would change it

- Play in which the streams are often not lined up, most likely with a loud second program: then lower the least score towards 0.074, below which a wrong answer was accepted, or match a longer piece. Pieces of 2 s were never refused on real sound.
- A wait of 3 ms that proves too long for capture: then match on another thread, and apply the answer at a frame number fixed in advance, so that a replay still agrees.

- Real game sound that cannot be matched reliably: then match only at sharp onsets, where sound does not repeat.
- Hold-ups that are frequent in real play: then a small native reader that Python cannot hold up, which is what cspa has.
- A need to know of lost sound at once, and exactly: Windows' timestamps on this stream jump by exactly the amount lost, where the present check takes up to a second.
