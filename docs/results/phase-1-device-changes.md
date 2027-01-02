# What a change of output does to the two streams

- **Date:** 2 January 2027
- **Commit:** `6797da6`
- **Hardware:** Ryzen 5 7600 (6 cores), 32 GB RAM, Windows 11 build 26300
- **Outputs:** DELL S2721QS over NVIDIA High Definition Audio, and the headphone socket of a USB microphone. Both 2 channels, 48 kHz. Windows Sonic was off, and no other program was playing.
- **Question:** a player plugs in a headset, or unplugs one, in the middle of a game. What happens to the [whole-PC stream and the game-only stream](../decisions/0005-capture-the-pc-and-the-game.md), and what must the tool do?

## Answers

1. **The whole-PC stream belongs to one output, and does not follow the game.** If the game moves to another output, the stream delivers silence, with no error and no event.
2. **The game-only stream follows the game by itself,** and loses 30 to 50 ms on the way.
3. **A game need not move when the default changes.** Then nothing happens to either stream, and nothing should be done.
4. **Windows says which output a program's sound is on,** and says that something changed within 6 ms.
5. **Opening the whole-PC capture again on the right output takes 67 to 174 ms.** Everything already built then carries on: the lost sound is reported as a gap, and the streams are lined up again about 2 seconds later.
6. **An output that is unplugged behaves the same way,** and nothing raised an error.

## The test

A helper program plays a faint hiss as "the game". The hiss is random noise, which never repeats, so every block a stream delivers can be recognised as that sound or as something else. Both sources run as built, into the pipeline as built.

Four seconds in, the default output is switched from the monitor to the headphone socket, and four seconds later it is switched back. The default is switched through the interface that the Windows sound settings use. Three cases, each run three times with the same outcome:

| Case | The helper | The tool |
|---|---|---|
| 1 | Stays on the output it opened, as Skyrim is reported to | As built |
| 2 | Moves to the new default, as most games do | As built |
| 3 | Moves to the new default | A prototype: asks Windows for the default 200 times a second, and opens its whole-PC capture again when it changes |

In a fourth run the headphone socket was the default from the start, and its USB cable was pulled out by hand 15 seconds in and put back 18 seconds later.

## What each stream delivered

In blocks of 10 ms, from the first run of each case:

| Case | Whole-PC stream | Game-only stream |
|---|---|---|
| 1. The game stays | 1,205 of the game's sound | 1,200 of the game's sound |
| 2. The game moves | 402 of sound, **406 of silence**, 397 of sound | 398 of sound, 7 of silence, 391 of sound, 4 of silence, 391 of sound |
| 3. The game moves, and the tool opens its capture again | 401 of sound, 393 of sound, 394 of sound, with a break at each change | 399 of sound, 8 of silence, 390 of sound, 7 of silence, 388 of sound |

Each game-only stream began with 3 blocks of silence, left out here.

- **Case 2 is the failure.** For the four seconds the game played elsewhere, the whole-PC stream was silent: 406, 428 and 443 blocks in the three runs. Blocks kept arriving on time, because the tool [plays silence](../decisions/0009-whole-pc-capture.md) on that output to keep them coming. So nothing was reported. The direction indicator would have gone blind without knowing it.
- **The game-only stream needs no help.** Windows delivers a program's sound wherever it is played. The few blocks of silence are the helper itself, which took 52 to 84 ms to open its new output.
- **In case 1 the tool must not move.** Had it followed the default, it would have left the output the game was still playing on.

## What Windows says

| Question | Answer | How soon |
|---|---|---|
| Has the default output changed? | A notification, for each of the three defaults Windows keeps | 5 to 6 ms after the change |
| The same, by asking 200 times a second | | 10 to 18 ms |
| Which outputs hold this program's sound, and is it playing there? | One line for each output: playing, idle or closed | 180 to 330 ms to ask, done the simplest way |

Where Windows had the helper's sound, asked a second before each change and a second before the end:

| Case | Before | On the other output | Back again |
|---|---|---|---|
| 1. The game stays | Monitor: playing | Monitor: playing | Monitor: playing |
| 2 and 3. The game moves | Monitor: playing | Headphones: playing. Monitor: idle | Monitor: playing. Headphones: idle |

So the output to listen on is the one where the game's sound is playing, and Windows will say which that is. The answer is slow because the script walks every output Windows remembers, 19 on this PC, and only two are plugged in.

## What the prototype cost

| | Switched by the script | Unplugged and plugged in by hand, 2 changes |
|---|---|---|
| Opening the whole-PC capture again | 67 to 90 ms, in 4 changes | 118 and 174 ms |
| Longest wait between blocks of the whole PC | 86 to 111 ms, in 3 runs | 178 ms |
| Reported as lost from the whole PC | 90 ms, twice | 160 and 170 ms |
| Reported as lost from the game alone | 30 and 50 ms | 40 and 50 ms |
| From the change to the streams lined up again | 1.9 and 2.0 s | 2.0 and 2.1 s |

The last three rows of the first column are from the first run.

- **Nothing new was needed after the capture was opened again.** The check that [compares the count of frames with the clock](phase-1-lost-sound.md) saw the hole and filled it with silence, which kept frame numbers in step with the clock. That put the [lining up](phase-1-lining-up.md) in doubt, and it matched again.
- **Most of the two seconds is waiting.** The hole is noticed up to a second after it happens, and a match needs a second of sound after that. The tool knows the moment it opens the capture again, so it need not wait to notice.
- **The streams are a different distance apart on each output, and after each reopening:** offsets of -1,504 frames on the monitor and -1,440 on the headphones in one run, and of -960, -544 and 0 in the unplugging run. Matching found each with a score of 1.0.

## When an output is unplugged

What Windows said, in seconds from the start:

| At | Windows said |
|---|---|
| 14.64 | Headphones: not present |
| 14.65 | The default for ordinary sound, for media and for calls: the monitor |
| 32.51 to 32.55 | Microphone: active. Headphones: active |
| 32.56 | The default for ordinary sound, for media and for calls: the headphones |

- **Windows moved the defaults itself, both ways.** It went back to the headphones when they returned, without being asked.
- **Closing a capture whose output has gone raised no error.**
- **The helper moved with the default** in 93 to 149 ms, and Windows reported its sound on the right output each time it was asked.

## One thing to watch

In case 2, a match was made 0.7 seconds after the game moved back, and before the 50 ms that the game-only stream had lost were noticed. It was right for the frame numbers as they stood. Sixty milliseconds later the loss was noticed, silence was put in, and later frames were numbered 50 ms further on. The answer kept "in doubt" was then 50 ms out, for the 1.1 seconds until the next match.

So the answer kept while in doubt can be wrong by the length of a loss, where the [decision](../decisions/0012-game-only-stream.md) expected it to be nearly right. A later stage must treat it as doubtful, which is what the flag says.

## Method

```powershell
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
& $py spikes/device_change.py devices   # no sound: lists the outputs and changes nothing
& $py spikes/device_change.py           # the three cases: a faint hiss on two outputs, 1 minute
& $py spikes/device_change.py unplug    # a faint hiss for 45 s: pull the second output's plug
```

The script switches only the defaults for ordinary sound and for media, and puts all three defaults back at the end. It needs a second output that is plugged in.

## Limitations

- **The helper is not a game.** It moves by closing its output and opening the new default. A game that Windows moves may lose less, or more. Skyrim was not run: that it stays on its first output is reported by players, and was not checked here.
- **Both outputs have 2 channels at 48 kHz.** The whole-PC capture refuses any other output. What should happen then is not decided.
- **The tool as built was not tried with its output unplugged.** Only the prototype was, which opens its capture again at once. So whether blocks stop, or an error is raised, is not known.
- **No output at all** was not tried.
- **Other programs were silent.** With another program playing on the old output, the whole-PC stream would not be silent in case 2. It would hold the wrong sound.
- **One PC, two outputs, a few changes of each kind.**
