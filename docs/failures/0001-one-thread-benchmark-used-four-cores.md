# 0001: A "one thread" benchmark that used four and a half cores

- **Date:** 1 January 2027
- **Found by:** code review of pull request #11, before it was merged
- **Fixed in:** `f2f92b8`

## Symptom

The classifier benchmark reported its timings as "one thread". Comparing CPU time with elapsed time showed otherwise for the 10-second EfficientAT inputs:

| Model | Cores used, before | Cores used, after |
|---|---|---|
| YAMNet | 0.94 | 0.97 |
| PANNs MobileNetV2 | 0.98 | 1.00 |
| EfficientAT mn04, 1 s | 1.26 | 0.97 |
| EfficientAT mn10, 1 s | 0.98 | 0.98 |
| EfficientAT mn04, repeated to 10 s | **4.47** | 0.98 |
| EfficientAT mn10, repeated to 10 s | **4.53** | 0.99 |

The elapsed times looked fine, which is why nobody noticed. The figure that was wrong was the share of a core taken from the game, the one this check exists to find.

## Cause

The thread setting reached ONNX Runtime and LiteRT only. EfficientAT's audio features are computed in NumPy, and one line, `bank @ power.T`, is a matrix multiplication. NumPy passes that to OpenBLAS, which has its own pool of one thread per logical processor (12 here). YAMNet and PANNs compute their features inside the model, so they were not affected.

Confirmed by running the same script with and without the fix.

## Fix

- `benchmark.py` sets `OPENBLAS_NUM_THREADS=1` before NumPy is imported. OpenBLAS reads it only once, so setting it later does nothing.
- The benchmark now prints the cores each model used, so the claim is measured and not assumed.

## Cost

One benchmark rerun and a corrected results table. Nothing had been merged.

## Lesson for the pipeline

Elapsed time alone does not show what the game loses. From Phase 1, measure CPU time beside latency, and limit every library's thread pool, not only the model runtime's.
