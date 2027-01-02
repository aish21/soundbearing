# 0013: Which output the whole PC's sound is taken from

- **Date:** 2 January 2027
- **Status:** Accepted. Built in Phase 1.

## Context

Windows mixes sound for one output at a time, and the whole-PC stream is a copy of one output's mix ([decision 0009](0009-whole-pc-capture.md)). A player may plug in a headset in the middle of a game. What happens then was [tried](../results/phase-1-device-changes.md), and every figure below comes from that page:

- **If the game moves to another output, the whole-PC stream goes silent.** No error is raised and no event is sent, because the tool's own silence keeps blocks coming.
- **The game-only stream follows the game by itself.**
- **A game need not move when the default output changes.**
- **Windows says which outputs a program is playing on.**

## Question 1: which output to listen on

| Option | For | Against |
|---|---|---|
| 1. The one the game is playing on | Right in every case tried, whether the game moves or stays | Windows must be asked about the game. Says nothing while the game is silent |
| 2. The Windows default | Simple. Windows says within 6 ms that it changed | Wrong for a game that stays where it was: the tool would leave the output the game is still on |
| 3. The one the tool started on | No code | Silent for the rest of the session once the game moves |

**Choice: option 1.** The rule, in order:

1. If the game is playing on the output being listened to, stay.
2. Otherwise, if it is playing somewhere, go there. If it is playing on several, go to the default if that is one of them, and to the first that Windows lists if not.
3. If it is playing nowhere, stay while the output being listened to is still plugged in. If that has gone, go to the default.

"Playing" is Windows' word for sound that a program is sending now, silent or not. The third line is for a game that is paused or has not started: nothing says where it will play, so the tool does not guess.

## Question 2: how the tool finds out

| Option | For | Against |
|---|---|---|
| A. Wait for Windows to say that the default changed | Within 6 ms | Says nothing about the game. A game that stays needs no move, and a game can be moved on its own in the Windows sound settings, which changes no default |
| B. Ask Windows once a second where the game is playing | One question covers every case. 3.2 ms to ask, and 0.15% of one processor core | Up to a second of the game's sound is missed after it moves |
| C. Both | The quickest | Two ways of finding out to build and test, for something that happens a few times a session at most |

**Choice: option B.** Whatever prompts the question, the answer must come from asking where the game is, so A alone is not enough. C would save up to a second on a rare event, and can be added if that second proves to matter.

Not tried: Windows will also say when a new program starts playing on an output. That has to be requested for each output separately, and again for each one plugged in later.

## Question 3: what happens at the move

The capture is closed on the old output and opened on the new one, which takes 67 to 174 ms. No blocks arrive in that time.

| Option | For | Against |
|---|---|---|
| i. Leave it to what is already built | No new code. The [check against the clock](0009-whole-pc-capture.md) finds the missing blocks, puts silence in their place and records a gap. That puts the [lining up](0012-game-only-stream.md) in doubt, and it matches again | The gap is found up to a second after the move |
| ii. Tell capture at once that the stream was opened again | Saves up to a second | A [replay](0011-recording-and-replay.md) has no outputs. It would give the same result only if the recording held the move as well, which means a new version of the recording format |

**Choice: option i,** for now. The streams were lined up again 2.4 to 2.6 seconds after the game moved.

## Question 4: an output that cannot be used

Only an output with 2 channels at 48 kHz is accepted so far ([decision 0009](0009-whole-pc-capture.md)). The game may move to one that is not.

| Option | For | Against |
|---|---|---|
| Stay on the old output | Blocks keep coming | They hold silence, or another program's sound, and look like the game's |
| Stop the tool | Simple | The game-only stream still works, and so the labels would |
| Listen to nothing, and say why | Nothing false is delivered | The direction indicator has nothing to work on until the game moves again |

**Choice: listen to nothing, and say why.** The source's `output` is then empty and its `error` gives the reason. The output is tried once, and not again until the game plays somewhere else, because asking again would give the same answer. Outputs with more channels are taken up in Phase 2, with direction.

## Question 5: how to ask Windows

| Option | For | Against |
|---|---|---|
| pycaw | Already describes the parts of Windows that are needed. Built on comtypes, which the [game-only source](0012-game-only-stream.md) depends on already | One more dependency, which brings psutil with it |
| Describe those parts by hand, as the game-only source does | No dependency | Perhaps 150 lines copied from Windows' headers, by estimate. A mistake in one shows only when it is run |

**Choice: pycaw.** It is under the MIT licence, and psutil under BSD 3-Clause. The game-only source describes its own parts by hand because pycaw does not cover them.

## Consequences

- **Up to a second of the game's sound is missed when it moves,** and nothing marks that second. The whole-PC stream holds silence for it, or another program's sound: 0.56 and 0.73 seconds in the two moves tried. Only the tenth of a second in which the capture is opened again is recorded as a gap.
- **Nothing in the event log says that the output changed.** A later stage sees the gap, and that the lining up was in doubt, but not why.
- **Only the game's own program counts.** A game that plays its sound through a second program is never seen to be playing. The tool then stays where it started, as it did before this decision.
- **If the game is playing on two outputs at once,** one of them is listened to.
- **An output that could not be opened is not tried again** until the game plays somewhere else, whatever the reason was.
- **The capture library knows an output by the name Windows shows for it.** Two outputs with the same name could not be told apart. Windows usually numbers the second of a pair. Not tried.
- **When nothing is plugged in,** the tool waits, and starts listening when an output appears. This was tried only with stand-ins for Windows, as was an output that cannot be used.

## What would change it

- A game whose sound comes from a second program: then programs that the game started must count too.
- A missed second that matters in play: then option C.
- A later stage that needs to know of the move: then an event for it, and option ii with a new version of the recording format.
- Skyrim behaving differently from the test program. It has not been tried.
