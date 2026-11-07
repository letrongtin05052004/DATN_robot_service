# Task F — FER dataset audit, training and evaluation

## Decision

The fine-tuned candidate is **not deployed** because it did not beat the
original CNN on the independent clean test set or the aggregate robustness
tests. The Raspberry Pi therefore keeps the original FER TFLite CNN. Only the
confidence threshold is changed from `0.45` to the validation-selected `0.30`.

This preserves the optimized runtime and prevents a measured regression.

## Dataset audit

- Source: FER2013-style directory dataset, 35,887 grayscale JPEG files.
- Shape: every image is 48×48, one channel; no unreadable images.
- Exact duplicate extras: 1,853.
- Duplicate groups crossing train/test: 531.
- Groups where identical pixels have conflicting labels: 57.
- Cleaning is non-destructive and performed in memory.
- Removed: 160 conflicting-label files, 1,021 duplicate train files, 649
  train/test leakage files, and 80 duplicate test files.
- Clean split used for measurement: 24,220 train, 2,692 validation, 7,065 test.

## Training

- Architecture: unchanged original FER CNN, 58,423 parameters, 64×64×1 input,
  seven outputs in the existing FER label order.
- Conservative classifier-head fine-tune; original feature extractor frozen.
- Class weighting capped at 5.0 to address the very small `disgust` class.
- Training-only augmentation: horizontal flip, small rotation/translation,
  brightness, contrast and light sensor noise.
- No augmentation layer is included in the exported runtime model.

## Independent test results

| Model | Accuracy | Macro-F1 |
|---|---:|---:|
| Original HDF5 | 65.14% | 62.55% |
| Original Pi TFLite | 65.25% | 62.48% |
| Fine-tuned candidate | 64.80% | 61.86% |
| Candidate TFLite | 64.80% | 61.83% |

Robustness accuracy, original versus candidate:

| Condition | Original | Candidate |
|---|---:|---:|
| Dark | 61.20% | 61.25% |
| Bright | 62.49% | 61.70% |
| Low contrast | 59.28% | 58.83% |
| Gaussian noise | 32.41% | 32.09% |

The candidate's tiny dark-image gain does not offset its regressions elsewhere.

## Confidence calibration

The threshold was selected only on validation data. On the untouched test set:

| Threshold | Accuracy | Macro-F1 | Forced neutral |
|---|---:|---:|---:|
| 0.30 | 65.24% | 62.68% | 1.19% |
| 0.45 | 63.52% | 61.42% | 15.30% |

The prior `0.45` threshold discarded too many valid low-confidence expressions,
especially after EMA smoothing. The new default is `0.30`; it remains tunable
through `VISION_EMOTION_THRESHOLD`.

## Vietnamese-domain limitation

FER2013 does not provide trustworthy ethnicity/nationality metadata. A model
trained only on this dataset cannot be claimed as specifically validated for
Vietnamese users. Proper adaptation requires a separate, consented and labeled
Vietnamese validation/test set. That set must remain independent from training
so demographic-domain accuracy can be reported honestly.

Detailed machine-readable results are in `trained_model/metrics.json` and
`trained_model/robustness.json`.

## Adaptive test-time augmentation

An additional horizontal-flip inference is now used only when the difference
between the two highest raw probabilities is below `0.12`. On the clean test
set this applies to 14.07% of samples:

| Runtime policy | Accuracy | Macro-F1 |
|---|---:|---:|
| One CNN view | 65.14% | 62.55% |
| Adaptive two-view TTA | 66.30% | 63.66% |

Pi smoke testing retained approximately 5.3 CNN updates/second on average, with
tracking between 16.7 and 19.4 FPS. The margin is configurable through
`VISION_TTA_MARGIN_THRESHOLD`.

## Personal CNN + MediaPipe blendshape fusion

Three independent, consented sessions were captured and retained locally on
the Raspberry Pi. No face images were exported from the device:

- Train: 1,683 samples.
- Validation: 186 samples.
- Final test: 224 samples.
- All samples contain an aligned grayscale face crop and MediaPipe blendshape
  vector. The final test session was not used to choose weights.

Validation selected a lightweight fusion of 35% CNN probability and 65%
blendshape probability. Final results on the held-out personal test session:

| Pipeline | Accuracy | Macro-F1 |
|---|---:|---:|
| CNN FER | 35.27% | 30.31% |
| Blendshape linear classifier | 69.64% | 69.85% |
| CNN + blendshape fusion | 70.09% | 70.25% |

