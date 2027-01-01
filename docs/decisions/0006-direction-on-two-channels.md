# 0006: What to show when ahead and behind sound the same

- **Date:** 1 January 2027
- **Status:** Accepted. Built in Phase 2, and open to revision as the project progresses.

## Context

On a two-channel output, Skyrim gives a sound ahead and a sound behind exactly the same level, timing and tone ([measured](../results/phase-0-skyrim-session.md)). Left and right are very clear. Most headphones, and the test PC, have two channels.

## Options considered

| Option | For | Against |
|---|---|---|
| 1. Show left, right, or "ahead or behind" | Always true. Works on every PC | Less detailed |
| 2. Require a surround output, real or virtual | May separate ahead from behind | Untested. Extra set-up for the player, and it may change what they hear |
| 3. Option 1 for two channels, and more detail when the output has more channels | Honest everywhere, better where possible | Two cases to build and test |
| 4. Guess from the sound's type | Looks detailed | Would be wrong about half the time, which breaks "honest uncertainty" |

## Choice

Option 3, built in that order: two channels in Phase 2, and surround only if a test shows that it helps.

## Reason

It never claims something the audio does not contain. It also keeps parity: on the same output, a hearing player is given no cue between ahead and behind either.

## Consequences

- The direction event needs a value for "ahead or behind", not only an angle.
- Direction error must be reported separately for each channel layout.

## What would change it

- A surround output that separates the two clearly, and is easy to set up. Windows Sonic was [tested the same day](../results/phase-0-virtual-surround.md): it helps to one side, not on the centre line, and it breaks the game-only stream. The choice stands.
- Testers finding "ahead or behind" confusing.
