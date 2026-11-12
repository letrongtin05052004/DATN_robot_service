"""Tier-1 Offline Accuracy & ImageNet-C Noise Robustness Benchmark.

Evaluates Facial Emotion Recognition (FER), Gated Blendshape Fusion, and SFace Verification
under baseline clean conditions and synthetic ImageNet-C corruptions (Motion Blur, Brightness,
Low Contrast, Gaussian Noise) to quantify environmental robustness for ADAM robot.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional, Sequence

import cv2
import numpy as np


FER_LABELS = ["neutral", "happy", "sad", "angry", "surprise", "fear", "disgust"]


def apply_motion_blur(image: np.ndarray, severity: int = 1) -> np.ndarray:
    """Simulate motion blur caused by robot base locomotion or camera panning."""
    severity = max(1, min(5, int(severity)))
    size = [5, 9, 13, 17, 21][severity - 1]
    kernel = np.zeros((size, size), dtype=np.float32)
    # Horizontal motion blur
    kernel[int((size - 1) / 2), :] = np.ones(size, dtype=np.float32)
    kernel = kernel / size
    return cv2.filter2D(image, -1, kernel)


def apply_brightness(image: np.ndarray, factor: float = 0.5) -> np.ndarray:
    """Simulate low light (factor < 1.0) or glare/overexposure (factor > 1.0)."""
    factor = max(0.0, float(factor))
    adjusted = image.astype(np.float32) * factor
    return np.clip(adjusted, 0.0, 255.0).astype(np.uint8)


def apply_gaussian_noise(image: np.ndarray, sigma: float = 20.0) -> np.ndarray:
    """Simulate sensor shot noise in low-light environments."""
    sigma = max(0.0, float(sigma))
    noise = np.random.normal(0.0, sigma, image.shape)
    noisy = image.astype(np.float32) + noise
    return np.clip(noisy, 0.0, 255.0).astype(np.uint8)


def apply_contrast(image: np.ndarray, factor: float = 0.5) -> np.ndarray:
    """Simulate low dynamic range / flat lighting."""
    factor = max(0.0, float(factor))
    f_img = image.astype(np.float32)
    mean_val = np.mean(f_img)
    adjusted = (f_img - mean_val) * factor + mean_val
    return np.clip(adjusted, 0.0, 255.0).astype(np.uint8)


def compute_classification_metrics(
    y_true: Sequence[str],
    y_pred: Sequence[str],
    labels: Optional[Sequence[str]] = None,
) -> dict:
    """Calculate multi-class Accuracy, Macro-F1, per-class F1, Confusion Matrix, and Neutral Rate."""
    if not y_true or not y_pred:
        return {
            "samples": 0,
            "accuracy": 0.0,
            "macro_f1": 0.0,
            "neutral_rate": 0.0,
            "per_class": {},
            "confusion_matrix": {},
        }

    effective_labels = list(labels or FER_LABELS)
    label_to_idx = {name: i for i, name in enumerate(effective_labels)}
    num_classes = len(effective_labels)

    conf_matrix = np.zeros((num_classes, num_classes), dtype=np.int32)
    correct = 0
    total = len(y_true)

    for yt, yp in zip(y_true, y_pred):
        if yt == yp:
            correct += 1
        t_idx = label_to_idx.get(yt)
        p_idx = label_to_idx.get(yp)
        if t_idx is not None and p_idx is not None:
            conf_matrix[t_idx, p_idx] += 1

    accuracy = correct / max(1, total)

    per_class = {}
    f1_scores = []
    for i, name in enumerate(effective_labels):
        tp = float(conf_matrix[i, i])
        fp = float(np.sum(conf_matrix[:, i]) - tp)
        fn = float(np.sum(conf_matrix[i, :]) - tp)

        precision = tp / max(1e-6, tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / max(1e-6, tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2.0 * precision * recall) / max(1e-6, precision + recall) if (precision + recall) > 0 else 0.0

        per_class[name] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "support": int(np.sum(conf_matrix[i, :])),
        }
        f1_scores.append(f1)

    macro_f1 = float(np.mean(f1_scores)) if f1_scores else 0.0
    neutral_count = sum(1 for yp in y_pred if yp == "neutral")
    neutral_rate = neutral_count / max(1, total)

    cm_dict = {
        name: {col: int(conf_matrix[i, j]) for j, col in enumerate(effective_labels)}
        for i, name in enumerate(effective_labels)
    }

    return {
        "samples": total,
        "accuracy": round(accuracy, 4),
        "macro_f1": round(macro_f1, 4),
        "neutral_rate": round(neutral_rate, 4),
        "per_class": per_class,
        "confusion_matrix": cm_dict,
    }


def compute_verification_roc(
    similarities: Sequence[float],
    matches: Sequence[bool],
    threshold_steps: int = 200,
) -> dict:
    """Compute verification operating points: TAR @ FAR=1% and FAR=0.1% for SFace cosine similarities."""
    sims = np.asarray(similarities, dtype=np.float64)
    labels = np.asarray(matches, dtype=bool)

    if len(sims) == 0:
        return {
            "tar_at_far_1pct": 0.0,
            "tar_at_far_01pct": 0.0,
            "best_threshold": 0.5,
            "best_accuracy": 0.0,
        }

    genuine_scores = sims[labels]
    impostor_scores = sims[~labels]

    if len(genuine_scores) == 0 or len(impostor_scores) == 0:
        return {
            "tar_at_far_1pct": 1.0 if len(genuine_scores) > 0 else 0.0,
            "tar_at_far_01pct": 1.0 if len(genuine_scores) > 0 else 0.0,
            "best_threshold": 0.5,
            "best_accuracy": 1.0,
        }

    thresholds = np.linspace(0.0, 1.0, threshold_steps)
    tars = []
    fars = []
    accuracies = []

    for t in thresholds:
        tar = np.mean(genuine_scores >= t)
        far = np.mean(impostor_scores >= t)
        tars.append(tar)
        fars.append(far)
        acc = (np.sum(genuine_scores >= t) + np.sum(impostor_scores < t)) / len(sims)
        accuracies.append(acc)

    tars = np.array(tars)
    fars = np.array(fars)
    accuracies = np.array(accuracies)

    # TAR at FAR <= 1% (0.01)
    mask_1pct = fars <= 0.01
    tar_1pct = float(np.max(tars[mask_1pct])) if np.any(mask_1pct) else 0.0

    # TAR at FAR <= 0.1% (0.001)
    mask_01pct = fars <= 0.001
    tar_01pct = float(np.max(tars[mask_01pct])) if np.any(mask_01pct) else 0.0

    best_idx = int(np.argmax(accuracies))

    return {
        "tar_at_far_1pct": round(tar_1pct, 4),
        "tar_at_far_01pct": round(tar_01pct, 4),
        "best_threshold": round(float(thresholds[best_idx]), 4),
        "best_accuracy": round(float(accuracies[best_idx]), 4),
    }
