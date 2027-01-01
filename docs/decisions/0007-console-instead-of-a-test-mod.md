# 0007: Use the game's console for the test cell, not a mod

- **Date:** 1 January 2027
- **Status:** Accepted. Used from Phase 2, and open to revision as the project progresses.

## Context

Measuring direction error needs sounds at known places and times. The plan was a small Skyrim mod that plays a sound and logs it. The game's own console can already place any sound or object at an exact position ([measured](../results/phase-0-skyrim-session.md)).

## Options considered

| Option | For | Against |
|---|---|---|
| 1. Console commands sent by a script | Works today. No Creation Kit and nothing to install | The key press times the sound only to within about 40 ms |
| 2. A mod made with the Creation Kit | Could log its own timer | Another tool and language to learn. The log records when the sound was requested, not when it was heard |

## Choice

Option 1. The script records what was played and where. The recording itself gives the time: the room is silent, so the first non-zero sample is the start.

## What would change it

- Tests that need several sounds at precise offsets from each other.
- Tests that cannot be run in a silent room.
