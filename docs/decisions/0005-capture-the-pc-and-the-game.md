# 0005: Capture both the whole PC and the game

- **Date:** 1 January 2027
- **Status:** Accepted. Built in Phase 1. The gap between the streams was [confirmed with Skyrim](../results/phase-0-skyrim-session.md): 38 to 41 ms.

## Context

Windows offers two ways to listen ([measured](../results/phase-0-capture.md)):

- **Whole PC:** about 18 ms late, but includes every program, such as voice chat.
- **One program:** nothing else gets in, but about 50 to 65 ms late. ([Measured again later](../results/phase-1-capture-latency.md): 50 to 58 ms.)

The direction indicator has a target of 50 ms from sound to screen. The label has 300 ms.

## Options considered

| Option | For | Against |
|---|---|---|
| 1. Whole PC only | Fast, one stream | Captions voice chat and notifications |
| 2. Game only | Clean, one stream | Uses up the indicator target before any processing |
| 3. Both | Fast indicator, clean label | Two streams to keep aligned; an indicator may appear and then be withdrawn |

## Choice

Option 3. The whole-PC stream drives the indicator. The game-only stream drives the label. If a sound never appears in the game-only stream, its indicator is withdrawn and no label is shown.

## Reason

Each stage gets the stream that fits its time limit. The label stage can wait another 50 ms; the indicator stage cannot.

## Consequences

- The two streams must be aligned in time. The gap between them was 33 to 47 ms and changed with every start, so it must be measured each time capture begins, by matching one stream against the other.
- A notification may flash an indicator for a moment. How often this happens, and whether players mind, must be measured.
- **With virtual surround on, such as Windows Sonic, the game-only stream loses most sounds** ([measured](../results/phase-0-virtual-surround.md)). The tool must detect this, warn the player, and not withdraw indicators on the strength of that stream.
- Capture is built so that either stream can be switched off. If the second stream is not worth its complexity, option 1 remains.

## What would change it

- Withdrawn indicators proving more distracting than helpful.
- The second stream costing too much CPU time.
