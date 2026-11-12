from __future__ import annotations

import json
from pathlib import Path
import cv2
import numpy as np
import pytest

from benchmarks.benchmark_t1_accuracy_noise import (
    apply_brightness,
    apply_contrast,
    apply_gaussian_noise,
    apply_motion_blur,
    compute_classification_metrics,
    compute_verification_roc,
    evaluate_sface_verification_directory,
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

    metrics = compute_classification_metrics(y_true, y_pred, labels=labels)

    assert metrics["accuracy"] == pytest.approx(4 / 6, abs=0.01)
    assert 0.0 <= metrics["macro_f1"] <= 1.0
    assert "confusion_matrix" in metrics
    assert "neutral_rate" in metrics
    assert metrics["neutral_rate"] == pytest.approx(1 / 6, abs=0.01)


def test_compute_classification_metrics_handles_unexpected_labels():
    y_true = ["neutral", "confused"]  # 'confused' is unexpected
    y_pred = ["neutral", "neutral"]

    metrics = compute_classification_metrics(y_true, y_pred)
    assert "other" in metrics["per_class"]
    assert metrics["samples"] == 2


def test_compute_verification_roc_statistical_guards():
    # Only 5 impostors -> insufficient sample size (< 100 for 1%, < 1000 for 0.1%)
    similarities = [0.85, 0.80, 0.78, 0.90, 0.60,  0.20, 0.15, 0.30, 0.25, 0.40]
    matches =      [True, True, True, True, True,  False, False, False, False, False]

    roc = compute_verification_roc(similarities, matches)
    assert roc["tar_at_far_1pct"] is None
    assert "Insufficient" in roc["tar_at_far_1pct_note"]
    assert roc["tar_at_far_01pct"] is None
    assert "Insufficient" in roc["tar_at_far_01pct_note"]

    # Provide 120 impostors -> tar_at_far_1pct is valid
    genuine_sims = list(np.random.uniform(0.7, 0.95, size=20))
    impostor_sims = list(np.random.uniform(0.1, 0.45, size=120))
    sims = genuine_sims + impostor_sims
    labels = [True] * len(genuine_sims) + [False] * len(impostor_sims)

    roc_large = compute_verification_roc(sims, labels)
    assert roc_large["tar_at_far_1pct"] is not None
    assert 0.0 <= roc_large["tar_at_far_1pct"] <= 1.0
    assert "Valid" in roc_large["tar_at_far_1pct_note"]
    assert roc_large["tar_at_far_01pct"] is None  # Still < 1000


def test_compute_verification_roc_raises_on_missing_pairs():
    with pytest.raises(ValueError):
        compute_verification_roc([0.8, 0.9], [True, True])

    with pytest.raises(ValueError):
        compute_verification_roc([0.1, 0.2], [False, False])


def test_run_t1_benchmark_raises_on_missing_dataset(tmp_path):
    with pytest.raises(ValueError):
        run_t1_benchmark(dataset_dir="")

    with pytest.raises(FileNotFoundError):
        run_t1_benchmark(dataset_dir=tmp_path / "non_existent_folder")

    empty_dir = tmp_path / "empty_dir"
    empty_dir.mkdir()
    with pytest.raises(ValueError):
        run_t1_benchmark(dataset_dir=empty_dir)


def test_run_t1_benchmark_executes_on_real_images(tmp_path):
    dataset_dir = tmp_path / "fer_dataset"
    for label in ["neutral", "happy"]:
        l_dir = dataset_dir / label
        l_dir.mkdir(parents=True)
        for i in range(2):
            img = np.full((64, 64, 3), 128, dtype=np.uint8)
            cv2.imwrite(str(l_dir / f"sample_{i}.jpg"), img)

    out_dir = tmp_path / "results"
    report = run_t1_benchmark(dataset_dir=dataset_dir, out_dir=out_dir, max_samples=4)

    assert "emotion_robustness" in report
    assert "clean_baseline" in report["emotion_robustness"]
    assert (out_dir / "t1_robustness_report.json").exists()


def test_evaluate_sface_verification_directory_prealigned(tmp_path):
    ident_dir = tmp_path / "sface_dataset"
    for person in ["person_1", "person_2"]:
        p_dir = ident_dir / person
        p_dir.mkdir(parents=True)
        for i in range(2):
            # Create valid 112x112 synthetic face crop
            img = np.full((112, 112, 3), 150, dtype=np.uint8)
            cv2.imwrite(str(p_dir / f"img_{i}.jpg"), img)

    report = evaluate_sface_verification_directory(
        dataset_dir=ident_dir,
        max_images_per_person=2,
        alignment_mode="prealigned_112x112",
    )

    assert report["alignment_mode"] == "prealigned_112x112"
    assert report["n_images_evaluated"] == 4
    assert report["n_images_skipped"] == 0
    assert "n_genuine" in report
    assert "n_impostor" in report
    assert report["n_genuine"] > 0
    assert report["n_impostor"] > 0


def test_evaluate_sface_verification_directory_production_mediapipe_real_face(tmp_path):
    import shutil
    try:
        import matplotlib
        real_img_src = Path(matplotlib.get_data_path()) / "sample_data/grace_hopper.jpg"
    except Exception:
        real_img_src = Path(__file__).resolve().parent.parent / ".venv/lib/python3.12/site-packages/matplotlib/mpl-data/sample_data/grace_hopper.jpg"

    if not real_img_src.exists():
        pytest.fail(f"Required real face test fixture not found: {real_img_src}")

    distinct_face_src = Path(__file__).resolve().parent / "fixtures/obama.jpg"
    if not distinct_face_src.exists():
        pytest.fail(f"Required distinct real face fixture not found: {distinct_face_src}")

    ident_dir = tmp_path / "sface_real_dataset"
    p1 = ident_dir / "grace_hopper"
    p1.mkdir(parents=True)
    p2 = ident_dir / "barack_obama"
    p2.mkdir(parents=True)

    # Person A: 2 images of Grace Hopper (original + horizontally mirrored)
    shutil.copy(str(real_img_src), str(p1 / "img1.jpg"))
    img_bgr = cv2.imread(str(real_img_src))
    cv2.imwrite(str(p1 / "img2.jpg"), cv2.flip(img_bgr, 1))

    # Person B: Genuine distinct public-domain human face (Barack Obama official portrait)
    shutil.copy(str(distinct_face_src), str(p2 / "img1.jpg"))

    report = evaluate_sface_verification_directory(
        dataset_dir=ident_dir,
        max_images_per_person=2,
        alignment_mode="production_mediapipe",
    )

    assert report["alignment_mode"] == "production_mediapipe"
    assert report["n_images_evaluated"] == 3
    assert report["n_images_skipped"] == 0
    assert report["n_genuine"] == 1
    assert report["n_impostor"] == 2
    assert "best_threshold_empirical" in report

    # Verify genuine vs impostor score distribution rigor
    gen_scores = [s for s, is_g in report["pairs"] if is_g]
    imp_scores = [s for s, is_g in report["pairs"] if not is_g]
    assert len(gen_scores) == 1
    assert len(imp_scores) == 2

    # Genuine similarity must be strictly greater than any impostor similarity
    assert min(gen_scores) > max(imp_scores)

    # Impostors must be well below standard SFace recognition threshold (~0.363)
    assert max(imp_scores) < 0.363

    # Empirical accuracy is 100% on distinct identities
    assert report["best_accuracy_empirical"] == 1.0
