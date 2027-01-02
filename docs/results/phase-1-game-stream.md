# Hearing the game alone, and lining it up with the whole PC

- **Date:** 2 January 2027
- **Commit:** `884e167`; the hold-up placement test and the rows for the finished source were added at `caa854f`
- **Hardware:** Ryzen 5 7600 (6 cores), 32 GB RAM, Windows 11 build 26300. Background load was 7 to 10% of the CPU when checked at the end.
- **Output:** DELL S2721QS over NVIDIA High Definition Audio, 2 channels, 48 kHz
- **Used by:** [decision 0012](../decisions/0012-game-only-stream.md)
- **Follows:** [decision 0005](../decisions/0005-capture-the-pc-and-the-game.md), which needs a second stream that hears only the game, and [decision 0009](../decisions/0009-whole-pc-capture.md), which left its library to be chosen after a direct test

## Answers

1. **Three ways of hearing one program all deliver a complete stream:** proc-tap, cspa, and asking Windows directly. They differ in what they report when something goes wrong, and in how much of the code is ours to read.
2. **The game-only stream does not run a fixed time behind the whole PC.** It ran 33 to 42 ms behind with Windows Sonic off and 3 to 13 ms *ahead* with it on. Each listener also gets its own delay, anywhere in a range of about 10 ms, when it starts.
3. **Windows' timestamps cannot line the two streams up.** Matching the sound of one stream against the other can: it was exact in 10 starts out of 10.
4. **Windows Sonic adds 40 to 50 ms to the whole-PC stream,** and Windows will say whether it is switched on.
5. **A reader that is held up loses sound cleanly, as long as it is not holding a packet at the time.** The loss check already built then finds it exactly.

## Correction, 2 January 2027

**The "Delay ms" columns on this page are up to 10 ms too high for the game-only ways.** They were counted from the wrong moment: see [failure 0003](../failures/0003-delay-counted-from-the-wrong-moment.md). The "Behind the whole PC" columns were measured another way and stand. Measured again with the fault fixed, the game-only stream's delay is [about 50 to 58 ms](phase-1-capture-latency.md), not 58 to 68. The 50 ms that Windows Sonic adds is one of these figures too, and is nearer 43 ms judged by how far apart the streams ran.

## The test

One helper program plays a faint hiss as "the game". A second plays a different hiss as "everything else", equally loud. The hiss is random noise, which never repeats, so matching a recording against the original shows exactly which sample was heard. That gives where each stream is, to the sample.

Five listeners run at once: the whole-PC capture as built, a second whole-PC listener that asks Windows directly, and the three ways of hearing one program. Each start lasts 6 seconds, and there are five starts.

## Is the stream complete?

In the first 10 starts, every way delivered 5.95 to 6.00 seconds of frames, within 0.01 seconds of the clock. Every packet held 480 frames. Nothing was lost or repeated. The time between packets had a median of 10.0 to 10.3 ms, and was never longer than 19.0 ms.

## How far behind is it?

Delay is from the moment the helper hands a sound to Windows until Python has it. One figure for each of the five starts. The delays of the game-only ways are too high by the same amount in every row of a table, about 8 ms in the first: see the correction above.

**Windows Sonic off:**

| Way | Delay ms | Behind the whole PC ms |
|---|---|---|
| Whole PC, as built | 18.2, 18.3, 18.2, 18.3, 18.2 | |
| Whole PC, Windows directly | 16.8, 16.8, 16.8, 16.7, 16.8 | -0.1 every time |
| proc-tap | 65.8, 60.5, 60.4, 65.8, 59.8 | 39.5, 34.0, 34.0, 39.6, 33.4 |
| cspa | 61.1, 63.3, 61.9, 58.9, 60.8 | 34.9, 37.1, 35.5, 32.6, 34.5 |
| Windows directly | 61.1, 64.9, 63.4, 60.5, 62.7 | 35.0, 38.5, 37.2, 34.2, 36.5 |

**Windows Sonic on:**

| Way | Delay ms | Behind the whole PC ms |
|---|---|---|
| Whole PC, as built | 68.0, 68.1, 68.1, 68.0, 68.2 | |
| Whole PC, Windows directly | 66.8, 66.9, 66.8, 66.8, 66.8 | -0.1 every time |
| proc-tap | 59.5, 65.3, 57.7, 63.0, 64.5 | -11.7, -6.0, -13.3, -8.0, -6.6 |
| cspa | 65.3, 66.4, 62.2, 62.9, 65.8 | -5.7, -4.4, -8.8, -8.1, -5.1 |
| Windows directly | 65.3, 58.1, 63.7, 65.7, 67.6 | -5.7, -13.0, -7.2, -4.9, -3.4 |

