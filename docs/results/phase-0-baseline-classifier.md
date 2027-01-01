# Phase 0 item 6: off-the-shelf audio models on the CPU

- **Date:** 1 January 2027. Replaces the 31 December 2026 figures, which were wrong: see [failure 0001](../failures/0001-one-thread-benchmark-used-four-cores.md).
- **Issue:** [#6](https://github.com/aish21/soundbearing/issues/6)
- **Commit:** `f2f92b8`
- **Hardware:** Ryzen 5 7600 (6 cores), 32 GB RAM, Windows 11. No game running, but another program kept the CPU 24 to 49% busy.
- **Audio:** one mono 10-second clip, so channel layout does not apply.

## Answer

Yes on speed: every candidate classifies a one-second window in under 32 ms at the 95th percentile, on one thread, against a label target of 300 ms. It holds [with Skyrim running](phase-0-skyrim-session.md) too: 38 ms or less.

Speed does not separate the candidates. Behaviour on short windows does: EfficientAT was trained on 10-second clips, and `mn10` gives meaningless scores on a one-second window.

## Timings

One thread, 200 runs per model, from audio samples to class scores, including feature extraction.

| Model | Median ms | p95 ms | Max ms | Cores used | Share of one core at 10 windows a second |
|---|---|---|---|---|---|
| YAMNet (0.975 s window) | 1.3 | 1.6 | 2.3 | 0.97 | 1% |
| PANNs MobileNetV2 | 5.1 | 5.6 | 14.9 | 1.00 | 5% |
| EfficientAT mn04, 1 s | 2.3 | 2.7 | 6.7 | 0.97 | 2% |
| EfficientAT mn10, 1 s | 4.0 | 4.5 | 5.6 | 0.98 | 4% |
| EfficientAT mn04, repeated to 10 s | 18.3 | 20.1 | 22.6 | 0.98 | 18% |
| EfficientAT mn10, repeated to 10 s | 29.4 | 31.9 | 33.3 | 0.99 | 29% |

"Cores used" is CPU time divided by elapsed time over one second of continuous runs. The last column is the median multiplied by 10. A second thread for the model saved at most 7.3 ms at the median. With 30 ms pauses between runs, closer to real use, the p95 values were within 1.4 ms of these.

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

Models take turns within each round, so background load affects them equally. Ten warm-up rounds are not counted. Total CPU load was 24 to 36% just before the run and 32 to 49% just after it. YAMNet runs on LiteRT, its published format; the others run on ONNX Runtime 1.32.0.

## Limitations

- **The PC was not idle.** These timings are probably slower than on a quiet machine: PANNs, whose code did not change, had a median of 4.1 ms in the earlier, quieter run.
- **No game was running.** [Repeated with Skyrim](phase-0-skyrim-session.md) later the same day.
- **One clip.** The scores show whether a model works at all, not how accurate it is. Phase 3 measures accuracy.
- YAMNet and the others use different runtimes, so small differences between them mean little.
- Fine-tuning on short clips may fix the EfficientAT failure. That was not tested.
