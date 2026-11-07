"""Audit FER2013, evaluate the original FER CNN, and fine-tune it safely.

The original CNN architecture and label order are preserved. The script never
modifies the source dataset: conflicting duplicates and train/test leakage are
filtered in memory and recorded in the output report.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
from collections import Counter, defaultdict
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
# TensorFlow 2.21 + oneDNN can terminate on the first full-network backward
# pass for this legacy HDF5 SeparableConv2D graph on native Windows.
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")

import numpy as np
import tensorflow as tf
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import train_test_split
from sklearn.utils.class_weight import compute_class_weight


LABELS = ("angry", "disgust", "fear", "happy", "sad", "surprise", "neutral")
LABEL_TO_INDEX = {label: index for index, label in enumerate(LABELS)}
IMAGE_SIZE = (64, 64)
SEED = 20260927


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=Path(__file__).resolve().parents[1] / "dataset")
    parser.add_argument("--base-model", type=Path, default=Path(__file__).with_name("fer_original.hdf5"))
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).with_name("trained_model"))
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--head-epochs", type=int, default=3)
    parser.add_argument("--fine-epochs", type=int, default=15)
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def audit_and_clean(dataset: Path):
    records = []
    hashes = defaultdict(list)
    for split in ("train", "test"):
        for label in LABELS:
            for path in sorted((dataset / split / label).glob("*.jpg")):
                record = {"path": path, "split": split, "label": label, "hash": sha256(path)}
                records.append(record)
                hashes[record["hash"]].append(record)

    conflicting_hashes = {
        digest for digest, group in hashes.items() if len({item["label"] for item in group}) > 1
    }
    test_hashes = {
        item["hash"] for item in records if item["split"] == "test" and item["hash"] not in conflicting_hashes
    }

    clean = {"train": [], "test": []}
    seen = {"train": set(), "test": set()}
    removed = Counter()
    for item in records:
        if item["hash"] in conflicting_hashes:
            removed["label_conflict"] += 1
            continue
        if item["split"] == "train" and item["hash"] in test_hashes:
            removed["train_test_leak"] += 1
            continue
        if item["hash"] in seen[item["split"]]:
            removed[f"duplicate_{item['split']}"] += 1
            continue
        seen[item["split"]].add(item["hash"])
        clean[item["split"]].append(item)

    audit = {
        "source_images": len(records),
        "source_counts": dict(Counter(f"{item['split']}/{item['label']}" for item in records)),
        "unique_hashes": len(hashes),
        "conflicting_hash_groups": len(conflicting_hashes),
        "cross_split_leak_groups": sum(
            1 for group in hashes.values() if len({item["split"] for item in group}) > 1
        ),
        "removed": dict(removed),
        "clean_counts": {
            split: dict(Counter(item["label"] for item in clean[split])) for split in clean
        },
    }
    return clean, audit


def decode_image(path, label):
    image = tf.io.decode_jpeg(tf.io.read_file(path), channels=1)
    image = tf.image.resize(image, IMAGE_SIZE, antialias=True)
    image = tf.cast(image, tf.float32) / 127.5 - 1.0
    return image, label


def make_dataset(records, batch_size, training=False):
    paths = [str(item["path"]) for item in records]
    labels = [LABEL_TO_INDEX[item["label"]] for item in records]
    dataset = tf.data.Dataset.from_tensor_slices((paths, labels))
    if training:
        dataset = dataset.shuffle(min(len(records), 20000), seed=SEED, reshuffle_each_iteration=True)
    dataset = dataset.map(decode_image, num_parallel_calls=tf.data.AUTOTUNE)
    return dataset.batch(batch_size).prefetch(tf.data.AUTOTUNE)


def evaluate(model, dataset):
    y_true = np.concatenate([labels.numpy() for _, labels in dataset])
    probabilities = model.predict(dataset, verbose=0)
    y_pred = probabilities.argmax(axis=1)
    report = classification_report(
        y_true,
        y_pred,
        labels=list(range(len(LABELS))),
        target_names=LABELS,
        output_dict=True,
        zero_division=0,
    )
    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro")),
        "report": report,
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=list(range(len(LABELS)))).tolist(),
    }, y_true, probabilities


def select_threshold(y_true, probabilities):
    best = None
    neutral_index = LABEL_TO_INDEX["neutral"]
    raw_pred = probabilities.argmax(axis=1)
    confidence = probabilities.max(axis=1)
    for threshold in np.arange(0.30, 0.711, 0.01):
        pred = np.where(confidence >= threshold, raw_pred, neutral_index)
        score = f1_score(y_true, pred, average="macro")
        candidate = (float(score), -abs(float(threshold) - 0.45), float(threshold))
        if best is None or candidate > best:
            best = candidate
    return {"threshold": round(best[2], 2), "validation_macro_f1": best[0]}


def write_confusion_matrix(path: Path, matrix):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["actual/predicted", *LABELS])
        for label, row in zip(LABELS, matrix):
            writer.writerow([label, *row])


def main():
    args = parse_args()
    random.seed(SEED)
    np.random.seed(SEED)
    tf.random.set_seed(SEED)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    clean, audit = audit_and_clean(args.dataset)
    train_records, val_records = train_test_split(
        clean["train"],
        test_size=0.10,
        random_state=SEED,
        stratify=[item["label"] for item in clean["train"]],
    )
    test_records = clean["test"]
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    print(f"train={len(train_records)} val={len(val_records)} test={len(test_records)}")

    train_ds = make_dataset(train_records, args.batch_size, training=True)
    val_ds = make_dataset(val_records, args.batch_size)
    test_ds = make_dataset(test_records, args.batch_size)

    model = tf.keras.models.load_model(args.base_model, compile=False)
    baseline, _, _ = evaluate(model, test_ds)
    print(f"BASELINE accuracy={baseline['accuracy']:.4f} macro_f1={baseline['macro_f1']:.4f}")

    # Camera/domain robustness augmentation. Geometry stays conservative because
    # MediaPipe already aligns faces before the unchanged FER preprocessing.
    augmentation = tf.keras.Sequential(
        [
            tf.keras.layers.RandomFlip("horizontal", seed=SEED),
            tf.keras.layers.RandomRotation(0.035, fill_mode="reflect", seed=SEED + 1),
            tf.keras.layers.RandomTranslation(0.04, 0.04, fill_mode="reflect", seed=SEED + 2),
            tf.keras.layers.RandomContrast(0.18, seed=SEED + 3),
            tf.keras.layers.RandomBrightness(0.12, value_range=(-1.0, 1.0), seed=SEED + 4),
            tf.keras.layers.GaussianNoise(0.035, seed=SEED + 5),
        ],
        name="camera_robust_augmentation",
    )
    inputs = tf.keras.Input(shape=(64, 64, 1), name="training_input")
    outputs = model(augmentation(inputs))
    training_model = tf.keras.Model(inputs, outputs, name="fer_adam_finetune")

    train_labels = np.array([LABEL_TO_INDEX[item["label"]] for item in train_records])
    weights = compute_class_weight("balanced", classes=np.arange(len(LABELS)), y=train_labels)
    class_weight = {index: float(min(weight, 5.0)) for index, weight in enumerate(weights)}
    print("class_weight", class_weight)

    checkpoint = args.output_dir / "best.weights.h5"
    callbacks = [
        tf.keras.callbacks.ModelCheckpoint(
            checkpoint, monitor="val_accuracy", mode="max", save_best_only=True, save_weights_only=True
        ),
        tf.keras.callbacks.EarlyStopping(
            monitor="val_accuracy", mode="max", patience=4, restore_best_weights=True
        ),
        tf.keras.callbacks.ReduceLROnPlateau(
            monitor="val_loss", factor=0.5, patience=2, min_lr=1e-6
        ),
        tf.keras.callbacks.CSVLogger(args.output_dir / "training_history.csv", append=True),
    ]

    # Phase 1: adapt only the original classifier head.
    for layer in model.layers:
        layer.trainable = layer.name == "conv2d_7"
    training_model.compile(
        optimizer=tf.keras.optimizers.Adam(2e-4),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    training_model.fit(
        train_ds,
        validation_data=val_ds,
        epochs=args.head_epochs,
        class_weight=class_weight,
        callbacks=callbacks,
        verbose=2,
    )

    # Optional phase 2: low-LR fine-tuning, retaining the exact architecture.
    # Set --fine-epochs 0 on native Windows when legacy SeparableConv2D training
    # is too slow; the classifier-head adaptation above is still a valid and
    # deliberately conservative fine-tune of the original CNN.
    if args.fine_epochs > 0:
        for layer in model.layers:
            layer.trainable = True
        training_model.compile(
            optimizer=tf.keras.optimizers.Adam(3e-5),
            loss="sparse_categorical_crossentropy",
            metrics=["accuracy"],
        )
        training_model.fit(
            train_ds,
            validation_data=val_ds,
            initial_epoch=args.head_epochs,
            epochs=args.head_epochs + args.fine_epochs,
            class_weight=class_weight,
            callbacks=callbacks,
            verbose=2,
        )
    training_model.load_weights(checkpoint)

    # Save only the original FER network; augmentation is training-only.
    h5_path = args.output_dir / "emotion_model_adam.hdf5"
    tflite_path = args.output_dir / "emotion_model_adam.tflite"
    model.save(h5_path, include_optimizer=False)
    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    tflite_path.write_bytes(converter.convert())

    validation, y_val, val_probabilities = evaluate(model, val_ds)
    final_test, _, _ = evaluate(model, test_ds)
    threshold = select_threshold(y_val, val_probabilities)
    write_confusion_matrix(args.output_dir / "confusion_matrix.csv", final_test["confusion_matrix"])
    result = {
        "labels": LABELS,
        "seed": SEED,
        "audit": audit,
        "splits": {"train": len(train_records), "validation": len(val_records), "test": len(test_records)},
        "class_weight": class_weight,
        "base_model_sha256": sha256(args.base_model),
        "trained_hdf5_sha256": sha256(h5_path),
        "trained_tflite_sha256": sha256(tflite_path),
        "baseline_test": baseline,
        "validation": validation,
        "final_test": final_test,
        "recommended_confidence": threshold,
        "limitations": [
            "FER2013 does not include reliable ethnicity or nationality metadata.",
            "Vietnamese-domain accuracy requires a separate, consented, labeled Vietnamese test set.",
        ],
    }
    (args.output_dir / "metrics.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"FINAL accuracy={final_test['accuracy']:.4f} macro_f1={final_test['macro_f1']:.4f} "
        f"threshold={threshold['threshold']:.2f}"
    )


if __name__ == "__main__":
    main()