**The finished source,** in a third run of five starts with Windows Sonic off. It ran beside the prototype it was built from, "Windows directly":

| Way | Delay ms | Behind the whole PC ms |
|---|---|---|
| Whole PC, as built | 18.3, 18.3, 18.3, 18.2, 18.3 | |
| Windows directly | 65.4, 66.7, 67.7, 63.6, 61.1 | 39.3, 40.5, 41.5, 37.2, 34.9 |
| The game-only source as built | 65.4, 59.7, 61.0, 66.2, 62.6 | 39.3, 33.5, 34.9, 40.1, 36.3 |

It delivered 5.99 seconds of frames in each start, with nothing lost or repeated.

- **The whole-PC stream is steady:** the same delay to within 0.2 ms in every start.
- **The game-only stream is not.** In one start, three listeners on the same program were up to 8 ms apart. So the delay is set for each listener when it starts, and the library makes no difference to it.
- **Windows Sonic delays the whole-PC stream by 50 ms** (nearer 43 ms: see the correction above) and leaves the game-only stream alone. This is the delay that the [Phase 0 test](phase-0-virtual-surround.md) did not measure. It means the game-only stream can arrive first.

## Can Windows' timestamps line the streams up?

Asked directly, Windows gives each packet a timestamp and a position. The position was 0 on every packet of the game-only stream.

| | Game-only stream | Whole-PC stream |
|---|---|---|
| Packet arrives, compared with its timestamp | 9.8 to 11.7 ms after | 10.8 ms before, steady to 0.2 ms |
| Gap between timestamps | Exactly 10 ms | 10 ms, to within 0.07 ms |

The game-only timestamp is only "10 ms before the packet was handed over". It moves with the listener's own delay, so it says nothing about when the sound was played. Lining the streams up from the two sets of timestamps was wrong by 13.5 to 18.2 ms with Sonic off, and by -33.7 to -23.8 ms with it on.

## Can the sound itself line them up?

One second of the game-only stream was matched against the whole-PC stream, with no knowledge of what was played. The answer was compared with the truth.

**Exact, 0 frames out, in 10 starts out of 10,** with the second program playing equally loudly throughout.

## With a surround program and Windows Sonic on

A helper played a different hiss in chosen channels of an eight-channel stream.

| The program plays in | Game-only stream dB | Whole PC dB | Best match, 0 to 1 | Next best |
|---|---|---|---|---|
| Front left and right | -50 | -50 | 0.89 | 0.02 |
| All eight channels | -50 | -45 | 0.48 | 0.02 |
| Centre | silent | -53 | none | |
| Back left and right | silent | -52 | none | |
| Side left and right | silent | -51 | none | |

- **Sound in the front two channels can still be matched,** with one clear peak.
- **Sound in any other channel never reaches the game-only stream,** as [Phase 0 found](phase-0-virtual-surround.md). In that stream it looks exactly like a sound made by another program.
- **Windows says whether virtual surround is on.** Asked how many moving sounds the output allows, it answered 128 with Sonic on and 0 with it off.

## When the listener is held up

Windows hands sound over a packet at a time. A reader checks a packet out, copies it and hands it back. Where a hold-up lands decides what Windows does. Nine readers ran at once, each held up in a different way, 2 seconds into a run of 6.5 seconds.

| Hold-up | Between packets | While a packet is checked out |
|---|---|---|
| 20 ms, 35 ms | Nothing lost | |
| 50 ms | 20 ms lost | Nothing lost |
| 150 ms | | Nothing lost |
| 300 ms | 270 ms lost | Spoiled: about 20 packets of sound, three of them out of place, then 220 ms of silence, then sound 90 ms later than its frame number says |
| 300 ms, three times | 270 ms lost each time, and no lasting delay | Spoiled each time, ending 70 ms late |

- **Between packets, Windows keeps about 30 ms and drops the rest.** Fewer frames arrive, and the sound that follows is where it should be.
- **With a packet checked out, Windows is patient up to 150 ms.** At 300 ms it sends fragments and silence, keeps the count of frames equal to the clock, and leaves the stream late. A count that matches the clock gives the [loss check](phase-1-lost-sound.md) nothing to find.
- **So the source hands each packet back before doing anything else,** and times how long it was out. Past 150 ms it throws the stream away and opens a fresh one.

Each listener was then held up between packets for 1.5 seconds, once. Run with Windows Sonic off.

