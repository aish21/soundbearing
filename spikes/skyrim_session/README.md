# The Skyrim session

Answers what cannot be answered without the game: issues [#1](https://github.com/aish21/soundbearing/issues/1) (direction cues), [#3](https://github.com/aish21/soundbearing/issues/3) (overlay) and the rest of [#6](https://github.com/aish21/soundbearing/issues/6) (model speed during play). It runs with nobody at the keyboard.

## How it works

`game.py` starts Skyrim and types into the game's own console with ordinary key presses. `session.py` uses it to build a scene whose answer is known:

1. `coc qasmoke` from the main menu loads the developers' test room with a temporary character. Riverwood is loaded first: straight from the menu, the test room stays silent.
2. `player.placeatme` puts one steam jet, a steady hiss, at a known spot.
3. `player.setpos` stands the character 350 units to the west, so the sound is due east.
4. `player.setangle z` turns the character to an exact heading. The correct answer for every recording is therefore known without anyone judging it by ear or eye.

## Safety

- **Keys go only to Skyrim.** Every key press first checks that Skyrim is the active window.
- **It waits for the PC to be free.** It brings the game forward only after 20 seconds without keyboard or mouse use.
- **Disturbed measurements are discarded.** Skyrim pauses when it loses focus, so a measurement during which that happened is repeated.
- **Saves are left alone.** The pause menu opens with "Quicksave" selected, so no command is typed while that menu is open. Back up the `Saves` folder and `SkyrimPrefs.ini` first anyway, and compare them afterwards: the game can autosave the temporary character, and quitting resets three volume sliders.

## Run

Start Steam, close anything else that plays sound, and pause heavy work such as model training. Then, in PowerShell:

```powershell
cd <repository folder>
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
$data = "$env:LOCALAPPDATA\soundbearing-spikes"
& $py spikes/skyrim_session/game.py start        # returns at the main menu
& $py spikes/skyrim_session/session.py "$data\06" "$data\session"
& $py spikes/skyrim_session/game.py quit         # without saving
```

Add part names to run only some of them: `setup`, `overlay`, `directions`, `curve`, `event`, `delay`, `frames`, `model`. `channels` runs only when named: it is for virtual surround. `setup` must come first once. The `06` folder comes from `spikes/06_baseline_classifier/prepare.py`. Frame times need [PresentMon 2.6.1](https://github.com/GameTechDev/PresentMon/releases/tag/v2.6.1) in `$data\presentmon`. It reads them from Windows, not from the game, and needs no administrator rights.

The recordings contain game audio, so they stay out of the repository and OneDrive. The script refuses to run otherwise.

## Lining the two streams up, on real game sound

`line_up_session.py` records both streams through the pipeline while the game is taken through six scenes, then judges every second of the recording ([results](../../docs/results/phase-1-lining-up.md)). Capture runs in a process of its own, so that driving the game never holds it up.

```powershell
$out = "$env:LOCALAPPDATA\soundbearing-spikes\line_up_session\skyrim"
& $py spikes/skyrim_session/game.py start
& $py spikes/skyrim_session/line_up_session.py record $out     # about 10 minutes
& $py spikes/skyrim_session/game.py quit
& $py spikes/skyrim_session/line_up_session.py analyse $out    # no game: as often as wanted
& $py spikes/skyrim_session/line_up_session.py rehearse "$out-rehearsal"   # no game: a hiss
```

## Checks that need no game

```powershell
& $py spikes/skyrim_session/overlay.py check     # visible, click-through, takes no focus
& $py spikes/skyrim_session/surround.py          # made-up recordings with known directions
& $py spikes/skyrim_session/session.py check     # the delay test
```
