"""Conservative FER2013 fine-tuning that never selects below the original model.

The CNN architecture, input preprocessing, and seven-class label order remain
unchanged. Only the final residual block and classifier may update; all batch
normalization statistics stay frozen for stable Raspberry Pi inference.
"""

from __future__ import annotations

import argparse
import json
import os
import random
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")

import numpy as np
import tensorflow as tf
from sklearn.model_selection import train_test_split

import train_fer as base


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=Path(__file__).resolve().parents[1] / "dataset")
    parser.add_argument("--base-model", type=Path, default=Path(__file__).with_name("fer_original.hdf5"))
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).with_name("trained_model_v2"))
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--epochs", type=int, default=10)
    return parser.parse_args()


def probabilities_with_adaptive_tta(model, dataset, margin_threshold=0.12):
    truths, outputs = [], []
    tta_count = 0
    for images, labels in dataset:
        probabilities = model(images, training=False).numpy()
        ordered = np.sort(probabilities, axis=1)
        ambiguous = ordered[:, -1] - ordered[:, -2] < margin_threshold
        if ambiguous.any():
            flipped = tf.image.flip_left_right(tf.boolean_mask(images, ambiguous))
            probabilities[ambiguous] = 0.5 * (
                probabilities[ambiguous] + model(flipped, training=False).numpy()
            )
            tta_count += int(ambiguous.sum())
        truths.append(labels.numpy())
        outputs.append(probabilities)
    return np.concatenate(truths), np.concatenate(outputs), tta_count


def metrics_from_probabilities(truth, probabilities):
    predicted = probabilities.argmax(axis=1)
    from sklearn.metrics import accuracy_score, f1_score

    return {
        "accuracy": float(accuracy_score(truth, predicted)),
        "macro_f1": float(f1_score(truth, predicted, average="macro")),
        "mean_confidence": float(probabilities.max(axis=1).mean()),
    }


def temperature_calibration(truth, probabilities):
    log_probabilities = np.log(np.clip(probabilities, 1e-9, 1.0))
    best = None
    for temperature in np.geomspace(0.5, 3.0, 120):
        logits = log_probabilities / temperature
        logits -= logits.max(axis=1, keepdims=True)
        scaled = np.exp(logits)
        scaled /= scaled.sum(axis=1, keepdims=True)
        nll = float(-np.log(np.clip(scaled[np.arange(len(truth)), truth], 1e-9, 1.0)).mean())
        candidate = (nll, float(temperature), scaled)
        if best is None or candidate[0] < best[0]:
            best = candidate
    nll, temperature, scaled = best
    return {
        "temperature": temperature,
        "negative_log_likelihood": nll,
        "mean_confidence": float(scaled.max(axis=1).mean()),
    }


