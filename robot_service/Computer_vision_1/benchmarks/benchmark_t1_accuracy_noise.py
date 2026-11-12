"""Tier-1 Offline Accuracy & ImageNet-C-inspired Noise Robustness Benchmark.

Evaluates Facial Emotion Recognition (FER), Gated Blendshape Fusion, and SFace Verification
under baseline clean conditions and ImageNet-C-inspired synthetic corruptions (Motion Blur, Brightness,
Low Contrast, Gaussian Noise) to quantify environmental robustness for ADAM robot.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Optional, Sequence

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import cv2
import mediapipe as mp
import numpy as np

import emotion_detection as runtime
from face_identity import FaceIdentity


FER_LABELS = ["neutral", "happy", "sad", "angry", "surprise", "fear", "disgust"]


def apply_motion_blur(image: np.ndarray, severity: int = 1) -> np.ndarray:
    """Simulate motion blur caused by robot base locomotion or camera panning."""
    severity = max(1, min(5, int(severity)))
    size = [5, 9, 13, 17, 21][severity - 1]
    kernel = np.zeros((size, size), dtype=np.float32)
    kernel[int((size - 1) / 2), :] = np.ones(size, dtype=np.float32)
    kernel = kernel / size
    return cv2.filter2D(image, -1, kernel)


def apply_brightness(image: np.ndarray, factor: float = 0.5) -> np.ndarray:
    """Simulate low light (factor < 1.0) or glare/overexposure (factor > 1.0)."""
    factor = max(0.0, float(factor))
    adjusted = image.astype(np.float32) * factor
    return np.clip(adjusted, 0.0, 255.0).astype(np.uint8)


def apply_gaussian_noise(
    image: np.ndarray, sigma: float = 20.0, seed: Optional[int] = None
) -> np.ndarray:
    """Simulate sensor shot noise in low-light environments with reproducible seed."""
    sigma = max(0.0, float(sigma))
    rng = np.random.default_rng(seed)
    noise = rng.normal(0.0, sigma, image.shape)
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
    all_seen = set(y_true).union(set(y_pred))
    unexpected = [l for l in all_seen if l not in effective_labels]
    if unexpected:
        if "other" not in effective_labels:
            effective_labels.append("other")

    label_to_idx = {name: i for i, name in enumerate(effective_labels)}
    num_classes = len(effective_labels)

    conf_matrix = np.zeros((num_classes, num_classes), dtype=np.int32)
    correct = 0
    total = len(y_true)

    for yt, yp in zip(y_true, y_pred):
        target_label = yt if yt in label_to_idx else "other"
        pred_label = yp if yp in label_to_idx else "other"
        if target_label == pred_label:
            correct += 1
        t_idx = label_to_idx[target_label]
        p_idx = label_to_idx[pred_label]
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
        if name != "other":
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
) -> dict:
    """Compute verification operating points: TAR @ FAR=1% and FAR=0.1% for SFace cosine similarities.

    Uses exact sorted score thresholds. Raises ValueError if genuine or impostor pairs are missing.
    """
    sims = np.asarray(similarities, dtype=np.float64)
    labels = np.asarray(matches, dtype=bool)

    if len(sims) == 0:
        raise ValueError("Cannot compute ROC on empty similarity list")

    genuine_scores = sims[labels]
    impostor_scores = sims[~labels]

    if len(genuine_scores) == 0 or len(impostor_scores) == 0:
        raise ValueError(
            f"Need both genuine (>0) and impostor (>0) pairs for ROC calculation. "
            f"Got genuine={len(genuine_scores)}, impostor={len(impostor_scores)}"
        )

    # Use unique sorted scores for exact step-wise ROC
    thresholds = np.sort(np.unique(sims))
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

    # TAR at FAR <= 1% (0.01) - requires at least 100 impostor pairs to be statistically valid
    if len(impostor_scores) >= 100:
        mask_1pct = fars <= 0.01
        tar_1pct = float(np.max(tars[mask_1pct])) if np.any(mask_1pct) else 0.0
        tar_1pct_note = "Valid (N >= 100)"
    else:
        tar_1pct = None
        tar_1pct_note = f"Insufficient impostor sample size (N={len(impostor_scores)} < 100)"

    # TAR at FAR <= 0.1% (0.001) - requires at least 1000 impostor pairs to be statistically valid
    if len(impostor_scores) >= 1000:
        mask_01pct = fars <= 0.001
        tar_01pct = float(np.max(tars[mask_01pct])) if np.any(mask_01pct) else 0.0
        tar_01pct_note = "Valid (N >= 1000)"
    else:
        tar_01pct = None
        tar_01pct_note = f"Insufficient impostor sample size (N={len(impostor_scores)} < 1000)"

    best_idx = int(np.argmax(accuracies))

    return {
        "n_genuine": len(genuine_scores),
        "n_impostor": len(impostor_scores),
        "tar_at_far_1pct": round(tar_1pct, 4) if tar_1pct is not None else None,
        "tar_at_far_1pct_note": tar_1pct_note,
        "tar_at_far_01pct": round(tar_01pct, 4) if tar_01pct is not None else None,
        "tar_at_far_01pct_note": tar_01pct_note,
        "best_threshold_empirical": round(float(thresholds[best_idx]), 4),
        "best_accuracy_empirical": round(float(accuracies[best_idx]), 4),
        "tuning_note": "Evaluated on single verification set without separate tuning split; threshold is empirical optimum.",
    }


def evaluate_sface_verification_directory(
    dataset_dir: str | Path,
    max_images_per_person: int = 5,
    alignment_mode: str = "production_mediapipe",
) -> dict:
    """Evaluate SFace verification ROC curve using exact production pipeline (MediaPipe landmarks + alignCrop + quality gate).

    Supported alignment_modes:
      - 'production_mediapipe': Runs MediaPipe Landmarker in static IMAGE mode, picks largest primary face, runs FaceIdentity.feature with alignCrop.
      - 'prealigned_112x112': For pre-aligned datasets strictly matching 112x112 resolution. Rejects non-112x112 images.
    """
    d_path = Path(dataset_dir)
    if not d_path.exists():
        raise FileNotFoundError(f"Identity dataset path does not exist: {dataset_dir}")

    face_id_module = FaceIdentity(
        model_path=runtime.BASE_DIR / "face_recognition_sface_2021dec.onnx"
    )
    if face_id_module.recognizer is None:
        raise RuntimeError("SFace recognizer model could not be loaded.")

    static_landmarker = None
    if alignment_mode == "production_mediapipe":
        # Static IMAGE mode ensures completely independent per-image inference without cross-image ROI tracking drift
        base_options = mp.tasks.BaseOptions(model_asset_path=str(runtime.MEDIAPIPE_MODEL))
        options = mp.tasks.vision.FaceLandmarkerOptions(
            base_options=base_options,
            running_mode=mp.tasks.vision.RunningMode.IMAGE,
            num_faces=runtime.MAX_TRACKED_FACES,
            min_face_detection_confidence=0.5,
            min_face_presence_confidence=0.5,
        )
        static_landmarker = mp.tasks.vision.FaceLandmarker.create_from_options(options)

    person_dirs = sorted([p for p in d_path.iterdir() if p.is_dir()])
    person_features: dict[str, list[np.ndarray]] = {}

    total_evaluated = 0
    total_skipped = 0
    skipped_reasons: dict[str, int] = {
        "cannot_read": 0,
        "no_face_detected": 0,
        "low_quality": 0,
        "invalid_resolution": 0,
        "extraction_error": 0,
    }

    try:
        for p_dir in person_dirs:
            img_paths = sorted(p_dir.glob("*.jpg")) + sorted(p_dir.glob("*.png"))
            features = []
            for img_path in img_paths[:max_images_per_person]:
                total_evaluated += 1
                img = cv2.imread(str(img_path))
                if img is None:
                    total_skipped += 1
                    skipped_reasons["cannot_read"] += 1
                    continue

                feat_vector = None
                if alignment_mode == "production_mediapipe" and static_landmarker is not None:
                    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                    mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
                    det_result = static_landmarker.detect(mp_img)

                    if not det_result.face_landmarks:
                        total_skipped += 1
                        skipped_reasons["no_face_detected"] += 1
                        continue

                    h, w = img.shape[:2]
                    # Select largest primary face to prevent false identity swaps on multi-person images
                    best_landmarks = None
                    best_area = -1.0
                    best_box = (0, 0, 1, 1)

                    for candidate_landmarks in det_result.face_landmarks:
                        xs = np.array([pt.x * w for pt in candidate_landmarks])
                        ys = np.array([pt.y * h for pt in candidate_landmarks])
                        x1 = max(0.0, float(xs.min()))
                        y1 = max(0.0, float(ys.min()))
                        x2 = min(w - 1.0, float(xs.max()))
                        y2 = min(h - 1.0, float(ys.max()))
                        area = max(0.0, x2 - x1) * max(0.0, y2 - y1)
                        if area > best_area:
                            best_area = area
                            best_landmarks = candidate_landmarks
                            best_box = (
                                int(round(x1)),
                                int(round(y1)),
                                max(1, int(round(x2)) - int(round(x1))),
                                max(1, int(round(y2)) - int(round(y1))),
                            )

                    if best_landmarks is None:
                        total_skipped += 1
                        skipped_reasons["no_face_detected"] += 1
                        continue

                    eye_r = runtime.MediaPipeFaceTracker._point(best_landmarks, runtime.MediaPipeFaceTracker.RIGHT_EYE, w, h)
                    eye_l = runtime.MediaPipeFaceTracker._point(best_landmarks, runtime.MediaPipeFaceTracker.LEFT_EYE, w, h)
                    quality, metrics = runtime.MediaPipeFaceTracker._quality(img, best_box, best_box, best_landmarks, eye_r, eye_l, w, h)

                    try:
                        feat_vector = face_id_module.feature(
                            frame=img,
                            landmarks=best_landmarks,
                            box=best_box,
                            quality=quality if metrics["pose"] >= 0.65 else 0.0,
                        )
                    except Exception:
                        total_skipped += 1
                        skipped_reasons["extraction_error"] += 1
                        continue

                    if feat_vector is None:
                        total_skipped += 1
                        skipped_reasons["low_quality"] += 1
                        continue

                elif alignment_mode == "prealigned_112x112":
                    if img.shape[0] != 112 or img.shape[1] != 112:
                        total_skipped += 1
                        skipped_reasons["invalid_resolution"] += 1
                        continue
                    try:
                        feat_vector = face_id_module.recognizer.feature(img).ravel()
                    except Exception:
                        total_skipped += 1
                        skipped_reasons["extraction_error"] += 1
                        continue
                else:
                    raise ValueError(f"Unknown alignment_mode: {alignment_mode}")

                if feat_vector is not None:
                    norm = float(np.linalg.norm(feat_vector))
                    if norm > 1e-6:
                        features.append(feat_vector / norm)

            if features:
                person_features[p_dir.name] = features
    finally:
        if static_landmarker is not None:
            static_landmarker.close()

    # Generate genuine and impostor similarity pairs
    similarities: list[float] = []
    matches: list[bool] = []

    names = list(person_features.keys())
    for i, name1 in enumerate(names):
        feats1 = person_features[name1]
        # Genuine pairs within same identity
        for a in range(len(feats1)):
            for b in range(a + 1, len(feats1)):
                sim = float(feats1[a] @ feats1[b])
                similarities.append(sim)
                matches.append(True)

        # Impostor pairs across different identities
        for j in range(i + 1, len(names)):
            name2 = names[j]
            feats2 = person_features[name2]
            for f1 in feats1:
                for f2 in feats2:
                    sim = float(f1 @ f2)
                    similarities.append(sim)
                    matches.append(False)

    report = compute_verification_roc(similarities, matches)
    report["pairs"] = [(round(float(s), 4), bool(m)) for s, m in zip(similarities, matches)]
    report["alignment_mode"] = alignment_mode
    report["n_images_evaluated"] = total_evaluated
    report["n_images_skipped"] = total_skipped
    report["skipped_reasons"] = skipped_reasons
    return report


def run_t1_benchmark(
    dataset_dir: str | Path,
    identity_dataset_dir: Optional[str | Path] = None,
    out_dir: Optional[str | Path] = None,
    max_samples: int = 100,
    alignment_mode: str = "production_mediapipe",
) -> dict:
    """Run complete T1 accuracy and noise degradation evaluation.

    Strictly requires genuine image datasets; raises FileNotFoundError or ValueError
    if data is missing (preventing synthetic placeholder fabrications).
    """
    if not dataset_dir:
        raise ValueError("Must provide dataset_dir containing real FER image datasets.")

    d_path = Path(dataset_dir)
    if not d_path.exists():
        raise FileNotFoundError(f"Dataset directory not found: '{dataset_dir}'.")

    detector = runtime.FER(
        cascade_file=str(runtime.BASE_DIR / "haarcascade_frontalface_default.xml"),
        mtcnn=False,
    )

    out_p = Path(out_dir) if out_dir else Path.cwd() / "benchmark_t1_results"
    out_p.mkdir(parents=True, exist_ok=True)

    samples: list[tuple[np.ndarray, str]] = []
    for label_dir in sorted(d_path.iterdir()):
        if label_dir.is_dir() and label_dir.name in FER_LABELS:
            img_files = sorted(label_dir.glob("*.jpg")) + sorted(label_dir.glob("*.png"))
            for img_p in img_files[: max(1, max_samples // len(FER_LABELS))]:
                img = cv2.imread(str(img_p))
                if img is not None:
                    samples.append((img, label_dir.name))

    if not samples:
        raise ValueError(
            f"No valid image files found in '{dataset_dir}'. "
            f"Expected subdirectories named after FER labels: {FER_LABELS}"
        )

    corruption_suite = {
        "clean_baseline": lambda img: img,
        "motion_blur_sev1": lambda img: apply_motion_blur(img, severity=1),
        "motion_blur_sev3": lambda img: apply_motion_blur(img, severity=3),
        "low_light_0.5x": lambda img: apply_brightness(img, factor=0.5),
        "bright_glare_1.5x": lambda img: apply_brightness(img, factor=1.5),
        "low_contrast_0.5x": lambda img: apply_contrast(img, factor=0.5),
        "sensor_noise_sigma20": lambda img: apply_gaussian_noise(img, sigma=20.0, seed=42),
    }

    results = {}
    for condition_name, corrupt_fn in corruption_suite.items():
        y_true = []
        y_pred = []
        for img, label in samples:
            corrupted = corrupt_fn(img.copy())
            h, w = corrupted.shape[:2]
            box = (0, 0, w, h)
            probs, _ = runtime.classify_with_adaptive_tta(detector, corrupted, box)
            # If no facial probabilities could be extracted, record explicit 'no_prediction' label
            # rather than biasing accuracy and neutral_rate towards 'neutral'
            pred = max(probs, key=probs.get) if probs else "no_prediction"
            y_true.append(label)
            y_pred.append(pred)

        results[condition_name] = compute_classification_metrics(y_true, y_pred)

    # Optional SFace ROC verification
    sface_report = None
    if identity_dataset_dir:
        sface_report = evaluate_sface_verification_directory(
            dataset_dir=identity_dataset_dir,
            alignment_mode=alignment_mode,
        )

    combined_report = {
        "emotion_robustness": results,
        "sface_verification": sface_report,
    }

    report_path = out_p / "t1_robustness_report.json"
    report_path.write_text(json.dumps(combined_report, indent=2), encoding="utf-8")
    return combined_report


def main():
    parser = argparse.ArgumentParser(description="ADAM Robot Tier-1 Offline Accuracy & Noise Robustness")
    parser.add_argument("--dataset-dir", type=str, required=True, help="Path to FER image dataset folder")
    parser.add_argument("--identity-dataset-dir", type=str, default=None, help="Optional path to SFace identity dataset")
    parser.add_argument("--alignment-mode", type=str, default="production_mediapipe", choices=["production_mediapipe", "prealigned_112x112"], help="SFace alignment pipeline mode")
    parser.add_argument("--out-dir", type=str, default="benchmark_t1_results", help="Directory for output reports")
    parser.add_argument("--max-samples", type=int, default=100, help="Max image samples to evaluate")
    args = parser.parse_args()

    print("===========================================================")
    print(" ADAM ROBOT TIER-1 ACCURACY & NOISE ROBUSTNESS BENCHMARK")
    print("===========================================================")
    report = run_t1_benchmark(
        dataset_dir=args.dataset_dir,
        identity_dataset_dir=args.identity_dataset_dir,
        out_dir=args.out_dir,
        max_samples=args.max_samples,
        alignment_mode=args.alignment_mode,
    )

    print("\nRobustness Degradation Summary:")
    print(f"{'Condition':<25} | {'Accuracy':<10} | {'Macro-F1':<10} | {'Neutral Rate':<12}")
    print("-" * 65)
    for cond, m in report["emotion_robustness"].items():
        print(f"{cond:<25} | {m['accuracy']:<10.4f} | {m['macro_f1']:<10.4f} | {m['neutral_rate']:<12.4f}")

    if report["sface_verification"]:
        print("\nSFace ROC Verification Summary:")
        print(f"  - Alignment Mode: {report['sface_verification'].get('alignment_mode')}")
        print(f"  - Images Evaluated: {report['sface_verification'].get('n_images_evaluated')}")
        print(f"  - Images Skipped: {report['sface_verification'].get('n_images_skipped')}")
        print(f"  - Genuine pairs: {report['sface_verification'].get('n_genuine')}")
        print(f"  - Impostor pairs: {report['sface_verification'].get('n_impostor')}")
        print(f"  - TAR @ FAR=1%: {report['sface_verification'].get('tar_at_far_1pct')}")
        print(f"  - TAR @ FAR=0.1%: {report['sface_verification'].get('tar_at_far_01pct')}")

    print(f"\nDetailed report saved to: {args.out_dir}/t1_robustness_report.json\n")


if __name__ == "__main__":
    main()
