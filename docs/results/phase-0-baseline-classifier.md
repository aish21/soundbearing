# Phase 0 item 6: off-the-shelf audio models on the CPU

- **Date:** 31 December 2026
- **Issue:** [#6](https://github.com/aish21/soundbearing/issues/6)
- **Commit:** `2f06985`
- **Hardware:** Ryzen 5 7600 (6 cores), 32 GB RAM, Windows 11. No game running.
- **Audio:** one mono 10-second clip, so channel layout does not apply.

## Answer

Yes on speed: every candidate classifies a one-second window in under 30 ms at the 95th percentile, on one thread, against a label target of 300 ms. **Not yet shown** with the game running.

Speed does not separate the candidates. Behaviour on short windows does: EfficientAT was trained on 10-second clips, and `mn10` gives meaningless scores on a one-second window.

## Timings

One thread, 200 runs per model, from audio samples to class scores, including feature extraction.

| Model | Median ms | p95 ms | Max ms | Share of one core at 10 windows a second |
|---|---|---|---|---|
| YAMNet (0.975 s window) | 1.1 | 1.3 | 1.5 | 1% |
| PANNs MobileNetV2 | 4.1 | 4.8 | 5.4 | 4% |
| EfficientAT mn04, 1 s | 1.8 | 2.2 | 2.5 | 2% |
| EfficientAT mn10, 1 s | 3.3 | 3.8 | 8.8 | 3% |
| EfficientAT mn04, repeated to 10 s | 14.1 | 19.2 | 36.0 | 14% |
| EfficientAT mn10, repeated to 10 s | 23.8 | 28.8 | 33.4 | 24% |

The last column is the median multiplied by 10. A second thread saved at most 3.5 ms at the median. With 30 ms pauses between runs, closer to real use, the p95 values were within 2.5 ms of these.

## Do the scores make sense?

Mean scores over the ten one-second windows of a metro station recording, which both EfficientAT models and PANNs label "Train" when given the full 10 seconds.

| Model | Top scores | Classes above 0.5 |
|---|---|---|
| YAMNet | Vehicle 0.38, Rail transport 0.30, Train 0.29 | 0 of 521 |
| PANNs MobileNetV2 | Train 0.28, Railroad car 0.23, Rail transport 0.22 | 0 of 527 |
| EfficientAT mn04, 1 s | Vehicle 0.21, Music 0.20, Wind noise 0.05 | 0 of 527 |
| EfficientAT mn10, 1 s | Almost every class 1.00 | **527 of 527** |
| EfficientAT mn04, repeated to 10 s | Vehicle 0.18, Train 0.17, Rail transport 0.11 | 0 of 527 |
| EfficientAT mn10, repeated to 10 s | Vehicle 0.08, Heartbeat 0.05, Tick-tock 0.04 | 0 of 527 |

The `mn10` failure is in the original PyTorch model too, so the export did not cause it. The ONNX exports match PyTorch to within 0.0001, and the NumPy features match EfficientAT's own to within 0.00003.

## Method

```powershell
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
$work = "$env:LOCALAPPDATA\soundbearing-spikes\06"
conda create -n soundbearing-spikes --override-channels -c conda-forge python=3.12 pip -y
& $py -m pip install -r spikes/06_baseline_classifier/requirements.txt
& $py spikes/06_baseline_classifier/prepare.py $work
& $py spikes/06_baseline_classifier/benchmark.py $work
```

Models take turns within each round, so background load affects them equally. Ten warm-up rounds are not counted. CPU load was 17 to 19% before the run and 5 to 8% after it. YAMNet runs on LiteRT, its published format; the others run on ONNX Runtime 1.32.0.

## Limitations

- **No game was running.** Contention with Skyrim could raise the p95 and maximum. This must be repeated with the game open.
- **One clip.** The scores show whether a model works at all, not how accurate it is. Phase 3 measures accuracy.
- YAMNet and the others use different runtimes, so small differences between them mean little.
- Fine-tuning on short clips may fix the EfficientAT failure. That was not tested.
