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

    noisy = apply_gaussian_noise(img, sigma=20.0)
    assert noisy.shape == img.shape
    assert noisy.dtype == np.uint8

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


def test_compute_verification_roc():
    # 5 genuine pairs (matches=True) with high similarity
    # 5 impostor pairs (matches=False) with low similarity
    similarities = [0.85, 0.80, 0.78, 0.90, 0.60,  0.20, 0.15, 0.30, 0.25, 0.40]
    matches =      [True, True, True, True, True,  False, False, False, False, False]

    roc = compute_verification_roc(similarities, matches)
    assert "tar_at_far_1pct" in roc
    assert "tar_at_far_01pct" in roc
    assert "best_threshold" in roc
    assert 0.0 <= roc["tar_at_far_1pct"] <= 1.0
