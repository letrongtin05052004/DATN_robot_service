#!/usr/bin/env python3
"""Smoke test and Pi 5 hardware verifier for Sony IMX500 hierarchical vision gating.

Pure Python stdlib + project modules only (no pytest dependency) so it executes
directly inside both Laptop and Raspberry Pi 5 virtual environments.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import resource
import sys
import time
from typing import Any, Callable, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
CV_DIR = REPO_ROOT / "Computer_vision_1"
if CV_DIR.is_dir() and str(CV_DIR) not in sys.path:
    sys.path.insert(0, str(CV_DIR))
elif (REPO_ROOT / "emotion_detection.py").is_file() and str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import numpy as np  # noqa: E402

import emotion_detection  # noqa: E402
from gaze_tracking import FaceTargetSelector, GazeSignalProcessor  # noqa: E402
from gesture_detector import GestureDetector  # noqa: E402
from imx500_gating import IMX500GatingController  # noqa: E402


REQUIRED_DETECTION_KEYS = frozenset(
    {
        "face_detected",
        "face_x",
        "face_y",
        "raw_face_x",
        "raw_face_y",
        "face_count",
        "vision_epoch",
        "identity_status",
        "face_ids",
        "gaze_updated",
        "captured_at_ms",
        "name",
        "emotion",
        "emotion_confidence",
        "emotion_probabilities",
        "raw_emotion",
        "raw_emotion_confidence",
        "raw_emotion_probabilities",
        "face_quality",
        "face_quality_ok",
        "fer_updated",
        "tta_used",
        "fusion_used",
        "fusion_agreement",
        "expression_guard_used",
        "gesture",
        "gesture_seq",
        "mouth_action_features",
    }
)


def validate_detection_payload(payload: dict[str, Any]) -> None:
    """Assert payload adheres strictly to the MQTT robot/vision/detections contract."""
    if not isinstance(payload, dict):
        raise AssertionError(f"Expected dict payload, got {type(payload).__name__}")
    missing = REQUIRED_DETECTION_KEYS - set(payload.keys())
    if missing:
        raise AssertionError(f"Payload missing required keys: {sorted(missing)}")
    if not isinstance(payload["face_detected"], bool):
        raise AssertionError("face_detected must be bool")
    if payload["emotion"] not in emotion_detection.EMOTION_LABELS:
        raise AssertionError(f"Invalid emotion label: {payload['emotion']!r}")
    probs = payload["emotion_probabilities"]
    if not isinstance(probs, dict) or set(probs.keys()) != set(emotion_detection.EMOTION_LABELS):
        raise AssertionError("emotion_probabilities keys mismatch EMOTION_LABELS")
    encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    if not encoded:
        raise AssertionError("Serialized payload is empty")


def validate_person_box_payload(payload: dict[str, Any]) -> None:
    """Assert person_box_payload adheres to the robot/vision/person_boxes contract."""
    required = {"target_box", "box_ratio", "confidence", "is_active", "reason", "captured_at_ms"}
    if not isinstance(payload, dict) or not required.issubset(payload.keys()):
        raise AssertionError(f"Invalid person_box_payload: {payload!r}")
    box = payload["target_box"]
    if not isinstance(box, list) or len(box) != 4 or not all(isinstance(v, int) for v in box):
        raise AssertionError(f"Invalid target_box in person_box_payload: {box!r}")
    json.dumps(payload, ensure_ascii=False, allow_nan=False)


class _TrackerSpyProxy:
    """Non-invasive proxy counting MediaPipe tracker.track invocations."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.track_calls = 0

    def track(self, *args: Any, **kwargs: Any) -> Any:
        self.track_calls += 1
        return self._inner.track(*args, **kwargs)

    def close(self) -> Any:
        if hasattr(self._inner, "close"):
            return self._inner.close()
        return None

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


