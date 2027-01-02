# Hearing the game alone, and lining it up with the whole PC

- **Date:** 2 January 2027
- **Commit:** `884e167`
- **Hardware:** Ryzen 5 7600 (6 cores), 32 GB RAM, Windows 11 build 26300. Background load was 7 to 10% of the CPU when checked at the end.
- **Output:** DELL S2721QS over NVIDIA High Definition Audio, 2 channels, 48 kHz
- **Used by:** [decision 0012](../decisions/0012-game-only-stream.md)
- **Follows:** [decision 0005](../decisions/0005-capture-the-pc-and-the-game.md), which needs a second stream that hears only the game, and [decision 0009](../decisions/0009-whole-pc-capture.md), which left its library to be chosen after a direct test

## Answers

1. **Three ways of hearing one program all deliver a complete stream:** proc-tap, cspa, and asking Windows directly. They differ in what happens when something goes wrong, and in how much of the code is ours to read.
2. **The game-only stream does not run a fixed time behind the whole PC.** It ran 33 to 40 ms behind with Windows Sonic off and 3 to 13 ms *ahead* with it on. Each listener also gets its own delay, anywhere in a range of about 10 ms, when it starts.
3. **Windows' timestamps cannot line the two streams up.** Matching the sound of one stream against the other can: it was exact in 10 starts out of 10.
4. **Windows Sonic adds 50 ms to the whole-PC stream,** and Windows will say whether it is switched on.

## The test

One helper program plays a faint hiss as "the game". A second plays a different hiss as "everything else", equally loud. The hiss is random noise, which never repeats, so matching a recording against the original shows exactly which sample was heard. That gives where each stream is, to the sample.

Five listeners run at once: the whole-PC capture as built, a second whole-PC listener that asks Windows directly, and the three ways of hearing one program. Each start lasts 6 seconds, and there are five starts.

## Is the stream complete?

In all 10 starts, every way delivered 5.95 to 6.00 seconds of frames, within 0.01 seconds of the clock. Every packet held 480 frames. Nothing was lost or repeated. The time between packets had a median of 10.0 to 10.3 ms, and was never longer than 19.0 ms.

## How far behind is it?

Delay is from the moment the helper hands a sound to Windows until Python has it. One figure for each of the five starts.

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

- **The whole-PC stream is steady:** the same delay to within 0.2 ms in every start.
- **The game-only stream is not.** In one start, three listeners on the same program were up to 8 ms apart. So the delay is set for each listener when it starts, and the library makes no difference to it.
- **Windows Sonic delays the whole-PC stream by 50 ms** and leaves the game-only stream alone. This is the delay that the [Phase 0 test](phase-0-virtual-surround.md) did not measure. It means the game-only stream can arrive first.

## Can Windows' timestamps line the streams up?

Asked directly, Windows gives each packet a timestamp and a position. The position was 0 on every packet of the game-only stream.

| | Game-only stream | Whole-PC stream |
|---|---|---|
| Packet arrives, compared with its timestamp | 10.0 to 10.6 ms after | 10.8 ms before, steady to 0.2 ms |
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

Each listener was held up once, for 1.5 seconds, as a busy PC might do. Run once with Sonic on and once with it off, with the same results except where two figures are given.

| Way | Seconds of frames in 7.0 | What the stream holds | What the way reported | Found by the capture code already built |
|---|---|---|---|---|
| proc-tap | 5.51 | 1,470 ms missing | Nothing | 1,470 ms |
| cspa | 5.53 | 1,460 ms missing | Block numbers jump from 200 to 346, which is 1,460 ms. Also "device changed", eight times | 1,460 ms |
| Windows directly | 6.99 | 1,400 ms of silence put in by Windows. After it, sound arrives 80 or 90 ms later than its frame number says | Nothing: no flag, and no jump in the timestamps | Nothing |

- **proc-tap and cspa lose the sound and deliver fewer frames.** The [check built for the whole-PC stream](phase-1-lost-sound.md) found the loss exactly, from the block arrival times alone.
- **Asked directly, Windows keeps the count right by putting silence in,** which is what our capture does too. But it does not say so, and it leaves the stream 80 or 90 ms late. A count that matches the clock gives our check nothing to find.
- **The buffer size asked for made no difference:** 0.2 seconds and 1 second gave the same result.
- **Not explained:** proc-tap uses the same Windows interface and behaves differently.
- **The repeated "device changed" from cspa** is what [decision 0009](../decisions/0009-whole-pc-capture.md) saw and did not investigate. It did not appear in any of the 10 ordinary starts.

## When the game is quiet, and when it exits

The helper was open and silent, then played for 3 seconds, then was silent, then exited.

| Way | Open, no sound yet | Playing | Quiet | After it exits |
|---|---|---|---|---|
| proc-tap | Zeros, all frames | All frames | Zeros, all frames | Zeros for ever |
| cspa | Zeros, all frames | All frames | Zeros, all frames | Ends the stream within 0.2 seconds |
| Windows directly | Zeros, all frames | All frames | Zeros, all frames | Zeros for ever |

The game-only stream keeps counting in silence without help, so it needs no [silent stream](phase-1-silent-stream.md) of its own.

## Cost

Each way alone for 6 seconds. CPU time for the whole process, in ms for each second, in two runs.

| Way | Run 1 | Run 2 |
|---|---|---|
| proc-tap | 28.6 | 13.0 |
| cspa | 7.8 | 15.6 |
| Windows directly, woken by Windows | 2.6 | 0.0 |
| Windows directly, asking every 2 ms | 0.0 | 2.6 |

Windows counts CPU time in steps of about 16 ms, which is 2.6 ms a second here. Asking Windows directly was the lowest in both runs. The other two cannot be ranked. All are below 3% of one core.

## Method

```powershell
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
& $py spikes/game_stream.py            # five starts, every way at once
& $py spikes/game_stream.py stall      # each listener held up once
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
- **The hold-up result for Windows directly is measured, not understood.**
- **The CPU figures are too coarse** to say more than which way was lowest.
