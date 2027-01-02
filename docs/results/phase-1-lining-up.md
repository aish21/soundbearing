# Lining the two streams up

- **Date:** 2 January 2027
- **Commit:** `74021b5`. The replay check was run at `3859478`, which differs only in `spikes/`. The Skyrim session was recorded and judged at `3224753`, which adds only its script
- **Hardware:** Ryzen 5 7600 (6 cores), 32 GB RAM, Windows 11 build 26300
- **Output:** DELL S2721QS over NVIDIA High Definition Audio, 2 channels, 48 kHz. Windows Sonic was off, and no other program was playing.
- **Used by:** [decision 0012](../decisions/0012-game-only-stream.md)
- **Follows:** [Hearing the game alone](phase-1-game-stream.md), which showed that the two streams can be lined up by matching their sound

The same sound has one frame number in the whole-PC stream and another in the game-only stream. The *offset* is the difference: frame *g* of the game is the same sound as frame *g* + offset of the whole PC. It is new on every start.

## Answers

1. **On live sound the pipeline found the offset exactly, to the frame, 12 times out of 12,** in 8 starts. Four of those were after sound had been lost.
2. **It takes 1.13 seconds of the game's sound to line up.** After a hold-up that lost sound, the streams were lined up again within 2 seconds.
3. **After the whole PC lost sound, the streams really did come back 2 ms further apart.** Capture reports a loss to the nearest block of 10 ms. Matching again corrected it. After the game-only stream lost sound, the offset did not move.
4. **Matching the changes in the sound, and not the sound itself, is what can be trusted.** On made-up sounds it accepted the most right answers and none that was more than 1 ms out. The textbook alternative accepted 159 answers that were badly wrong.
5. **One match costs 2.2 to 3.6 ms,** and capture waits while it is made. The first match used to cost 8.7 ms, and no longer does.
6. **A replay lines up in exactly the same way** as the live run did.
7. **On real game sound it was never wrong.** In seven and a half minutes of Skyrim the pipeline lined up 43 times, always at the true offset. Judged a second at a time, 301 seconds of 304 were answered, all correctly, and the other 3 were refused.
8. **Each part of the rule earned its place on real sound.** Matching the sound itself would have refused 156 of those 304 seconds. The least score stopped the only wrong answer seen anywhere.

## Choosing how to score a match

A piece of one second is slid along the other stream, and every place gets a score: 1 if the two are the same sound there, about 0 if they are unrelated. Three ways of scoring were compared.

| Matching on | What it does |
|---|---|
| The sound itself | Multiplies the two together, sample by sample, and divides by the loudness of both |
| Differences | The same, on the change from each sample to the next. This leaves out the slow, bass part of the sound |
| Phase transform | Makes every pitch count the same, however loud it is. The usual method in textbooks for finding a delay |

Each trial makes up a "game" sound, cuts one second from a known place, and hides it in the same sound with another program's sound on top. There are seven game sounds: white, pink and brown noise, noise with nothing above 500 Hz, footstep-like bursts, a chord of four steady notes, and that chord with pink noise 20 dB quieter. The other program is silent, or plays pink noise, a chord or footsteps, as loud as the game or 15 dB louder. That is 49 cases of 40 trials each.

An answer is accepted if it scores at least a least score (0.1, or 0.05 for the phase transform, whose scores run lower) and at least twice the best score anywhere more than 1 ms away.

| Matching on | Accepted and right, of 1,960 | Accepted and more than 1 ms out | Worst accepted answer, frames out |
|---|---|---|---|
| The sound itself | 838 | 0 | 12 |
| Differences | 1,135 | 0 | 8 |
| Phase transform | 1,127 | 159 | 9,481 |

- **The sound itself is refused too often.** Most real sound has more bass than treble, as pink noise does. Bass changes slowly, so it fits nearly as well a little to either side: the next best place scored 0.5 against 1.0, and the rule cannot call that clear.
- **The phase transform gives confident wrong answers.** With a chord, or with nothing above 500 Hz, only a few pitches carry any sound. It gives the empty ones the same weight, and they decide the answer. The worst was 9,481 frames out, which is 198 ms.
- **Differences were never more than 8 frames out** (0.2 ms), and accepted the most right answers.

