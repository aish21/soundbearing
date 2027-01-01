# 0002: Skyrim recorded as pure silence, for three different reasons

- **Date:** 1 January 2027
- **Found by:** recordings that contained nothing but zeros
- **Fixed in:** `spikes/skyrim_session/game.py`

## Symptom

With a looping sound placed beside the character, both capture streams recorded digital silence. Later, recordings alternated between sound and silence. Windows showed the game as playing, unmuted and at full volume.

## Causes

Several faults gave the same symptom, so fixing one did not appear to help.

| Cause | How it was found | Fix |
|---|---|---|
| Skyrim opens its pause menu whenever it loses focus, and that stops all sound | Screenshot | Recognise the menu and close it |
| `coc`, which loads a place, closes the console itself. The script then pressed the key "to close it" and opened it. Every later command was inverted, and letters reached the game as shortcuts | Results that alternated exactly | Look at the screen before and after each press. Never count presses |
| A one-time "Survival Mode" question pauses the game until it is clicked | Screenshot | Recognise it and click "No" |

Loading the test room straight from the main menu also seemed to leave the game silent. That was not isolated from the causes above, but the script loads another place first.

## Cost

Most of an hour, one set of void measurements, and eight autosaves of the temporary character written beside the player's own. They were moved away, and the folder was compared with a backup.

## Lessons

- **Silence is not evidence.** A recording of nothing looks the same whether the game is silent, paused or broken. A measurement needs a check that the thing measured was running.
- **Check state, do not assume it.** One missed or extra key press inverted everything after it.
- **Back up first.** The backup turned a worrying side effect into a one-minute fix.
