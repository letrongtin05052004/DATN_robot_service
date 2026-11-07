import json
from pathlib import Path

import numpy as np

import emotion_detection as runtime
import train_blendshape_fusion as training


def evaluate(session, detector, fusion):
    names = list(fusion.feature_names)
    features, truth, images, _ = training.load_session(session, names)
    rows = [json.loads(line) for line in (session / "metadata.jsonl").read_text(encoding="utf-8").splitlines()]
    cnn = training.cnn_probabilities(detector, images)
    gated = []
    applied = agreement = changed = 0
    confidence_gain = []
    for cnn_row, feature_row, row in zip(cnn, features, rows):
        cnn_dict = runtime.calibrate_fer_probabilities(dict(zip(training.LABELS, cnn_row)))
        blendshapes = dict(zip(names, feature_row))
        pose = float(row.get("quality_metrics", {}).get("pose", 1.0))
        quality = float(row.get("face_quality", 1.0))
        fused, blend, used = fusion.apply(cnn_dict, blendshapes, pose, quality)
        gated.append([fused[label] for label in training.LABELS])
        cnn_label = max(cnn_dict, key=cnn_dict.get)
        blend_label = max(blend, key=blend.get)
        fused_label = max(fused, key=fused.get)
        agreement += int(cnn_label == blend_label)
        applied += int(used)
        changed += int(cnn_label != fused_label)
        confidence_gain.append(max(fused.values()) - max(cnn_dict.values()))
    gated = np.asarray(gated)
    calibrated_cnn = np.asarray([
        [runtime.calibrate_fer_probabilities(dict(zip(training.LABELS, row)))[label]
         for label in training.LABELS]
        for row in cnn
    ])
    cnn_metrics = training.metrics(truth, calibrated_cnn)
    gated_metrics = training.metrics(truth, gated)
    return {
        "samples": len(rows),
        "cnn_accuracy": round(cnn_metrics["accuracy"], 4),
        "cnn_macro_f1": round(cnn_metrics["macro_f1"], 4),
        "gated_accuracy": round(gated_metrics["accuracy"], 4),
        "gated_macro_f1": round(gated_metrics["macro_f1"], 4),
        "cnn_nll": round(cnn_metrics["negative_log_likelihood"], 4),
        "gated_nll": round(gated_metrics["negative_log_likelihood"], 4),
        "cnn_ece": round(cnn_metrics["expected_calibration_error"], 4),
        "gated_ece": round(gated_metrics["expected_calibration_error"], 4),
        "agreement_count": agreement,
        "fusion_applied_count": applied,
        "label_changes": changed,
        "mean_confidence_gain": round(float(np.mean(confidence_gain)), 4),
        "mean_applied_gain": round(
            float(np.mean([gain for gain in confidence_gain if gain > 0])), 4
        ) if applied else 0.0,
    }


base = Path.cwd()
fusion = runtime.BlendshapeFusion(base / "blendshape_fusion.json")
detector = training.FER(use_tflite=True)
sessions = sorted(
    path for path in (base / "dataset_vietnamese").glob("session_*")
    if (path / "metadata.jsonl").exists()
)
print(json.dumps({
    "validation": evaluate(sessions[1], detector, fusion),
    "test": evaluate(sessions[2], detector, fusion),
}, indent=2))