## The least score

The rule has two parts, and the second does nearly all the work. The rule as built was run on the same game sounds, with the other program as loud as the game and 10, 20 and 30 dB louder: 91 cases, 3,640 trials.

| Least score | Accepted and within 1 ms | Accepted and more than 1 ms out |
|---|---|---|
| None | 1,999 | 0 |
| 0.05 | 1,810 | 0 |
| 0.1 (as built) | 1,564 | 0 |
| 0.2 | 1,395 | 0 |

- **The least score never stopped a wrong answer here.** It only refused right ones, all of them with the other program 10 to 30 dB louder than the game, or with a game that is nearly all bass.
- **It is kept, at 0.1, as a margin** against sound these trials do not cover. It can be lowered once real game sound has been tried.
- **One case outside these trials needed a rule of its own.** If the whole PC is silent except at one edge of where the piece is looked for, only a few places have anything to score and there is no "anywhere else" to compare with. A worthless score then looks clear. So no answer is given when the whole PC is silent under any place.

## On live sound

A helper program plays a faint hiss as the game. The hiss is random noise, which never repeats, so each stream can be placed against the original to the frame. That gives the true offset, and the pipeline has to find the same number from the two streams alone. Each start lasts 6 seconds. In every second start one thread is held up for 300 ms, 1.5 seconds in, which loses sound.

| Start | Thread held up | Lined up at, s | Offset, frames | Out by, frames | Game behind the whole PC, ms | After the loss, lined up at, s | Offset, frames | Out by, frames | Dearest match, ms |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Neither | 1.13 | -1,504 | 0 | 37.6 | | | | 2.7 |
| 2 | Game | 1.13 | -1,024 | 0 | 31.5 | 3.30 | -1,024 | 0 | 3.2 |
| 3 | Neither | 1.13 | -1,504 | 0 | 40.2 | | | | 2.7 |
| 4 | Whole PC | 1.13 | -1,504 | 0 | 41.3 | 3.45 | -1,408 | 0 | 3.6 |
| 5 | Neither | 1.13 | -1,504 | 0 | 37.9 | | | | 2.5 |
| 6 | Game | 1.13 | -1,504 | 0 | 38.5 | 3.31 | -1,504 | 0 | 2.7 |
| 7 | Neither | 1.13 | -1,504 | 0 | 37.0 | | | | 2.9 |
| 8 | Whole PC | 1.13 | -1,504 | 0 | 40.2 | 3.45 | -1,408 | 0 | 2.7 |

Times are seconds of the game's sound. Every match scored 1.00, with 0.02 for the next best place.

- **12 matches, all exact.** Two earlier runs of the same check, with only the game's thread held up, gave 12 exact answers each as well. The first of them was made before the cost was brought down.
- **1.13 seconds to line up:** one second for the piece, and a tenth of a second for the whole PC's side of the search to arrive.
- **Lined up again 1.8 seconds after the game's thread was held up, and 1.95 seconds after the whole PC's.** Of that, 0.3 seconds is the hold-up, up to a second is capture finding the loss, and a second is the new piece.
- **The rough answer was close.** Before the first match, the offset is taken from the arrival times, less the 37 ms by which the game-only stream usually runs behind. It was within 270 frames (5.6 ms) of the true offset in every start. The search covers 100 ms either side of it.
- **The game-only stream ran 31 to 41 ms behind the whole PC,** as [measured before](phase-1-game-stream.md) by other means.
- **The game lost 270 ms, and the offset did not move.** Windows drops whole packets of 10 ms from that stream, so the silence put in its place was the right length.
- **The whole PC lost 288 ms, judged by this, and capture reported 290.** Capture counts lost sound in whole blocks of 10 ms ([decision 0009](../decisions/0009-whole-pc-capture.md)). The silence put in was 96 frames too long, so everything after it has a frame number 2 ms too high. The offset moved by exactly 96 frames, and the new offset was exact.

## On real game sound

Skyrim was taken through six scenes with nobody at the keyboard, and both streams were recorded without a break: 452 seconds. Nothing else was playing, and no sound was lost.

**The truth.** Nobody knows the offset of real game sound in advance, but it cannot change unless sound is lost. So it was measured with pieces of eight seconds, eight times what the pipeline uses: 110 of them, half overlapping. All 110 gave the same offset, -1,504 frames.

