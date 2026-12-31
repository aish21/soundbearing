# Phase 0 item 4: extracting Skyrim's sounds

- **Date:** 31 December 2026
- **Issue:** [#4](https://github.com/aish21/soundbearing/issues/4)
- **Commit:** `744440d`
- **Game:** Skyrim Special Edition 1.7.104.0, English, from Steam
- **Hardware:** Ryzen 5 7600, 32 GB RAM, Windows 11. Channel layout does not apply: the files are read directly.

## Answer

Yes. The archives can be read with a short Python script and decoded with PyAV (BSD-3-Clause), which includes FFmpeg's libraries. No separate extraction tool is needed.

## Formats

| Archive | Type | Files | Contents |
|---|---|---|---|
| `Skyrim - Sounds.bsa` | `.wav` | 5,929 | Uncompressed 16-bit PCM; 5,025 mono, 904 stereo; 8 to 44.1 kHz, most at 32 kHz |
| `Skyrim - Sounds.bsa` | `.xwm` | 269 | xWMA (WMA v2), all stereo |
| `Skyrim - Voices_en0.bsa` | `.fuz` | 75,408 | Lip-sync data followed by xWMA (WMA v2); 74,869 mono, 539 stereo |

The archives are version 105, and no file in either is compressed by the archive itself.

## Decoding

20 files of each type, spread evenly through each archive.

| Type | Decoded | Silent | Check |
|---|---|---|---|
| `.wav` | 20 of 20 | 0 | 20 of 20 identical to the archived samples |
| `.xwm` | 20 of 20 | 0 | None: a lossy format has no exact reference here |
| `.fuz` | 20 of 20 | 0 | As above |

## What this means for later phases

- Sound effects need no lossy decoding, so training clips can match the game's own files exactly.
- Sample rates vary, so the dataset build must resample. A 32 kHz file holds nothing above 16 kHz.
- Folder names such as `sound\fx\fst\npc\dirt` could help with labelling. Not examined yet.

## Method

```powershell
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
$skyrim = "C:\Program Files (x86)\Steam\steamapps\common\Skyrim Special Edition"
& $py -m pip install av==19.1.0 numpy==2.5.5
& $py spikes/04_extract_sounds.py "$skyrim\Data" "$env:LOCALAPPDATA\soundbearing-spikes\04"
```

The script reads the archives and does not change them.

## Limitations

- Only the two base-game archives were read. Mods and Creation Club content have their own.
- The script stops if it meets a compressed file or embedded file names. Other archives may have them.
- Nobody has listened to the decoded samples yet.