| Way | Seconds of frames in 7.0 | Sound missing ms | What the way reported | Found by the capture code already built, ms |
|---|---|---|---|---|
| proc-tap | 5.51 | 1,470 | Nothing | 1,470 |
| cspa | 5.53 | 1,460 | Block numbers jump from 200 to 346, which is 1,460 ms. Also "device changed", eight times | 1,460 |
| Windows directly | 5.52 | 1,470 | Its timestamps jump by 1,470.0 ms | 1,470 |
| The game-only source as built | 5.52 | 1,470 | Nothing: it does not read the timestamps | 1,470 |

- **The [check built for the whole-PC stream](phase-1-lost-sound.md) found every loss exactly,** from the block arrival times alone.
- **The buffer size asked for made no difference:** 0.2 seconds and 1 second gave the same result.
- **The repeated "device changed" from cspa** is what [decision 0009](../decisions/0009-whole-pc-capture.md) saw and did not investigate. It did not appear in any of the 10 ordinary starts.
- **A correction.** This page first reported that Windows, asked directly, put silence in and ran 80 to 90 ms late after this hold-up, and that the difference from proc-tap was not explained. That test held a packet checked out during the hold-up; proc-tap hands its packet back first. The first table shows both cases.

## When the game is quiet, and when it exits

The helper was open and silent, then played for 3 seconds, then was silent, then exited.

| Way | Open, no sound yet | Playing | Quiet | After it exits |
|---|---|---|---|---|
| proc-tap | Zeros, all frames | All frames | Zeros, all frames | Zeros for ever |
| cspa | Zeros, all frames | All frames | Zeros, all frames | Ends the stream within 0.2 seconds |
| Windows directly | Zeros, all frames | All frames | Zeros, all frames | Zeros for ever |
| The game-only source as built | Zeros, all frames | All frames | Zeros, all frames | Stops within 0.3 seconds, and says that it has ended |

The game-only stream keeps counting in silence without help, so it needs no [silent stream](phase-1-silent-stream.md) of its own.

## Cost

Each way alone for 6 seconds. CPU time for the whole process, in ms for each second, in three runs.

| Way | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| proc-tap | 28.6 | 13.0 | 20.8 |
| cspa | 7.8 | 15.6 | 5.2 |
| Windows directly, woken by Windows | 2.6 | 0.0 | 5.2 |
| Windows directly, asking every 2 ms | 0.0 | 2.6 | 2.6 |
| The game-only source as built | | | 2.6 |

Windows counts CPU time in steps of about 16 ms, which is 2.6 ms a second here. Asking Windows directly was the lowest, or equal lowest, in every run. proc-tap was above it in every run. All are below 3% of one core.

## Method

```powershell
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
& $py spikes/game_stream.py            # five starts, every way at once
& $py spikes/game_stream.py stall      # each listener held up once
& $py spikes/game_stream.py holds      # where a hold-up lands, and for how long
& $py spikes/game_stream.py life       # a game that starts late and exits
& $py spikes/game_stream.py alone      # each way alone, with its CPU time
& $py spikes/game_stream.py surround   # needs Windows Sonic switched on
```

Each run first prints what Windows says about virtual surround, and any other program that is playing. None was. The five-start and hold-up runs were made in both states of Windows Sonic; the cost run once in each; the life run in both, with the same result.

## A setting that had been left on

Windows Sonic had stayed on since the [Phase 0 surround test](phase-0-virtual-surround.md). This was noticed here because the whole-PC delay was 68 ms, not the 18.5 ms [measured in Phase 0](phase-0-capture.md). It was probably on for the earlier Phase 1 measurements too. Those count frames against the clock and do not measure delay, so they are not expected to change. They were not run again.

## Limitations

- **A test program playing noise, not Skyrim.** Noise is the easiest sound to match. Music and steady tones repeat, and may give more than one good match.
- **Six seconds a start, five starts in each state,** on one PC and one output.
- **Only Windows Sonic.** Other virtual surround may delay the whole-PC stream by a different amount.
- **Why Windows treats the two kinds of hold-up differently is not known.** The behaviour was the same in two runs. Microsoft's documentation was not searched for it.
- **Between 150 and 300 ms with a packet checked out** was not measured. The source treats anything past 150 ms as spoiled.
- **Another program playing loudly hides the test sound** in the whole-PC stream, and the comparison then cannot run. That is a limit of this test. Whether it is also a limit of matching the two streams in real use is not known.
- **The CPU figures are too coarse** to say more than which way was lowest.