**As it ran.** The pipeline lined up 43 times, every 10 seconds, and every answer was -1,504. Three of its checks found nothing to trust, all between scenes: while a place was loading, or in the silent test room before the steam jet was put there. The last answer was kept.

**A second at a time.** The pipeline only checks every 10 seconds once it is lined up, so the recording was also cut into pieces of one second, each judged by the rule as built. "Refused" means no answer was given.

| Scene | Seconds judged | Right | Wrong | Refused | Median score of the next best place |
|---|---|---|---|---|---|
| Main menu: music only | 42 | 39 | 0 | 3 | 0.18 |
| A steam jet in a silent room | 39 | 39 | 0 | 0 | 0.04 |
| Village, standing still: river, birds, people, music | 58 | 58 | 0 | 0 | 0.19 |
| Village, walking | 47 | 47 | 0 | 0 | 0.15 |
| Inn: fire, music | 59 | 59 | 0 | 0 | 0.19 |
| Dungeon | 59 | 59 | 0 | 0 | 0.11 |
| **All** | **304** | **301** | **0** | **3** | |

Every match scored 1.00, since the whole PC held nothing but the game. No second was silent.

- **The three refusals were all in the menu music,** never two in a row, and in each the best place was the right one. Music repeats, and the rule is built to say so.
- **Real sound is less clear-cut than a hiss.** The next best place scored 0.04 to 0.19 in the middle, against 0.02 for the hiss. The rule needs it below half the best.

**Other choices, on the same 304 seconds.**

| | Right | Wrong | Refused |
|---|---|---|---|
| As built: changes in the sound, pieces of 1 s, twice the next best | 301 | 0 | 3 |
| Matching the sound itself | 148 | 0 | 156 |
| Pieces of 0.5 s | 299 | 0 | 5 |
| Pieces of 2 s | 304 | 0 | 0 |
| One and a half times the next best | 304 | 0 | 0 |

- **Matching the sound itself refuses half of real game sound,** as the made-up sounds said it would.
- **Longer pieces and a looser rule each gain 3 seconds in 304.** Neither is worth its cost: a piece of 2 s takes twice as long to line up, and a looser rule has less margin.

**With another program playing.** None was, so one was made up from the recording itself: the game's own sound from two and a half minutes away was added to the whole-PC stream, as loud as the game and louder. It is real sound that has nothing to do with the piece being matched.

| The other program is louder than the game by | Least score 0.1 (as built): right, wrong, refused | Least score 0.05 | No least score |
|---|---|---|---|
| 0 dB | 267, 0, 37 | 294, 0, 10 | 299, 0, 5 |
| 10 dB | 221, 0, 83 | 246, 0, 58 | 272, 0, 32 |
| 20 dB | 179, 0, 125 | 194, 0, 110 | 197, 0, 107 |
| 30 dB | 63, 0, 241 | 118, 0, 186 | 122, 0, 182 |

- **Still no wrong answer,** in 1,216 seconds under any of the three rules. One answer at 10 dB with no least score was 3 to 48 frames out, and is counted as right here.
- **The least score costs right answers:** 32 of 304 even when the other program is only as loud as the game. Matching on changes weighs treble most, so a program with more treble than the game counts for more than its loudness suggests.

**With the game's sound not there at all.** This is the case the least score is for. Each second of the game was matched against eight stretches of the whole-PC stream from elsewhere in the session, none of which contains it. Any answer accepted is wrong.

| Rule | Matches tried | Accepted |
|---|---|---|
| As built | 2,432 | 0 |
| Least score 0.05 | 2,432 | 1, scoring 0.074 |
| No least score | 2,432 | 1, scoring 0.074 |

- **The least score stopped the only wrong answer in all of these tests.** It stays at 0.1. The margin is thin: the wrong answer scored 0.074.
- **A refusal costs a second. A wrong answer would stand for 10 seconds,** until the next check, and every later stage would compare the wrong stretches of sound in the meantime. That is why the right answers lost are the better price.

## What a match costs

A match is made in the turn of the block that completes the piece, so both sources wait for it. The whole-PC source tolerates about 10 ms, and the game-only source 35 ms.

