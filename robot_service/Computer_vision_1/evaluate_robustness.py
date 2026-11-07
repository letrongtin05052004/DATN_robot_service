"""Compare the original and fine-tuned FER CNN under camera-like corruptions."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import tensorflow as tf
from sklearn.metrics import accuracy_score, f1_score

from train_fer import LABEL_TO_INDEX, audit_and_clean, decode_image


ROOT = Path(__file__).resolve().parent
DATASET = ROOT.parent / "dataset"
BATCH_SIZE = 128


def transform(image, label, variant):
    raw = (image + 1.0) * 0.5
    if variant == "dark":
        raw = raw * 0.55
    elif variant == "bright":
        raw = raw * 0.75 + 0.25
    elif variant == "low_contrast":
        raw = (raw - 0.5) * 0.5 + 0.5
    elif variant == "noise":
        raw = raw + tf.random.normal(tf.shape(raw), stddev=0.08, seed=20260927)
    raw = tf.clip_by_value(raw, 0.0, 1.0)
    return raw * 2.0 - 1.0, label


def dataset(records, variant):
    paths = [str(item["path"]) for item in records]
    labels = [LABEL_TO_INDEX[item["label"]] for item in records]
    ds = tf.data.Dataset.from_tensor_slices((paths, labels)).map(
        decode_image, num_parallel_calls=tf.data.AUTOTUNE
    )
    if variant != "clean":
        ds = ds.map(lambda x, y: transform(x, y, variant), num_parallel_calls=tf.data.AUTOTUNE)
    return ds.batch(BATCH_SIZE).prefetch(tf.data.AUTOTUNE)


def score(model, ds):
    truth = np.concatenate([labels.numpy() for _, labels in ds])
    predicted = model.predict(ds, verbose=0).argmax(axis=1)
    return {
        "accuracy": float(accuracy_score(truth, predicted)),
        "macro_f1": float(f1_score(truth, predicted, average="macro")),
    }


def main():
    clean, _ = audit_and_clean(DATASET)
    models = {
        "original": tf.keras.models.load_model(ROOT / "fer_original.hdf5", compile=False),
        "fine_tuned": tf.keras.models.load_model(
            ROOT / "trained_model" / "emotion_model_adam.hdf5", compile=False
        ),
    }
    result = {}
    for variant in ("clean", "dark", "bright", "low_contrast", "noise"):
        ds = dataset(clean["test"], variant)
        result[variant] = {name: score(model, ds) for name, model in models.items()}
        print(variant, result[variant])
    (ROOT / "trained_model" / "robustness.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
