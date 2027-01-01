# 0004: Compare three ways to build the classifier

- **Date:** 1 January 2027
- **Status:** Accepted. Carried out in Phase 3.

## Context

The original plan was to fine-tune a small pretrained model. The owner asked whether training a model from scratch would be better.

Skyrim's main sound archive holds 5,929 uncompressed effects, and some important sounds have few recordings: counting by folder name gave 89 for dragons, 74 for traps, 54 for wolves and 38 for bears. That is very little for training from scratch. On the other hand, the game replays these same recordings, changed by distance, echo and other sounds, so realistic variations can be generated. Which effect is stronger is not known.

## Options considered

1. **Fine-tune only.** Likely to work, but leaves the question unanswered.
2. **Train from scratch only.** Risks a less accurate tool for players.
3. **Compare** a small layer on a fixed pretrained model, a fine-tuned pretrained model and a small network trained from scratch, on the same data and tests.

## Choice

Option 3. The winner ships, whichever it is.

## Reason

The dataset, which is most of the work, is needed for every option. Comparing costs little more and replaces a guess with a measurement.

## Consequences

- Training and test data are split by original recording, and the final test uses recorded gameplay.
- The pass mark is set before any model is trained.
- The scratch model stays small enough to train on a 6 GB graphics card.

## What would change it

Too few usable recordings per label after cleaning, or a pretrained model that already meets the pass mark with no training.
