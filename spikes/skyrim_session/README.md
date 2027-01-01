# The Skyrim session

One sitting of about seven minutes that answers what cannot be answered without the game: issues [#1](https://github.com/aish21/soundbearing/issues/1) (direction cues), [#3](https://github.com/aish21/soundbearing/issues/3) (overlay) and the rest of [#6](https://github.com/aish21/soundbearing/issues/6) (model speed during play).

## Before

1. Close or pause anything heavy, such as model training. It would distort the frame rates.
2. Close anything else that plays sound.
3. Start Skyrim in borderless window mode and load a save. Stand outdoors near one steady sound, such as a fire, forge or waterfall.

## Run

Right-click PowerShell, choose **Run as administrator**, then:

```powershell
cd <repository folder>
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
$data = "$env:LOCALAPPDATA\soundbearing-spikes"
& $py spikes/skyrim_session/session.py "$data\06" "$data\session" | Tee-Object "$data\session.txt"
```

Administrator rights are needed by PresentMon, which reads frame times from Windows and not from the game. The `06` folder comes from `spikes/06_baseline_classifier/prepare.py`.

When it says "Ready", go back to the game. The overlay gives every instruction from there.

| Part | What you do | What it measures |
|---|---|---|
| 1 | Press F10, then stand still | Frame rate with nothing, with the overlay, and with the overlay and a model. Three rounds |
| 2 | Keep standing still | How much later the game-only stream arrives |
| 3 | Turn so that the sound is ahead, left, behind and right. Press F10 each time | Which cues tell those directions apart |
| 4 | Play normally until the message goes | Model speed while the game is busy |

## Please note down

- Was the overlay readable over the game?
- Did the game stutter, minimise or lose the mouse at any point?

## What is saved

Measurements go to `session.txt`. Four 5-second recordings go to the `session` folder, for analysis only. They contain game audio, so they stay out of the repository and OneDrive; the script refuses to run otherwise.

## Tested without the game

```powershell
& $py spikes/skyrim_session/overlay.py check     # visible, click-through, takes no focus
& $py spikes/skyrim_session/surround.py          # made-up recordings with known directions
& $py spikes/skyrim_session/session.py check     # the delay test
```

The whole session was also rehearsed with a stand-in for the game and for PresentMon. **PresentMon itself has not been run yet,** because it needs administrator rights. The script tests it first and stops if it returns nothing.
