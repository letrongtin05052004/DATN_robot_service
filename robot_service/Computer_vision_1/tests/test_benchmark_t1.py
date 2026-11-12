from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import pytest

from benchmarks.benchmark_t1_accuracy_noise import (
    apply_brightness,
    apply_contrast,
    apply_gaussian_noise,
    apply_motion_blur,
    compute_classification_metrics,
    compute_verification_roc,
    run_t1_benchmark,
)


def test_imagenet_c_corruptions_preserve_shape_and_dtype():
    img = np.random.randint(0, 256, (64, 64, 3), dtype=np.uint8)

    blurred = apply_motion_blur(img, severity=3)
    assert blurred.shape == img.shape
    assert blurred.dtype == np.uint8

    darkened = apply_brightness(img, factor=0.5)
    assert darkened.shape == img.shape
    assert darkened.dtype == np.uint8
    assert np.mean(darkened) <= np.mean(img)

    brightened = apply_brightness(img, factor=1.5)
    assert brightened.shape == img.shape
    assert brightened.dtype == np.uint8
    assert np.mean(brightened) >= np.mean(img)

    noisy1 = apply_gaussian_noise(img, sigma=20.0, seed=42)
    noisy2 = apply_gaussian_noise(img, sigma=20.0, seed=42)
    assert np.array_equal(noisy1, noisy2)  # Seed gives exact reproducibility

    contrasted = apply_contrast(img, factor=0.5)
    assert contrasted.shape == img.shape
    assert contrasted.dtype == np.uint8


def test_compute_classification_metrics():
    labels = ["neutral", "happy", "sad", "angry", "surprise", "fear", "disgust"]
    y_true = ["neutral", "neutral", "happy", "happy", "sad", "angry"]
    y_pred = ["neutral", "sad",     "happy", "happy", "sad", "happy"]

    # Total: 6 samples, 4 correct -> Accuracy = 4/6 = 0.6667
    metrics = compute_classification_metrics(y_true, y_pred, labels=labels)

    assert metrics["accuracy"] == pytest.approx(4 / 6, abs=0.01)
    assert 0.0 <= metrics["macro_f1"] <= 1.0
    assert "confusion_matrix" in metrics
    assert "neutral_rate" in metrics
    # Neutral count in prediction: 1 out of 6
    assert metrics["neutral_rate"] == pytest.approx(1 / 6, abs=0.01)


def test_compute_classification_metrics_handles_unexpected_labels():
    y_true = ["neutral", "confused"]  # 'confused' is unexpected
    y_pred = ["neutral", "neutral"]

    metrics = compute_classification_metrics(y_true, y_pred)
    assert "other" in metrics["per_class"]
    assert metrics["samples"] == 2


def test_compute_verification_roc():
    # 5 genuine pairs (matches=True) with high similarity
    # 5 impostor pairs (matches=False) with low similarity
    similarities = [0.85, 0.80, 0.78, 0.90, 0.60,  0.20, 0.15, 0.30, 0.25, 0.40]
    matches =      [True, True, True, True, True,  False, False, False, False, False]

    roc = compute_verification_roc(similarities, matches)
    assert "tar_at_far_1pct" in roc
    assert 0.0 <= roc["tar_at_far_1pct"] <= 1.0
    assert "best_threshold_empirical" in roc
    # Less than 1000 impostors -> tar_at_far_01pct must be None
    assert roc["tar_at_far_01pct"] is None
    assert "Insufficient" in roc["tar_at_far_01pct_note"]


def test_compute_verification_roc_raises_on_missing_pairs():
    # Missing impostor pairs must raise ValueError
    with pytest.raises(ValueError):
        compute_verification_roc([0.8, 0.9], [True, True])

    # Missing genuine pairs must raise ValueError
    with pytest.raises(ValueError):
        compute_verification_roc([0.1, 0.2], [False, False])


def test_run_t1_benchmark_synthetic(tmp_path):
    results = run_t1_benchmark(dataset_dir=None, out_dir=tmp_path / "t1_res", max_samples=7)
    assert "clean_baseline" in results
    assert "motion_blur_sev1" in results
    assert "accuracy" in results["clean_baseline"]
    assert (tmp_path / "t1_res" / "t1_robustness_report.json").exists()