def main():
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    random.seed(base.SEED)
    np.random.seed(base.SEED)
    tf.random.set_seed(base.SEED)

    clean, audit = base.audit_and_clean(args.dataset)
    train_records, validation_records = train_test_split(
        clean["train"],
        test_size=0.10,
        random_state=base.SEED,
        stratify=[item["label"] for item in clean["train"]],
    )
    train_ds = base.make_dataset(train_records, args.batch_size, training=True)
    validation_ds = base.make_dataset(validation_records, args.batch_size)
    test_ds = base.make_dataset(clean["test"], args.batch_size)

    loaded = tf.keras.models.load_model(args.base_model, compile=False)
    model = tf.keras.models.clone_model(loaded)
    model.set_weights(loaded.get_weights())
    del loaded

    baseline_validation, _, _ = base.evaluate(model, validation_ds)
    baseline_test, _, _ = base.evaluate(model, test_ds)
    print("baseline_validation", baseline_validation["accuracy"], baseline_validation["macro_f1"])
    print("baseline_test", baseline_test["accuracy"], baseline_test["macro_f1"])

    trainable_names = {"separable_conv2d_7", "separable_conv2d_8", "conv2d_6", "conv2d_7"}
    for layer in model.layers:
        layer.trainable = layer.name in trainable_names
        if isinstance(layer, tf.keras.layers.BatchNormalization):
            layer.trainable = False

    augmentation = tf.keras.Sequential(
        [
            tf.keras.layers.RandomFlip("horizontal", seed=base.SEED),
            tf.keras.layers.RandomRotation(0.02, fill_mode="reflect", seed=base.SEED + 1),
            tf.keras.layers.RandomTranslation(0.025, 0.025, fill_mode="reflect", seed=base.SEED + 2),
            tf.keras.layers.RandomContrast(0.10, seed=base.SEED + 3),
            tf.keras.layers.RandomBrightness(0.06, value_range=(-1.0, 1.0), seed=base.SEED + 4),
            tf.keras.layers.GaussianNoise(0.015, seed=base.SEED + 5),
        ]
    )
    augmented_train_ds = train_ds.map(
        lambda images, labels: (augmentation(images, training=True), labels),
        num_parallel_calls=tf.data.AUTOTUNE,
    ).prefetch(tf.data.AUTOTUNE)

    checkpoint = args.output_dir / "best.weights.h5"
    model.save_weights(checkpoint)
    model.compile(
        optimizer=tf.keras.optimizers.AdamW(learning_rate=1e-5, weight_decay=1e-5),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    callbacks = [
        tf.keras.callbacks.ModelCheckpoint(
            checkpoint,
            monitor="val_accuracy",
            mode="max",
            save_best_only=True,
            save_weights_only=True,
            initial_value_threshold=baseline_validation["accuracy"],
        ),
        tf.keras.callbacks.EarlyStopping(
            monitor="val_accuracy", mode="max", patience=3, restore_best_weights=False
        ),
        tf.keras.callbacks.ReduceLROnPlateau(
            monitor="val_loss", factor=0.5, patience=2, min_lr=1e-7
        ),
        tf.keras.callbacks.CSVLogger(args.output_dir / "training_history.csv"),
    ]
    model.fit(
        augmented_train_ds,
        validation_data=validation_ds,
        epochs=args.epochs,
        callbacks=callbacks,
        verbose=2,
    )
    model.load_weights(checkpoint)

    validation, _, _ = base.evaluate(model, validation_ds)
    final_test, _, _ = base.evaluate(model, test_ds)
    validation_truth, validation_tta, validation_tta_count = probabilities_with_adaptive_tta(
        model, validation_ds
    )
    test_truth, test_tta, test_tta_count = probabilities_with_adaptive_tta(model, test_ds)
    validation_tta_metrics = metrics_from_probabilities(validation_truth, validation_tta)
    test_tta_metrics = metrics_from_probabilities(test_truth, test_tta)
    calibration = temperature_calibration(validation_truth, validation_tta)

    hdf5_path = args.output_dir / "emotion_model_fer2013_v2.hdf5"
    tflite_path = args.output_dir / "emotion_model_fer2013_v2.tflite"
    model.save(hdf5_path, include_optimizer=False)
    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    tflite_path.write_bytes(converter.convert())

    result = {
        "labels": base.LABELS,
        "audit": audit,
        "splits": {
            "train": len(train_records),
            "validation": len(validation_records),
            "test": len(clean["test"]),
        },
        "trainable_layers": sorted(trainable_names),
        "baseline_validation": baseline_validation,
        "baseline_test": baseline_test,
        "candidate_validation": validation,
        "candidate_test": final_test,
        "candidate_validation_adaptive_tta": validation_tta_metrics,
        "candidate_test_adaptive_tta": test_tta_metrics,
        "adaptive_tta_counts": {
            "validation": validation_tta_count,
            "test": test_tta_count,
        },
        "validation_temperature_calibration": calibration,
        "sha256": {
            "hdf5": base.sha256(hdf5_path),
            "tflite": base.sha256(tflite_path),
        },
    }
    (args.output_dir / "metrics.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({
        "baseline_test": {
            "accuracy": baseline_test["accuracy"],
            "macro_f1": baseline_test["macro_f1"],
        },
        "candidate_test": {
            "accuracy": final_test["accuracy"],
            "macro_f1": final_test["macro_f1"],
        },
        "candidate_test_adaptive_tta": test_tta_metrics,
        "calibration": calibration,
    }, indent=2))


if __name__ == "__main__":
    main()
