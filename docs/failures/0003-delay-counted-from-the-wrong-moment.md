# 0003: A delay that was counted from the wrong moment

- **Date:** 2 January 2027
- **Found by:** two measurements of the same thing that disagreed by 10 ms
- **Fixed in:** `f24c720`

## Symptom

Two figures existed for how far the game-only stream runs behind the whole PC.

| Measured by | Game-only stream behind the whole PC |
|---|---|
| Lining the streams up, which is exact to the sample | 31 to 41 ms |
| Each stream's delay, one taken from the other | 45 to 48 ms |

The published table had carried the same disagreement, unnoticed. It gave a delay for each stream and, in the next column, how far each ran behind the whole PC. The first less the second should be the whole PC's delay, 18.2 ms. It was 26.0 to 26.5 ms in every row.

## Cause

The helper that plays the test sound hands it to Windows in blocks of 10 ms, and notes when. The scripts timed each sample from the hand-over of the block it was in.

A sample near the end of such a block is not due to be played until almost 10 ms after the hand-over. It was charged that time as if it had spent it waiting to be captured. How much depends on where a stream cuts its blocks against the helper's, which differs from stream to stream and from start to start. So the error was anything from 0 to 10 ms, and was not the same for the two streams.

Confirmed by the fix: with each sample timed from its own turn, a stream's delay less how far it ran behind comes to 18.8 to 19.0 ms in every row, which is the whole PC's delay.

## Fix

- `spikes/02_capture.py` and `spikes/game_stream.py` add each sample's place in its block to the hand-over time. Both were run again.
- `spikes/capture_latency.py` measures the finished pipeline the same way.
- The published figure for the game-only stream, 58 to 68 ms, is corrected to about 50 to 58 ms wherever it appears. The [new figures](../results/phase-1-capture-latency.md) have their own page.

## Cost

Two scripts rerun, and a figure corrected in seven documents. No decision changes: the design depends on how far the game-only stream runs behind, and that column was measured another way and was right. The whole PC's figure happened to be nearly free of the error, because its blocks began where the helper's did in those runs.

One figure could not be checked again: that Windows Sonic adds 50 ms to the whole PC. Judged by how far apart the two streams ran, with it on and off, it is nearer 43 ms. Measuring it again needs Windows Sonic switched on.

## Lesson for the pipeline

When two columns of one table can be checked against each other, check them. And say exactly which moment a delay is counted from: "handed to Windows" was true of the block, and 10 ms out for a sample in it.
