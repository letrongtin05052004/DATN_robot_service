"""Train and evaluate a lightweight CNN + MediaPipe blendshape fusion on Pi.

All face images remain on the Raspberry Pi. The exported JSON contains only
feature normalization and linear model coefficients, never images/landmarks.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

try:
    from fer import FER
except ImportError:
    from fer.fer import FER


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "dataset_vietnamese"
OUTPUT = BASE_DIR / "blendshape_fusion.json"
LABELS = ("angry", "disgust", "fear", "happy", "sad", "surprise", "neutral")
LABEL_TO_INDEX = {label: index for index, label in enumerate(LABELS)}
SEED = 20260928


def load_session(path: Path, feature_names=None):
    rows = [json.loads(line) for line in (path / "metadata.jsonl").read_text(encoding="utf-8").splitlines()]
    if feature_names is None:
        feature_names = sorted({name for row in rows for name in row["blendshapes"]})
    features = np.asarray(
        [[float(row["blendshapes"].get(name, 0.0)) for name in feature_names] for row in rows],
        dtype=np.float32,
    )
    labels = np.asarray([LABEL_TO_INDEX[row["label"]] for row in rows], dtype=np.int64)
    images = []
    for row in rows:
        image = cv2.imread(str(path / row["image"]), cv2.IMREAD_GRAYSCALE)
        if image is None:
            raise RuntimeError(f"Cannot read {path / row['image']}")
        image = cv2.resize(image, (64, 64), interpolation=cv2.INTER_AREA)
        images.append(image.astype(np.float32) / 127.5 - 1.0)
    return features, labels, np.asarray(images), feature_names


def softmax(logits):
    logits = logits - logits.max(axis=1, keepdims=True)
    values = np.exp(logits)
    return values / values.sum(axis=1, keepdims=True)


def metrics(truth, probabilities):
    predicted = probabilities.argmax(axis=1)
    matrix = np.zeros((len(LABELS), len(LABELS)), dtype=np.int64)
    for actual, prediction in zip(truth, predicted):
        matrix[actual, prediction] += 1
    f1_scores = []
    per_class = {}
    for index, label in enumerate(LABELS):
        tp = matrix[index, index]
        fp = matrix[:, index].sum() - tp
        fn = matrix[index, :].sum() - tp
        precision = tp / max(1, tp + fp)
        recall = tp / max(1, tp + fn)
        f1 = 2 * precision * recall / max(1e-12, precision + recall)
        f1_scores.append(f1)
        per_class[label] = {"precision": precision, "recall": recall, "f1": f1, "support": int(matrix[index].sum())}
    confidence = probabilities.max(axis=1)
    correct = (predicted == truth).astype(np.float64)
    nll = -np.log(np.clip(probabilities[np.arange(len(truth)), truth], 1e-9, 1.0)).mean()
    ece = 0.0
    for lower in np.linspace(0.0, 0.9, 10):
        mask = (confidence >= lower) & (confidence < lower + 0.1)
        if mask.any():
            ece += mask.mean() * abs(correct[mask].mean() - confidence[mask].mean())
    return {
        "accuracy": float((predicted == truth).mean()),
        "macro_f1": float(np.mean(f1_scores)),
        "mean_confidence": float(confidence.mean()),
        "negative_log_likelihood": float(nll),
        "expected_calibration_error": float(ece),
        "per_class": per_class,
        "confusion_matrix": matrix.tolist(),
    }


def temperature_scale(probabilities, temperature):
    logits = np.log(np.clip(probabilities, 1e-9, 1.0)) / temperature
    return softmax(logits)


def train_linear(x, y, regularization, epochs=1800, learning_rate=0.035):
    rng = np.random.default_rng(SEED)
    weights = rng.normal(0.0, 0.005, size=(x.shape[1], len(LABELS)))
    bias = np.zeros(len(LABELS), dtype=np.float64)
    counts = np.bincount(y, minlength=len(LABELS)).astype(np.float64)
    class_weight = len(y) / (len(LABELS) * np.maximum(counts, 1.0))
    sample_weight = class_weight[y]
    one_hot = np.eye(len(LABELS))[y]
    mw = np.zeros_like(weights); vw = np.zeros_like(weights)
    mb = np.zeros_like(bias); vb = np.zeros_like(bias)
    beta1, beta2 = 0.9, 0.999
    for step in range(1, epochs + 1):
        probabilities = softmax(x @ weights + bias)
        error = (probabilities - one_hot) * sample_weight[:, None] / len(y)
        gradient_w = x.T @ error + regularization * weights
        gradient_b = error.sum(axis=0)
        mw = beta1 * mw + (1 - beta1) * gradient_w
        vw = beta2 * vw + (1 - beta2) * gradient_w * gradient_w
        mb = beta1 * mb + (1 - beta1) * gradient_b
        vb = beta2 * vb + (1 - beta2) * gradient_b * gradient_b
        weights -= learning_rate * (mw / (1 - beta1**step)) / (np.sqrt(vw / (1 - beta2**step)) + 1e-8)
        bias -= learning_rate * (mb / (1 - beta1**step)) / (np.sqrt(vb / (1 - beta2**step)) + 1e-8)
    return weights, bias


def cnn_probabilities(detector, images):
    return detector._classify_emotions(images).astype(np.float64)


def main():
    sessions = [path for path in sorted(DATA_DIR.glob("session_*")) if (path / "metadata.jsonl").exists() and (path / "metadata.jsonl").stat().st_size]
    if len(sessions) != 3:
        raise SystemExit(f"Expected exactly 3 non-empty sessions, found {len(sessions)}")
    train_path, validation_path, test_path = sessions
    train_x, train_y, train_images, feature_names = load_session(train_path)
    validation_x, validation_y, validation_images, _ = load_session(validation_path, feature_names)
    test_x, test_y, test_images, _ = load_session(test_path, feature_names)
    mean = train_x.mean(axis=0)
    scale = train_x.std(axis=0)
    scale[scale < 1e-6] = 1.0
    train_z = (train_x - mean) / scale
    validation_z = (validation_x - mean) / scale
    test_z = (test_x - mean) / scale

    detector = FER(use_tflite=True)
    train_cnn = cnn_probabilities(detector, train_images)
    validation_cnn = cnn_probabilities(detector, validation_images)
    test_cnn = cnn_probabilities(detector, test_images)

    best = None
    for regularization in (0.0001, 0.001, 0.01, 0.1, 1.0):
        weights, bias = train_linear(train_z, train_y, regularization)
        validation_blendshape = softmax(validation_z @ weights + bias)
        for cnn_weight in np.arange(0.0, 1.001, 0.05):
            fused = cnn_weight * validation_cnn + (1.0 - cnn_weight) * validation_blendshape
            score = metrics(validation_y, fused)
            candidate = (score["macro_f1"], score["accuracy"], cnn_weight, -regularization, weights, bias, score)
            if best is None or candidate[:4] > best[:4]:
                best = candidate

    _, _, cnn_weight, negative_regularization, weights, bias, validation_metrics = best
    validation_blendshape = softmax(validation_z @ weights + bias)
    test_blendshape = softmax(test_z @ weights + bias)
    validation_fused_uncalibrated = cnn_weight * validation_cnn + (1.0 - cnn_weight) * validation_blendshape
    test_fused_uncalibrated = cnn_weight * test_cnn + (1.0 - cnn_weight) * test_blendshape
    temperatures = np.geomspace(0.5, 25.0, 100)
    temperature = min(
        temperatures,
        key=lambda value: metrics(
            validation_y, temperature_scale(validation_fused_uncalibrated, value)
        )["negative_log_likelihood"],
    )
    validation_fused = temperature_scale(validation_fused_uncalibrated, temperature)
    test_fused = temperature_scale(test_fused_uncalibrated, temperature)
    result = {
        "version": 1,
        "labels": LABELS,
        "feature_names": feature_names,
        "mean": mean.tolist(),
        "scale": scale.tolist(),
        "weights": weights.tolist(),
        "bias": bias.tolist(),
        "cnn_weight": float(cnn_weight),
        "blendshape_weight": float(1.0 - cnn_weight),
        "fusion_temperature": float(temperature),
        "regularization": float(-negative_regularization),
        "sessions": {"train": train_path.name, "validation": validation_path.name, "test": test_path.name},
        "counts": {
            "train": dict(Counter(LABELS[index] for index in train_y)),
            "validation": dict(Counter(LABELS[index] for index in validation_y)),
            "test": dict(Counter(LABELS[index] for index in test_y)),
        },
        "metrics": {
            "validation_cnn": metrics(validation_y, validation_cnn),
            "validation_blendshape": metrics(validation_y, validation_blendshape),
            "validation_fused_uncalibrated": metrics(validation_y, validation_fused_uncalibrated),
            "validation_fused": metrics(validation_y, validation_fused),
            "test_cnn": metrics(test_y, test_cnn),
            "test_blendshape": metrics(test_y, test_blendshape),
            "test_fused_uncalibrated": metrics(test_y, test_fused_uncalibrated),
            "test_fused": metrics(test_y, test_fused),
        },
        "scope": "Personal calibration for the consenting participant; not a Vietnamese-population benchmark.",
    }
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "output": str(OUTPUT),
        "cnn_weight": result["cnn_weight"],
        "blendshape_weight": result["blendshape_weight"],
        "fusion_temperature": result["fusion_temperature"],
        "validation": {
            key: {metric: round(value[metric], 4) for metric in ("accuracy", "macro_f1")}
            for key, value in result["metrics"].items() if key.startswith("validation")
        },
        "test": {
            key: {metric: round(value[metric], 4) for metric in ("accuracy", "macro_f1")}
            for key, value in result["metrics"].items() if key.startswith("test")
        },
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
