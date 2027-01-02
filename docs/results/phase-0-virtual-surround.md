# Does virtual surround separate ahead from behind?

- **Date:** 1 January 2027
- **Follows:** [the two-channel measurements](phase-0-skyrim-session.md), which found ahead and behind identical
- **Commit:** `203a707`
- **Set-up:** the same PC, game, room, sound and angles, with **Windows Sonic for Headphones** switched on for the DELL S2721QS output

## Answer

**Partly.** Windows Sonic adds real clues, and some of them separate "ahead on the left" from "behind on the left" without knowing the sound. Directly ahead and directly behind still differ only in tone and loudness, which cannot be judged without knowing how the sound should be.

It also has a serious side effect: **the game-only stream loses most sounds.**

## What the whole-PC stream receives

Still two channels, but now processed to imitate how a head and ears change a sound. Two rounds agreed to within 0.1 dB.

| Sound is at | Sonic off: left, right dB | Sonic on: left, right dB |
|---|---|---|
| 0° (ahead) | -50, -50 | -40, -39 |
| 180° (behind) | -50, -50 | -43, -43 |
| 45° | silent, -47 | -45, -36 |
| 135° | -53, -49 | -48, -39 |

**Comparing the two ears in each band** cancels out the sound's own tone, so what remains depends on direction alone. Right minus left, in dB:

| Sound is at | 1,000 Hz | 2,000 Hz | 4,000 Hz | 8,000 Hz | 10,000 Hz | 12,000 Hz |
|---|---|---|---|---|---|---|
| 45° (ahead, right) | +6.7 | +6.4 | +10.6 | +12.2 | **+9.7** | **+9.4** |
| 135° (behind, right) | +8.3 | +7.0 | +6.2 | +16.6 | **+19.0** | **+18.7** |
| 0° (ahead) | +0.7 | +0.7 | +0.2 | -0.7 | +0.7 | +0.7 |
| 180° (behind) | -0.7 | 0.0 | -0.3 | -0.3 | +1.2 | +0.7 |

- **To one side:** ahead and behind differ by about 9 dB at 10,000 to 12,000 Hz. The left side shows the same pattern.
- **On the centre line:** both ears are nearly equal either way. Behind is about 3.5 dB quieter overall and about 5 to 6 dB weaker around 1,000 and 4,000 Hz, but an unknown sound could simply be like that.

## What the game-only stream receives

| Sound is at | Front left dB | Front right dB |
|---|---|---|
| 0°, 135°, 180°, -135° | silent | silent |
| 45° | silent | -38 |
| 90° | silent | -43 |
| -45° | -37 | silent |
| -90° | -43 | silent |

With Windows Sonic on, Skyrim sends surround sound, and this stream takes it *before* it is turned into stereo. Windows passes on only the first two channels and drops the rest, even when eight are requested. The cause is not Skyrim: a small test program played a different tone in each of eight channels, and only the first two were recorded.

## What this means for the design

1. **The game-only stream cannot be trusted when virtual surround is on.** A sound ahead or behind would never appear in it, so its indicator would be wrongly withdrawn. The tool must notice this and say so, or rely on the whole PC. This changes [decision 0005](../decisions/0005-capture-the-pc-and-the-game.md).
2. **Two channels stay the default.** "Ahead or behind" ([decision 0006](../decisions/0006-direction-on-two-channels.md)) is right for the set-up most players have.
3. **Capture can stay at two channels** in Phase 1. No eight-channel stream was available by either route on this PC.

## Method

```powershell
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
$data = "$env:LOCALAPPDATA\soundbearing-spikes"
& $py -m pip install pycaw
& $py spikes/skyrim_session/process_loopback.py check                     # eight tones, no game
& $py spikes/skyrim_session/game.py start
& $py spikes/skyrim_session/session.py "$data\06" "$data\session\sonic" setup directions channels
& $py spikes/skyrim_session/surround.py "$data\session\sonic"             # compares the ears
```

The `channels` part was run in Skyrim as a separate script, then moved into `session.py`. That version has not been rerun in the game.

## Limitations

- **The steam jet is ideal for this.** It contains every frequency. A dull sound, such as a distant roar, has little above 8,000 Hz, where the clearest difference is.
- **One sound at a time.** Overlapping sounds would mix their patterns.
- **Only Windows Sonic was tested.** Dolby Atmos, DTS and headset software each process sound in their own way, so the clues would have to be learnt for each.
- **A real surround output was not available.** One with its own rear channels may behave differently.
- The extra delay that Windows Sonic adds was not measured here. It was [measured later](phase-1-game-stream.md): 40 to 50 ms on the whole-PC stream, and none on the game-only stream.