Temperature scaling (`T=2.07385`) was fitted on validation only. It preserves
the final labels and scores while preventing misleading 100% confidence. The
runtime automatically falls back to CNN-only inference if the fusion model or
blendshape output is unavailable.

Pi 5 smoke test with calibrated fusion:

- MediaPipe tracking: 12.9–15.0 FPS.
- CNN updates: 5.1–5.7 per second.
- Existing MQTT fields remain unchanged; fusion diagnostics are additive.

This is a personal calibration for the consenting participant, not evidence of
accuracy across the Vietnamese population. The coefficient model and biometric
dataset remain on the Pi.

## FER2013 standard-mode restoration

At the user's request, the production baseline was returned to the standard
FER2013 CNN path and all expression-specific rules were disabled. MediaPipe
continues to provide face tracking/alignment. The later agreement-gated mode
may reinforce confidence but is never allowed to override the CNN label.
Adaptive horizontal-flip TTA and temporal EMA remain enabled.

A second conservative experiment opened only the final residual block and
classifier while freezing all BatchNorm layers. None of its training epochs
beat the original validation checkpoint, so the safety checkpoint restored the
original CNN weights. The independent clean-test result therefore remains:

| Production FER2013 policy | Accuracy | Macro-F1 |
|---|---:|---:|
| Original CNN, one view | 65.14% | 62.55% |
| Original CNN, adaptive TTA | 66.30% | 63.66% |

Validation-only temperature calibration selected `T=0.926985`. It raises mean
confidence from approximately `0.720` to `0.750` without changing the predicted
class. The on-screen score may additionally rise with multi-frame agreement;
MQTT continues to expose the calibrated CNN probability separately.

## Agreement-gated hybrid mode

The production runtime now combines the standard FER2013 CNN with the personal
blendshape classifier only as a confidence reinforcement. CNN remains
authoritative. Fusion is applied at `70% CNN + 30% blendshape` only when:

- both branches predict the same label;
- face quality is at least `0.70`;
- pose quality is at least `0.65`;
- blendshape confidence is at least `0.40`; and
- the mixture increases confidence without changing the CNN label.

There are no expression-specific rules or forced `sad/neutral/happy` mappings.
On the held-out personal sessions, gated fusion changed zero labels and thus
preserved CNN accuracy/F1. It reinforced 56/186 validation samples and 45/224
test samples. Mean confidence gain on reinforced samples was `+0.0527` on
validation and `+0.0414` on test. NLL improved from `2.3999` to `2.2649` on
validation and from `3.3949` to `3.3584` on test; ECE increased slightly, so
the blendshape contribution remains capped at 30%.

Pi 5 smoke-test performance with gated fusion was approximately 10–12 tracking
FPS and 5–6 CNN updates/second. Missing model/features, disagreement, low face
quality, or excessive yaw all fall back automatically to CNN-only inference.

## Quality-gated soft fusion & Sad Prior Calibration (2026-09-28)

To resolve the issue where subtle personal sad expressions (such as downturned
mouth/pout `mouthPucker` / `mouthShrugLower`) were suppressed by CNN's web-domain
bias toward neutral/angry, the pipeline was upgraded to Quality-Gated Soft
Fusion (70% CNN + 30% Blendshape) with a `1.30x` Bayesian class prior weight for
`sad`:

- **Gating condition**: Soft fusion applies when `face_quality >= 0.70`,
  `pose >= 0.65`, and peak blendshape confidence `>= 0.40`. Otherwise, it falls
  back to CNN-only inference.
- **Sad prior**: `SAD_PRIOR_WEIGHT = 1.30` balances CNN class under-representation
  without introducing manual heuristics or hard thresholding.

### Validation metrics (186 samples)
- Accuracy: `40.32%` → **`46.24%`** (`+5.92%`)
- Macro-F1: `33.16%` → **`38.20%`** (`+5.04%`)
- Sad Recall: `40.00%` → **`64.00%`** (`+24.00%`)
- NLL: `2.2649` → **`1.8736`**

### Held-out test metrics (224 samples)
- Accuracy: `35.27%` → **`47.77%`** (`+12.50%`)
- Macro-F1: `30.31%` → **`45.53%`** (`+15.22%`)
- Sad Recall: `19.35%` → **`45.16%`** (`+25.81%`, 2.3x higher)
- NLL: `3.3584` → **`1.9959`**
- ECE: `0.2550` → **`0.0955`** (dramatically reduced miscalibration)