| | Cost of a match, ms |
|---|---|
| As first written: the first match of a run | 8.7 |
| As first written: later matches | 3.0 to 3.6 |
| As built: every match, in two runs of the check | 2.2 to 3.6 |

As first written, the time went on three transforms (2.0 ms), adding the two ears together (0.9 ms), the loudness sums (0.45 ms) and reading the rings (0.2 ms). The first match cost about 3 ms more, because numpy sets itself up the first time it transforms sound of a given length. These parts were timed once, with a script that was not kept.

- **The ears are now added together in a faster way:** 0.3 ms.
- **One throwaway match is made when the pipeline is created,** before any sound arrives. It takes about 6 ms, and the first real match then costs what the others do.
- **The worst wait, from a block arriving to its being handled,** in the two runs as built, was 3.1 ms for the whole PC and 3.6 ms for the game.

## A replay lines up in the same way

The [replay check](phase-1-replay.md) was run twice with the streams lined up: 30 seconds, the whole-PC thread held up twice and the game's thread once.

| | Run 1 | Run 2 |
|---|---|---|
| Offsets found, frames | -1,024, -928, -928, -832 | -1,504, -1,408, -1,408, -1,312 |
| Replay 1 and replay 2: same sound and events? | Yes, yes | Yes, yes |
| Time to replay, seconds | 0.074, 0.069 | 0.083, 0.074 |
| Control: one bit changed. Same sound? | No | No |
| From a block arriving to its being handled, microseconds, whole PC: median, 99th percentile, worst | 44, 128, 336 | 39, 75, 616 |
| The same, for the game | 41, 107, 3,335 | 40, 90, 3,061 |

The events compared include every "lined up" event, with its offset and scores. The offset rose by 96 frames after each loss from the whole PC, and stayed where it was after the loss from the game.

## Method

```powershell
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
& $py spikes/line_up_choice.py   # the two tables of made-up sounds: no sound, 40 seconds
& $py spikes/line_up_check.py    # the eight live starts: a faint hiss, 80 seconds
& $py spikes/replay_check.py     # the replay: a faint hiss, 45 seconds

# Real game sound. Back up Saves and SkyrimPrefs.ini first: see spikes/skyrim_session/README.md
$out = "$env:LOCALAPPDATA\soundbearing-spikes\line_up_session\skyrim"
& $py spikes/skyrim_session/game.py start
& $py spikes/skyrim_session/line_up_session.py record $out    # 10 minutes, nobody at the keyboard
& $py spikes/skyrim_session/game.py quit
& $py spikes/skyrim_session/line_up_session.py analyse $out   # no game, no sound, 10 seconds
```

The recording holds game audio, so it stays outside the repository and OneDrive. Every table under "On real game sound" comes from the last command, which can be run again on the same recording.

The made-up sounds come from a fixed seed, so the first script prints the same tables every time. The tests cover the same ground on made-up streams, and one, marked `local`, checks the offset against the truth on live sound. Thirty-two bugs were planted in a copy of the code, one at a time, and the tests caught all thirty-two.

## Limitations

- **One game, one session, six scenes.** There was no fighting and no speech close by, and the character never ran or swam. Seven and a half minutes is enough to show the rule is sound, and not enough to say how it does over hours of play.
- **The made-up sounds are stand-ins.** They were chosen to be hard in different ways, not to be like a game.
- **No other program was really playing.** The second program was made from the game's own sound, which stands in for music or a video and says less about voice chat. An earlier live run found that a loud program can hide a faint hiss altogether.
- **The margin of the least score is thin,** 0.074 against 0.1, and rests on one wrong answer in 2,432 tries.
- **Windows Sonic was off.** With it on, the whole PC hears a changed copy of the game's sound. [An earlier test](phase-1-game-stream.md) matched it, by the sound itself, at 0.89 for the front channels. That test was not repeated with this code.
- **How often to check is still a first choice.** Every 10 seconds has not been compared with anything else.
- **Frame numbers drift from the clock by up to half a block at each loss.** The offset absorbs it for the two streams. Anything that turns a frame number into a time of day will be out by that much.
- **A match holds capture up for about 3 ms.** That is inside what both sources tolerate, with less room for the whole PC.