class _FERSpyProxy:
    """Non-invasive proxy counting FER CNN detect_emotions invocations."""

    def __init__(self, inner: Any) -> None:
        self._inner = inner
        self.detect_calls = 0

    def detect_emotions(self, *args: Any, **kwargs: Any) -> Any:
        self.detect_calls += 1
        return self._inner.detect_emotions(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


class _SyntheticIdentity:
    def __init__(self, epoch: str = "synthetic-epoch-001") -> None:
        self.epoch = epoch

    def identify(self, features: list[Any], _now: float) -> tuple[str, list[str]]:
        return ("ok", ["person-1"] if features else [])


class _SyntheticTracker:
    def __init__(self) -> None:
        self.target_selector = FaceTargetSelector()
        self.identity = _SyntheticIdentity()
        self.track_calls = 0

    def track(self, frame: np.ndarray, _timestamp_ms: int):
        self.track_calls += 1
        box = (180, 90, 220, 220)
        aligned_box = (180, 90, 220, 220)
        quality = 0.89
        quality_metrics = {
            "size": 0.91,
            "sharpness": 0.87,
            "brightness": 0.88,
            "pose": 0.94,
        }
        extras = {
            "landmarks": [(290, 200)],
            "blendshapes": {
                "mouthSmileLeft": 0.78,
                "mouthSmileRight": 0.80,
                "jawOpen": 0.08,
            },
            "face_count": 1,
            "target_index": 0,
            "vision_epoch": self.identity.epoch,
            "identity_status": "ok",
            "face_ids": ["person-1"],
        }
        return box, frame.copy(), aligned_box, quality, quality_metrics, extras

    def close(self) -> None:
        pass


class _SyntheticFER:
    def __init__(self) -> None:
        self.calls = 0

    def detect_emotions(self, _frame: np.ndarray, face_rectangles=None):
        self.calls += 1
        rect = face_rectangles[0] if face_rectangles else (180, 90, 220, 220)
        return [
            {
                "box": rect,
                "emotions": {
                    "angry": 0.01,
                    "disgust": 0.01,
                    "fear": 0.01,
                    "happy": 0.88,
                    "sad": 0.02,
                    "surprise": 0.02,
                    "neutral": 0.05,
                },
            }
        ]


def run_synthetic_smoke() -> dict[str, Any]:
    """Run deterministic 3-phase (Idle -> Engaged -> Exit) gating verification."""
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    empty_meta = {"npu_active": True, "post_process_results": []}
    person_meta = {
        "npu_active": True,
        "post_process_results": [
            {"category": "person", "confidence": 0.91, "box": [140, 40, 240, 360]}
        ],
    }

    gating = IMX500GatingController(
        frame_size=(640, 480),
        min_confidence=0.55,
        min_box_ratio=0.06,
        min_dwell_seconds=0.5,
        hold_seconds=1.2,
        npu_active=True,
    )
    tracker = _SyntheticTracker()
    fer_detector = _SyntheticFER()
    smoother = emotion_detection.EmotionSmoother()
    gaze_processor = GazeSignalProcessor()
    gesture_detector = GestureDetector(smile_min_frames=1)
    state = emotion_detection.VisionRuntimeState()

    prev_show_window = emotion_detection.SHOW_WINDOW
    emotion_detection.SHOW_WINDOW = False
    try:
        # Phase 1: Idle (no person in NPU metadata across 1.25s)
        idle_times = [0.00, 0.20, 0.40, 0.60, 0.80, 1.05, 1.25]
        idle_published = 0
        idle_reasons: list[str] = []
        for t in idle_times:
            step = emotion_detection.process_vision_step(
                frame=frame,
                metadata=empty_meta,
                now=t,
                gating=gating,
                tracker=tracker,
                fer_detector=fer_detector,
                fusion=None,
                smoother=smoother,
                gaze_processor=gaze_processor,
                gesture_detector=gesture_detector,
                state=state,
                idle_mqtt_interval=1.0,
            )
            assert step["gated_idle"] is True, "Idle step must set gated_idle=True"
            idle_reasons.append(step["decision"].reason)
            if step["should_publish_detection"]:
                assert step["payload"] is not None
                validate_detection_payload(step["payload"])
                assert step["payload"]["face_detected"] is False
                idle_published += 1
            else:
                assert step["payload"] is None

        phase1_mp = tracker.track_calls
        phase1_cnn = fer_detector.calls
        assert phase1_mp == 0, f"Expected 0 MediaPipe calls in Phase 1 Idle, got {phase1_mp}"
        assert phase1_cnn == 0, f"Expected 0 CNN calls in Phase 1 Idle, got {phase1_cnn}"
        assert idle_published == 2, f"Expected 2 throttled MQTT idle publishes, got {idle_published}"

        # Phase 2: Dwell warmup -> Target Engaged -> Short Hold window
        engaged_schedule = [
            (1.50, person_meta),  # waiting_dwell_time (0.00s)
            (1.75, person_meta),  # waiting_dwell_time (0.25s < 0.50s)
            (2.05, person_meta),  # target_engaged (0.55s >= 0.50s)
            (2.25, person_meta),  # target_engaged
            (2.45, person_meta),  # target_engaged
            (2.65, person_meta),  # target_engaged (last_valid_at = 2.65)
            (3.10, empty_meta),   # holding_target (3.10 - 2.65 = 0.45s <= 1.20s)
        ]
        engaged_published = 0
        person_boxes_published = 0
        engaged_reasons: list[str] = []
        saw_active_face = False
        for t, meta in engaged_schedule:
            step = emotion_detection.process_vision_step(
                frame=frame,
                metadata=meta,
                now=t,
                gating=gating,
                tracker=tracker,
                fer_detector=fer_detector,
                fusion=None,
                smoother=smoother,
                gaze_processor=gaze_processor,
                gesture_detector=gesture_detector,
                state=state,
                idle_mqtt_interval=1.0,
            )
            engaged_reasons.append(step["decision"].reason)
            if step["person_box_payload"] is not None:
                validate_person_box_payload(step["person_box_payload"])
                person_boxes_published += 1
            if step["should_publish_detection"]:
                assert step["payload"] is not None
                validate_detection_payload(step["payload"])
                engaged_published += 1
                if step["payload"]["face_detected"]:
                    saw_active_face = True
                    assert step["payload"]["emotion"] == "happy"

        phase2_mp = tracker.track_calls - phase1_mp
        phase2_cnn = fer_detector.calls - phase1_cnn
        assert phase2_mp == 5, f"Expected 5 MediaPipe calls in Phase 2 Engaged, got {phase2_mp}"
        assert phase2_cnn > 0, f"Expected >0 CNN calls in Phase 2 Engaged, got {phase2_cnn}"
        assert saw_active_face is True, "Expected active face_detected=True payload in Phase 2"
        assert "waiting_dwell_time" in engaged_reasons
        assert "target_engaged" in engaged_reasons
        assert "holding_target" in engaged_reasons

        # Phase 3: Post-hold Exit (now - last_valid_at(2.65) > 1.20s hold_seconds)
        exit_times = [4.00, 4.20, 4.40, 4.60]
        exit_published = 0
        exit_reset_published = False
        exit_reasons: list[str] = []
        mp_before_exit = tracker.track_calls
        cnn_before_exit = fer_detector.calls

        for idx, t in enumerate(exit_times):
            step = emotion_detection.process_vision_step(
                frame=frame,
                metadata=empty_meta,
                now=t,
                gating=gating,
                tracker=tracker,
                fer_detector=fer_detector,
                fusion=None,
                smoother=smoother,
                gaze_processor=gaze_processor,
                gesture_detector=gesture_detector,
                state=state,
                idle_mqtt_interval=10.0,  # Long interval proves immediate transition reset publish
            )
            assert step["gated_idle"] is True, "Post-hold step must be gated_idle=True"
            exit_reasons.append(step["decision"].reason)
            if idx == 0:
                assert step["should_publish_detection"] is True
                assert step["payload"] is not None
                validate_detection_payload(step["payload"])
                assert step["payload"]["face_detected"] is False
                exit_reset_published = True
                exit_published += 1
            else:
                assert step["should_publish_detection"] is False
                assert step["payload"] is None

        phase3_mp = tracker.track_calls - mp_before_exit
        phase3_cnn = fer_detector.calls - cnn_before_exit
        assert phase3_mp == 0, f"Expected 0 MediaPipe calls in Phase 3 Exit, got {phase3_mp}"
        assert phase3_cnn == 0, f"Expected 0 CNN calls in Phase 3 Exit, got {phase3_cnn}"
        assert exit_reset_published is True
    finally:
        emotion_detection.SHOW_WINDOW = prev_show_window

    return {
        "mode": "synthetic",
        "passed": True,
        "total_npu_frames": state.npu_frame_count,
        "phases": {
            "idle": {
                "frames": len(idle_times),
                "mediapipe_calls": phase1_mp,
                "cnn_calls": phase1_cnn,
                "mqtt_published": idle_published,
                "reasons": idle_reasons,
            },
            "engaged": {
                "frames": len(engaged_schedule),
                "mediapipe_calls": phase2_mp,
                "cnn_calls": phase2_cnn,
                "mqtt_published": engaged_published,
                "person_boxes_published": person_boxes_published,
                "reasons": engaged_reasons,
            },
            "post_hold_exit": {
                "frames": len(exit_times),
                "mediapipe_calls": phase3_mp,
                "cnn_calls": phase3_cnn,
                "mqtt_published": exit_published,
                "exit_reset_published": exit_reset_published,
                "reasons": exit_reasons,
            },
        },
    }


def _extract_kpi_pair(cnn_kpi_ms: Any) -> Optional[tuple[float, float]]:
    if isinstance(cnn_kpi_ms, (tuple, list)) and len(cnn_kpi_ms) >= 2:
        d0, d1 = cnn_kpi_ms[0], cnn_kpi_ms[1]
        if (
            isinstance(d0, (int, float))
            and not isinstance(d0, bool)
            and isinstance(d1, (int, float))
            and not isinstance(d1, bool)
            and math.isfinite(float(d0))
            and math.isfinite(float(d1))
        ):
            return float(d0), float(d1)
    elif isinstance(cnn_kpi_ms, dict):
        d0 = cnn_kpi_ms.get("dnn_runtime_ms", cnn_kpi_ms.get("dnn_ms"))
        d1 = cnn_kpi_ms.get("dsp_runtime_ms", cnn_kpi_ms.get("dsp_ms"))
        if (
            isinstance(d0, (int, float))
            and not isinstance(d0, bool)
            and isinstance(d1, (int, float))
            and not isinstance(d1, bool)
            and math.isfinite(float(d0))
            and math.isfinite(float(d1))
        ):
            return float(d0), float(d1)
    return None


def _summarize_series(values: list[float]) -> Optional[dict[str, float]]:
    if not values:
        return None
    return {
        "mean": round(sum(values) / len(values), 3),
        "min": round(min(values), 3),
        "max": round(max(values), 3),
    }


def _cpu_total_seconds() -> tuple[float, float]:
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return float(usage.ru_utime), float(usage.ru_stime)


def run_hardware_smoke(
    frames: int = 60,
    *,
    camera_factory: Optional[Callable[[], Any]] = None,
    tracker_factory: Optional[Callable[[], Any]] = None,
    fer_factory: Optional[Callable[[], Any]] = None,
    fusion_factory: Optional[Callable[[], Any]] = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    warmup_timeout_s: Optional[float] = None,
) -> dict[str, Any]:
    """Run live physical IMX500 + Picamera2 + gated MediaPipe/FER verification."""
    if frames < 1:
        raise ValueError("frames must be >= 1")

    effective_warmup_timeout = (
        30.0 if (warmup_timeout_s is None and camera_factory is None) else float(warmup_timeout_s or 0.0)
    )

    init_started = time.monotonic()
    camera = None
    tracker_spy: Optional[_TrackerSpyProxy] = None
    prev_show_window = emotion_detection.SHOW_WINDOW
    emotion_detection.SHOW_WINDOW = False

    try:
        raw_fer = (
            fer_factory()
            if fer_factory is not None
            else emotion_detection.FER(
                cascade_file=str(emotion_detection.BASE_DIR / "haarcascade_frontalface_default.xml"),
                mtcnn=False,
                min_neighbors=9,
                min_face_size=80,
            )
        )
        fer_spy = _FERSpyProxy(raw_fer)

        if fusion_factory is not None:
            fusion = fusion_factory()
        elif (
            emotion_detection.ENABLE_PERSONAL_FUSION
            and emotion_detection.BLENDSHAPE_FUSION_MODEL.exists()
        ):
            fusion = emotion_detection.BlendshapeFusion(emotion_detection.BLENDSHAPE_FUSION_MODEL)
        else:
            fusion = None

        raw_tracker = (
            tracker_factory()
            if tracker_factory is not None
            else emotion_detection.MediaPipeFaceTracker(
                emotion_detection.MEDIAPIPE_MODEL, output_face_blendshapes=True
            )
        )
        tracker_spy = _TrackerSpyProxy(raw_tracker)

        smoother = emotion_detection.EmotionSmoother()
        gaze_processor = GazeSignalProcessor(
            alpha=emotion_detection.GAZE_EMA_ALPHA,
            dead_zone=emotion_detection.GAZE_DEAD_ZONE,
            max_amplitude=emotion_detection.GAZE_MAX_AMPLITUDE,
            send_hz=emotion_detection.GAZE_SEND_HZ,
        )
        gesture_detector = GestureDetector()

        camera = camera_factory() if camera_factory is not None else emotion_detection.PiCameraStream()
        init_wall_seconds = round(time.monotonic() - init_started, 3)

        npu_active = bool(getattr(camera, "npu_active", False))
        imx500_input_size: Optional[list[int]] = None
        tensor_output_shapes: list[list[int]] = []

        imx_dev = getattr(camera, "imx500", None)
        if imx_dev is not None:
            if hasattr(imx_dev, "get_input_size"):
                try:
                    sz = imx_dev.get_input_size()
                    if sz is not None:
                        imx500_input_size = [int(v) for v in sz]
                except Exception:
                    imx500_input_size = None
            if hasattr(imx_dev, "get_outputs"):
                orig_get_outputs = imx_dev.get_outputs

                def _inspecting_get_outputs(*args: Any, **kwargs: Any):
                    outputs = orig_get_outputs(*args, **kwargs)
                    if outputs is not None and not tensor_output_shapes:
                        try:
                            tensor_output_shapes.extend(
                                [list(np.asarray(t).shape) for t in outputs if t is not None]
                            )
                        except Exception:
                            pass
                    return outputs

                try:
                    imx_dev.get_outputs = _inspecting_get_outputs
                except Exception:
                    pass

        # Optional cold-boot IMX500 SPI .rpk upload warmup wait on real hardware
        warmup_frames = 0
        warmup_started = time.monotonic()
        if npu_active and effective_warmup_timeout > 0.0:
            deadline = warmup_started + effective_warmup_timeout
            while time.monotonic() < deadline:
                w_ok, w_frame, w_meta = camera.read_with_metadata()
                if not w_ok or w_frame is None:
                    break
                warmup_frames += 1
                if isinstance(w_meta, dict) and bool(w_meta.get("raw_has_tensor")):
                    break
        warmup_wall_seconds = round(time.monotonic() - warmup_started, 3)

        gating = IMX500GatingController(
            frame_size=(emotion_detection.FRAME_WIDTH, emotion_detection.FRAME_HEIGHT),
            min_confidence=emotion_detection.VISION_GATING_MIN_CONF,
            min_box_ratio=emotion_detection.VISION_GATING_MIN_BOX_RATIO,
            min_dwell_seconds=emotion_detection.VISION_GATING_DWELL_SECONDS,
            hold_seconds=emotion_detection.VISION_GATING_HOLD_SECONDS,
            npu_active=npu_active,
        )
        state = emotion_detection.VisionRuntimeState()

        frames_captured = 0
        frame_shape: Optional[list[int]] = None
        raw_has_tensor_frames = 0
        first_tensor_frame_index: Optional[int] = None
        dnn_ms_values: list[float] = []
        dsp_ms_values: list[float] = []

        total_detections = 0
        frames_with_detections = 0
        categories: dict[str, int] = {}
        max_person_confidence = 0.0
        sample_detections: list[dict[str, Any]] = []

        gating_reasons: dict[str, int] = {}
        gated_idle_frames = 0
        gated_active_frames = 0
        mqtt_detection_publishes = 0
        person_box_publishes = 0

        read_wall_total_s = 0.0
        step_wall_total_s = 0.0
        active_cpu_total_s = 0.0

        loop_wall_start = time.monotonic()
        u_start, s_start = _cpu_total_seconds()

        for idx in range(frames):
            c_u0, c_s0 = _cpu_total_seconds()
            t_read0 = time.monotonic()
            ok, frame, metadata = camera.read_with_metadata()
            t_read1 = time.monotonic()
            read_wall_total_s += t_read1 - t_read0

            if not ok or frame is None:
                c_u1, c_s1 = _cpu_total_seconds()
                active_cpu_total_s += (c_u1 - c_u0) + (c_s1 - c_s0)
                break

            frames_captured += 1
            if frame_shape is None and hasattr(frame, "shape"):
                frame_shape = [int(d) for d in frame.shape]

            meta_dict = metadata if isinstance(metadata, dict) else {}
            if bool(meta_dict.get("raw_has_tensor")):
                raw_has_tensor_frames += 1
                if first_tensor_frame_index is None:
                    first_tensor_frame_index = idx

            kpi_pair = _extract_kpi_pair(meta_dict.get("cnn_kpi_ms"))
            if kpi_pair is not None:
                dnn_ms_values.append(kpi_pair[0])
                dsp_ms_values.append(kpi_pair[1])

            dets = meta_dict.get("post_process_results") or []
            if isinstance(dets, list) and dets:
                frames_with_detections += 1
                for item in dets:
                    if not isinstance(item, dict):
                        continue
                    total_detections += 1
                    cat = str(item.get("category", "unknown"))
                    categories[cat] = categories.get(cat, 0) + 1
                    conf = float(item.get("confidence", 0.0))
                    if cat.lower() == "person" and conf > max_person_confidence:
                        max_person_confidence = conf
                    if len(sample_detections) < 5:
                        sample_detections.append(
                            {
                                "frame": idx,
                                "category": cat,
                                "confidence": round(conf, 4),
                                "box": list(item.get("box", [])),
                            }
                        )

            now = time.monotonic()
            t_step0 = now
            step = emotion_detection.process_vision_step(
                frame=frame,
                metadata=meta_dict,
                now=now,
                gating=gating,
                tracker=tracker_spy,
                fer_detector=fer_spy,
                fusion=fusion,
                smoother=smoother,
                gaze_processor=gaze_processor,
                gesture_detector=gesture_detector,
                state=state,
                idle_mqtt_interval=emotion_detection.VISION_IDLE_MQTT_INTERVAL,
                person_box_max_hz=emotion_detection.VISION_PERSON_BOX_MAX_HZ,
            )
            t_step1 = time.monotonic()
            step_wall_total_s += t_step1 - t_step0
            c_u1, c_s1 = _cpu_total_seconds()
            active_cpu_total_s += (c_u1 - c_u0) + (c_s1 - c_s0)

            decision = step["decision"]
            gating_reasons[decision.reason] = gating_reasons.get(decision.reason, 0) + 1

            if step["should_publish_detection"] and step["payload"] is not None:
                validate_detection_payload(step["payload"])
                mqtt_detection_publishes += 1
            if step["person_box_payload"] is not None:
                validate_person_box_payload(step["person_box_payload"])
                person_box_publishes += 1

            if step["gated_idle"]:
                gated_idle_frames += 1
                if emotion_detection.VISION_IDLE_SLEEP_SECONDS > 0:
                    sleep_fn(emotion_detection.VISION_IDLE_SLEEP_SECONDS)
            else:
                gated_active_frames += 1

        u_end, s_end = _cpu_total_seconds()
        loop_wall_elapsed = max(1e-9, time.monotonic() - loop_wall_start)
        cpu_user_delta = max(0.0, u_end - u_start)
        cpu_sys_delta = max(0.0, s_end - s_start)
        cpu_total_delta = cpu_user_delta + cpu_sys_delta
        process_cpu_percent = (cpu_total_delta / loop_wall_elapsed) * 100.0
        active_wall_elapsed = max(1e-9, read_wall_total_s + step_wall_total_s)

        post_warmup_frames = (
            (frames_captured - first_tensor_frame_index)
            if first_tensor_frame_index is not None
            else 0
        )
        post_warmup_tensor_ratio = (
            raw_has_tensor_frames / post_warmup_frames if post_warmup_frames > 0 else 0.0
        )

        failures: list[str] = []
        if not npu_active:
            failures.append("npu_active_false")
        if frames_captured < frames:
            failures.append(f"captured_only_{frames_captured}_of_{frames}_frames")
        if raw_has_tensor_frames == 0:
            failures.append("no_cnn_output_tensors")
        elif post_warmup_tensor_ratio < 0.35:
            failures.append(
                f"low_post_warmup_tensor_ratio:{post_warmup_tensor_ratio:.3f}"
            )
        if len(dnn_ms_values) == 0:
            failures.append("missing_cnn_kpi_ms")

        return {
            "mode": "hardware",
            "passed": len(failures) == 0,
            "failures": failures,
            "npu_active": npu_active,
            "imx500_input_size": imx500_input_size,
            "tensor_output_shapes": tensor_output_shapes,
            "frame_shape": frame_shape,
            "init_wall_seconds": init_wall_seconds,
            "warmup": {
                "frames": warmup_frames,
                "wall_seconds": warmup_wall_seconds,
            },
            "frames_requested": frames,
            "frames_captured": frames_captured,
            "raw_has_tensor_frames": raw_has_tensor_frames,
            "first_tensor_frame_index": first_tensor_frame_index,
            "post_warmup_frames": post_warmup_frames,
            "post_warmup_tensor_ratio": round(post_warmup_tensor_ratio, 4),
            "cnn_kpi_ms": {
                "valid_samples": len(dnn_ms_values),
                "dnn_runtime_ms": _summarize_series(dnn_ms_values),
                "dsp_runtime_ms": _summarize_series(dsp_ms_values),
            },
            "detections_summary": {
                "total_detections": total_detections,
                "frames_with_detections": frames_with_detections,
                "categories": categories,
                "max_person_confidence": round(max_person_confidence, 4),
                "sample_detections": sample_detections,
            },
            "gating_reasons": gating_reasons,
            "gated_idle_frames": gated_idle_frames,
            "gated_active_frames": gated_active_frames,
            "mediapipe_track_calls": tracker_spy.track_calls,
            "fer_cnn_calls": fer_spy.detect_calls,
            "fer_cnn_frames": state.cnn_count,
            "mqtt_detection_publishes": mqtt_detection_publishes,
            "person_box_publishes": person_box_publishes,
            "performance": {
                "wall_elapsed_seconds": round(loop_wall_elapsed, 4),
                "wall_fps": round(frames_captured / loop_wall_elapsed, 2),
                "cpu_user_seconds": round(cpu_user_delta, 4),
                "cpu_system_seconds": round(cpu_sys_delta, 4),
                "cpu_total_seconds": round(cpu_total_delta, 4),
                "process_cpu_percent": round(process_cpu_percent, 2),
                "mean_camera_read_ms": round(
                    (read_wall_total_s / max(1, frames_captured)) * 1000.0, 3
                ),
                "mean_vision_step_ms": round(
                    (step_wall_total_s / max(1, frames_captured)) * 1000.0, 3
                ),
                "active_capture_and_step_cpu_percent": round(
                    (active_cpu_total_s / active_wall_elapsed) * 100.0, 2
                ),
            },
        }
    finally:
        emotion_detection.SHOW_WINDOW = prev_show_window
        if camera is not None and hasattr(camera, "release"):
            camera.release()
        if tracker_spy is not None:
            tracker_spy.close()


# ---------------------------------------------------------------------------
# Pure-stdlib self-tests (discoverable by pytest AND runnable via --self-test)
# ---------------------------------------------------------------------------


def test_synthetic_smoke_three_phase_contract() -> None:
    report = run_synthetic_smoke()
    assert report["mode"] == "synthetic"
    assert report["passed"] is True

    phases = report["phases"]
    assert phases["idle"]["mediapipe_calls"] == 0
    assert phases["idle"]["cnn_calls"] == 0
    assert phases["idle"]["mqtt_published"] >= 2

    assert phases["engaged"]["mediapipe_calls"] > 0
    assert phases["engaged"]["cnn_calls"] > 0
    assert phases["engaged"]["mqtt_published"] > 0

    assert phases["post_hold_exit"]["mediapipe_calls"] == 0
    assert phases["post_hold_exit"]["cnn_calls"] == 0
    assert phases["post_hold_exit"]["exit_reset_published"] is True


def test_hardware_smoke_passes_with_valid_npu_stream() -> None:
    frame = np.zeros((480, 640, 3), dtype=np.uint8)

    class _FakeHWCamera:
        def __init__(self) -> None:
            self.npu_active = True
            self.idx = 0
            self.released = False

        def read_with_metadata(self):
            i = self.idx
            self.idx += 1
            if i < 2:
                return True, frame.copy(), {
                    "npu_active": True,
                    "post_process_results": [],
                    "cnn_kpi_ms": None,
                    "raw_has_tensor": False,
                }
            dets = (
                [{"category": "chair", "confidence": 0.62, "box": [20, 40, 90, 110]}]
                if i % 3 == 0
                else []
            )
            return True, frame.copy(), {
                "npu_active": True,
                "post_process_results": dets,
                "cnn_kpi_ms": (8.4, 0.9),
                "raw_has_tensor": True,
            }

        def release(self) -> None:
            self.released = True

    class _FakeHWTracker:
        def __init__(self) -> None:
            self.track_calls = 0
            self.closed = False
            self.target_selector = FaceTargetSelector()
            self.identity = type(
                "_Id", (), {"epoch": "hw-epoch", "identify": lambda _s, _f, _n: ("ok", [])}
            )()

        def track(self, _frame: np.ndarray, _ts: int):
            self.track_calls += 1
            return None

        def close(self) -> None:
            self.closed = True

    class _FakeHWFER:
        def detect_emotions(self, _frame, face_rectangles=None):
            return []

    cam = _FakeHWCamera()
    trk = _FakeHWTracker()
    slept: list[float] = []

    report = run_hardware_smoke(
        frames=20,
        camera_factory=lambda: cam,
        tracker_factory=lambda: trk,
        fer_factory=_FakeHWFER,
        fusion_factory=lambda: None,
        sleep_fn=lambda s: slept.append(s),
    )

    assert report["mode"] == "hardware"
    assert report["passed"] is True
    assert report["npu_active"] is True
    assert report["frames_captured"] == 20
    assert report["raw_has_tensor_frames"] == 18
    assert report["cnn_kpi_ms"]["valid_samples"] == 18
    assert math.isclose(report["cnn_kpi_ms"]["dnn_runtime_ms"]["mean"], 8.4, rel_tol=1e-4)
    assert math.isclose(report["cnn_kpi_ms"]["dsp_runtime_ms"]["mean"], 0.9, rel_tol=1e-4)
    assert report["detections_summary"]["categories"] == {"chair": 6}
    assert report["mediapipe_track_calls"] == 0
    assert report["fer_cnn_calls"] == 0
    assert len(slept) == 20
    assert cam.released is True
    assert trk.closed is True


def test_hardware_smoke_fails_when_npu_inactive_or_missing_tensors() -> None:
    frame = np.zeros((480, 640, 3), dtype=np.uint8)

    class _InactiveCamera:
        def __init__(self, npu_active: bool) -> None:
            self.npu_active = npu_active
            self.released = False

        def read_with_metadata(self):
            return True, frame.copy(), {
                "npu_active": self.npu_active,
                "post_process_results": [],
                "cnn_kpi_ms": None,
                "raw_has_tensor": False,
            }

        def release(self) -> None:
            self.released = True

    class _DummyTracker:
        def __init__(self) -> None:
            self.closed = False
            self.target_selector = FaceTargetSelector()
            self.identity = type(
                "_Id", (), {"epoch": "hw-epoch", "identify": lambda _s, _f, _n: ("ok", [])}
            )()

        def track(self, _f, _ts):
            return None

        def close(self) -> None:
            self.closed = True

    cam_no_npu = _InactiveCamera(npu_active=False)
    trk1 = _DummyTracker()
    rep1 = run_hardware_smoke(
        frames=5,
        camera_factory=lambda: cam_no_npu,
        tracker_factory=lambda: trk1,
        fer_factory=lambda: type("_F", (), {"detect_emotions": lambda *_a, **_k: []})(),
        fusion_factory=lambda: None,
        sleep_fn=lambda _s: None,
    )
    assert rep1["passed"] is False
    assert "npu_active_false" in rep1["failures"]
    assert cam_no_npu.released is True
    assert trk1.closed is True

    cam_no_tensor = _InactiveCamera(npu_active=True)
    trk2 = _DummyTracker()
    rep2 = run_hardware_smoke(
        frames=5,
        camera_factory=lambda: cam_no_tensor,
        tracker_factory=lambda: trk2,
        fer_factory=lambda: type("_F", (), {"detect_emotions": lambda *_a, **_k: []})(),
        fusion_factory=lambda: None,
        sleep_fn=lambda _s: None,
    )
    assert rep2["passed"] is False
    assert "no_cnn_output_tensors" in rep2["failures"]
    assert cam_no_tensor.released is True
    assert trk2.closed is True


def run_self_tests() -> None:
    test_synthetic_smoke_three_phase_contract()
    test_hardware_smoke_passes_with_valid_npu_stream()
    test_hardware_smoke_fails_when_npu_inactive_or_missing_tensors()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="IMX500 hierarchical gating smoke & hardware verifier."
    )
    parser.add_argument(
        "--mode",
        choices=("synthetic", "hardware"),
        default="synthetic",
        help="Verification mode: synthetic (3-phase deterministic) or hardware (live Pi 5 IMX500).",
    )
    parser.add_argument(
        "--frames",
        type=int,
        default=60,
        help="Number of physical frames to capture in --mode hardware (default: 60).",
    )
    parser.add_argument(
        "--warmup-timeout",
        type=float,
        default=30.0,
        help="Max seconds to wait for initial IMX500 SPI .rpk tensor output in --mode hardware.",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run built-in unit assertions (stdlib-only, no pytest needed).",
    )
    args = parser.parse_args(argv)

    if args.self_test:
        run_self_tests()

    if args.mode == "synthetic":
        report = run_synthetic_smoke()
    else:
        if args.frames < 1:
            parser.error("--frames must be >= 1")
        report = run_hardware_smoke(
            frames=args.frames,
            warmup_timeout_s=args.warmup_timeout,
        )

    print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
    status_str = "PASS" if report.get("passed") else "FAIL"
    print(f"[IMX500 Gating Smoke] mode={args.mode} status={status_str}")
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
