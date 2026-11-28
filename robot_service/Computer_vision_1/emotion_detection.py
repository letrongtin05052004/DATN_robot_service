"""MediaPipe tracking + the existing FER CNN for Raspberry Pi 5.

MediaPipe owns face detection, landmark tracking and alignment.  FER only
classifies the aligned face rectangle, so its original grayscale, resize and
[-1, 1] preprocessing path remains unchanged.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
import inspect
import json
import math
import os
import time
from pathlib import Path
from typing import Optional

import cv2
import mediapipe as mp
import numpy as np
import paho.mqtt.client as mqtt

from gaze_tracking import FaceTargetSelector, GazeSignalProcessor
from face_identity import FaceIdentity
from frame_source import FrameSource
from vision_telemetry import LatencyBreakdown, VisionTelemetryRecorder
from imx500_gating import (
    GatingDecision,
    IMX500GatingController,
    parse_navigation_moving_event,
    parse_navigation_moving_payload,
)

try:
    from fer import FER
except ImportError:
    from fer.fer import FER


BASE_DIR = Path(__file__).resolve().parent
FRAME_WIDTH = 640
FRAME_HEIGHT = 480
MQTT_BROKER = "localhost"
MQTT_PORT = 1883
MQTT_TOPIC = "robot/vision/detections"
MEDIAPIPE_MODEL = BASE_DIR / "face_landmarker.task"
BLENDSHAPE_FUSION_MODEL = BASE_DIR / "blendshape_fusion.json"
# Safe gated fusion: CNN remains authoritative; blendshapes may only reinforce
# the same label on a high-quality, sufficiently frontal face.
ENABLE_PERSONAL_FUSION = True
GATED_FUSION_CNN_WEIGHT = float(os.getenv("VISION_GATED_CNN_WEIGHT", "0.70"))
GATED_FUSION_MIN_FACE_QUALITY = float(os.getenv("VISION_GATED_MIN_QUALITY", "0.70"))
GATED_FUSION_MIN_POSE = float(os.getenv("VISION_GATED_MIN_POSE", "0.65"))
GATED_FUSION_MIN_BLEND_CONFIDENCE = float(os.getenv("VISION_GATED_MIN_BLEND_CONF", "0.40"))
SAD_PRIOR_WEIGHT = float(os.getenv("VISION_SAD_PRIOR_WEIGHT", "1.30"))

# Task F tuning. CNN inference is deliberately slower than landmark tracking.
CNN_FPS = float(os.getenv("VISION_CNN_FPS", "7.5"))
CNN_INTERVAL = 1.0 / max(1.0, CNN_FPS)
EMA_ATTACK_ALPHA = float(os.getenv("VISION_EMA_ATTACK_ALPHA", "0.60"))
EMA_RELEASE_ALPHA = float(os.getenv("VISION_EMA_RELEASE_ALPHA", "0.22"))
EMOTION_CONFIDENCE_THRESHOLD = float(os.getenv("VISION_EMOTION_THRESHOLD", "0.30"))
EMOTION_HOLD_SECONDS = float(os.getenv("VISION_EMOTION_HOLD_SECONDS", "1.2"))
EMOTION_CONFIRMATIONS = int(os.getenv("VISION_EMOTION_CONFIRMATIONS", "3"))
# The overlay reports operational reliability: calibrated model support plus
# agreement across several independent CNN updates. MQTT keeps the calibrated
# probability unchanged so downstream consumers are not given an inflated score.
DISPLAY_STABLE_UPDATES = int(os.getenv("VISION_DISPLAY_STABLE_UPDATES", "5"))
DISPLAY_STABILITY_WEIGHT = float(os.getenv("VISION_DISPLAY_STABILITY_WEIGHT", "0.80"))
FACE_QUALITY_THRESHOLD = float(os.getenv("VISION_FACE_QUALITY_THRESHOLD", "0.38"))
TTA_MARGIN_THRESHOLD = float(os.getenv("VISION_TTA_MARGIN_THRESHOLD", "0.12"))
# FER2013 validation-selected temperature. A value below 1 sharpens the
# original CNN probabilities without changing their class ranking.
FER_TEMPERATURE = float(os.getenv("VISION_FER_TEMPERATURE", "0.9269846356729725"))
SHOW_WINDOW = os.getenv("VISION_HEADLESS", "0") != "1"
MAX_TRACKED_FACES = max(1, int(os.getenv("VISION_MAX_FACES", "4")))
GAZE_EMA_ALPHA = float(os.getenv("VISION_GAZE_EMA_ALPHA", "0.42"))
GAZE_DEAD_ZONE = float(os.getenv("VISION_GAZE_DEAD_ZONE", "0.06"))
GAZE_MAX_AMPLITUDE = float(os.getenv("VISION_GAZE_MAX_AMPLITUDE", "0.85"))
GAZE_SEND_HZ = float(os.getenv("VISION_GAZE_SEND_HZ", "15"))
EMOTION_LABELS = ("angry", "disgust", "fear", "happy", "sad", "surprise", "neutral")

# IMX500 hierarchical context-aware gating tuning.
VISION_GATING_MIN_CONF = float(os.getenv("VISION_GATING_MIN_CONF", "0.55"))
VISION_GATING_MIN_BOX_RATIO = float(os.getenv("VISION_GATING_MIN_BOX_RATIO", "0.06"))
VISION_GATING_DWELL_SECONDS = float(os.getenv("VISION_GATING_DWELL_SECONDS", "0.50"))
VISION_GATING_HOLD_SECONDS = float(os.getenv("VISION_GATING_HOLD_SECONDS", "1.20"))
VISION_IDLE_SLEEP_SECONDS = float(os.getenv("VISION_IDLE_SLEEP_SECONDS", "0.03"))
VISION_IDLE_MQTT_INTERVAL = float(os.getenv("VISION_IDLE_MQTT_INTERVAL", "1.0"))
VISION_NAV_MOVING_TOPIC = os.getenv("VISION_NAV_MOVING_TOPIC", "robot/navigation/moving")
VISION_NAV_MOVING_DEFAULT_LEASE_S = float(
    os.getenv("VISION_NAV_MOVING_DEFAULT_LEASE_S", "3.5")
)
VISION_IDENTITY_PIN_TOPIC = os.getenv(
    "VISION_IDENTITY_PIN_TOPIC", "robot/vision/identity/pin"
)
VISION_IDENTITY_PIN_STATUS_TOPIC = os.getenv(
    "VISION_IDENTITY_PIN_STATUS_TOPIC", "robot/vision/identity/pin_status"
)
VISION_PERSON_BOX_TOPIC = os.getenv("VISION_PERSON_BOX_TOPIC", "robot/vision/person_boxes")
VISION_PERSON_BOX_MAX_HZ = float(os.getenv("VISION_PERSON_BOX_MAX_HZ", "10.0"))


DEFAULT_IMX500_CONFIG_PATH = "/usr/share/rpi-camera-assets/imx500_mobilenet_ssd.json"
DEFAULT_IMX500_MODEL_PATH = (
    "/usr/share/imx500-models/imx500_network_ssd_mobilenetv2_fpnlite_320x320_pp.rpk"
)
IMX500_DEFAULT_COCO_LABELS: tuple[str, ...] = (
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train", "truck",
    "boat", "traffic light", "fire hydrant", "-", "stop sign", "parking meter",
    "bench", "bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear",
    "zebra", "giraffe", "-", "backpack", "umbrella", "-", "-", "handbag", "tie",
    "suitcase", "frisbee", "skis", "snowboard", "sports ball", "kite",
    "baseball bat", "baseball glove", "skateboard", "surfboard", "tennis racket",
    "bottle", "-", "wine glass", "cup", "fork", "knife", "spoon", "bowl", "banana",
    "apple", "sandwich", "orange", "broccoli", "carrot", "hot dog", "pizza",
    "donut", "cake", "chair", "couch", "potted plant", "bed", "-", "dining table",
    "-", "-", "toilet", "-", "tv", "laptop", "mouse", "remote", "keyboard",
    "cell phone", "microwave", "oven", "toaster", "sink", "refrigerator", "-",
    "book", "clock", "vase", "scissors", "teddy bear", "hair drier", "toothbrush",
    "-",
)
_IMX500_DISABLED_TOKENS = frozenset({"0", "false", "no", "off"})


def resolve_imx500_model_config(
    config_path: str, fallback_rpk_path: str
) -> tuple[Optional[str], list[str], float]:
    """Resolve IMX500 .rpk firmware path, class labels, and threshold from JSON or fallback .rpk."""
    default_threshold = 0.55

    if config_path:
        cfg = Path(config_path)
        suffix = cfg.suffix.lower()
        if suffix == ".json" and cfg.is_file():
            try:
                data = json.loads(cfg.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    section = data.get("imx500_object_detection")
                    if not isinstance(section, dict):
                        section = data

                    threshold = default_threshold
                    raw_thresh = section.get("threshold", default_threshold)
                    if (
                        isinstance(raw_thresh, (int, float))
                        and not isinstance(raw_thresh, bool)
                        and math.isfinite(float(raw_thresh))
                    ):
                        threshold = float(raw_thresh)

                    labels: list[str] = list(IMX500_DEFAULT_COCO_LABELS)
                    raw_classes = section.get("classes")
                    if isinstance(raw_classes, list) and raw_classes:
                        labels = [str(item) for item in raw_classes]

                    net_file = section.get("network_file")
                    if isinstance(net_file, str) and net_file.strip():
                        net_path = Path(net_file.strip())
                        if not net_path.is_absolute():
                            net_path = cfg.parent / net_path
                        if net_path.is_file():
                            return str(net_path), labels, threshold
            except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
                print(f"Warning reading IMX500 config {config_path}: {exc}")
        elif suffix == ".rpk" and cfg.is_file():
            return str(cfg), list(IMX500_DEFAULT_COCO_LABELS), default_threshold

    if fallback_rpk_path:
        fb = Path(fallback_rpk_path)
        if fb.is_file():
            return str(fb), list(IMX500_DEFAULT_COCO_LABELS), default_threshold

    return None, [], default_threshold


def decode_imx500_detections(
    imx500_dev,
    picam2_dev,
    raw_metadata: dict,
    labels: Sequence[str],
    min_score: float = 0.30,
    stream: str = "main",
) -> list[dict]:
    """Decode IMX500 SSD output tensors into frame-space post_process_results."""
    if imx500_dev is None or not isinstance(raw_metadata, dict):
        return []

    np_outputs = imx500_dev.get_outputs(raw_metadata, add_batch=True)
    if np_outputs is None or len(np_outputs) < 3:
        return []
    if any(t is None or len(t) == 0 for t in np_outputs[:3]):
        return []

    boxes = np.asarray(np_outputs[0][0], dtype=np.float64)
    if boxes.size == 0:
        return []
    if boxes.ndim == 1:
        if boxes.shape[0] != 4:
            return []
        boxes = boxes.reshape(1, 4)
    elif boxes.ndim == 2:
        if boxes.shape[1] != 4 and boxes.shape[0] == 4:
            boxes = boxes.T
        elif boxes.shape[1] != 4:
            return []
    else:
        return []

    scores = np.asarray(np_outputs[1][0], dtype=np.float64).reshape(-1)
    classes = np.asarray(np_outputs[2][0], dtype=np.float64).reshape(-1)

    finite_mask = np.isfinite(boxes)
    max_abs_box = float(np.max(np.abs(boxes[finite_mask]))) if np.any(finite_mask) else 0.0

    intrinsics = getattr(imx500_dev, "network_intrinsics", None)
    if (intrinsics and getattr(intrinsics, "bbox_normalization", False)) or max_abs_box > 1.5:
        _, input_h = imx500_dev.get_input_size()
        if input_h and float(input_h) > 0.0:
            boxes = boxes / float(input_h)

    if getattr(intrinsics, "bbox_order", None) == "xy":
        boxes = boxes[:, [1, 0, 3, 2]]

    effective_labels = (
        list(labels)
        if labels
        else list(getattr(intrinsics, "labels", None) or [])
    )

    detections: list[dict] = []
    for box, score_val, cls_val in zip(boxes, scores, classes):
        score = float(score_val)
        if not math.isfinite(score) or score < min_score:
            continue

        cls_f = float(cls_val)
        if not math.isfinite(cls_f):
            continue
        cls_idx = int(round(cls_f))

        if 0 <= cls_idx < len(effective_labels):
            category_name = str(effective_labels[cls_idx]).strip()
        else:
            category_name = "person" if cls_idx == 0 else str(cls_idx)

        if not category_name or category_name == "-":
            continue

        if not all(math.isfinite(float(coord)) for coord in box):
            continue

        box_tuple = (
            float(box[0]),
            float(box[1]),
            float(box[2]),
            float(box[3]),
        )
        converted = imx500_dev.convert_inference_coords(
            box_tuple, raw_metadata, picam2_dev, stream=stream
        )
        if all(hasattr(converted, attr) for attr in ("x", "y", "width", "height")):
            x, y, w, h = converted.x, converted.y, converted.width, converted.height
        else:
            x, y, w, h = converted

        if not all(math.isfinite(float(v)) for v in (x, y, w, h)):
            continue
        ix, iy, iw, ih = int(round(float(x))), int(round(float(y))), int(round(float(w))), int(round(float(h)))
        if iw <= 0 or ih <= 0:
            continue

        detections.append(
            {
                "category": category_name,
                "confidence": float(score),
                "box": [ix, iy, iw, ih],
            }
        )

    return detections


class PiCameraStream(FrameSource):
    """Keep the project's optimized Picamera2 -> GStreamer -> webcam order."""

    def __init__(self, width: int = FRAME_WIDTH, height: int = FRAME_HEIGHT):
        super().__init__(width=width, height=height)
        self.picam2 = None
        self.cap = None
        self.use_picam2 = False
        self.imx500 = None
        self.npu_active = False
        self.imx500_labels: list[str] = []
        self.imx500_threshold: float = 0.55

        enable_imx500 = (
            os.getenv("VISION_ENABLE_IMX500", "1").strip().lower()
            not in _IMX500_DISABLED_TOKENS
        )
        imx500_cfg_path = os.getenv("IMX500_CONFIG_PATH", DEFAULT_IMX500_CONFIG_PATH)
        imx500_model_path = os.getenv("IMX500_MODEL_PATH", DEFAULT_IMX500_MODEL_PATH)

        try:
            from picamera2 import Picamera2

            if enable_imx500:
                rpk_path, labels, threshold = resolve_imx500_model_config(
                    imx500_cfg_path, imx500_model_path
                )
                if rpk_path is not None:
                    try:
                        from picamera2.devices.imx500 import IMX500

                        self.imx500 = IMX500(rpk_path)
                        self.picam2 = Picamera2(self.imx500.camera_num)
                        self.imx500_labels = labels
                        self.imx500_threshold = threshold
                        self.npu_active = True
                    except Exception as imx_exc:
                        print(
                            f"IMX500 NPU initialization failed: {imx_exc}. "
                            "Falling back to standard Picamera2..."
                        )
                        self.imx500 = None
                        self.imx500_labels = []
                        self.imx500_threshold = 0.55
                        self.npu_active = False
                        self.picam2 = Picamera2()
                else:
                    self.picam2 = Picamera2()
            else:
                self.picam2 = Picamera2()

            config = self.picam2.create_preview_configuration(
                main={"format": "RGB888", "size": (self.width, self.height)}
            )
            self.picam2.configure(config)
            self.picam2.start()
            self.use_picam2 = True
            mode_desc = "IMX500 NPU + RGB888" if self.npu_active else "RGB888"
            print(f"Successfully initialized camera using Picamera2 ({mode_desc}).")
            return
        except Exception as exc:
            if self.picam2 is not None and hasattr(self.picam2, "close"):
                try:
                    self.picam2.close()
                except Exception:
                    pass
            self.picam2 = None
            self.imx500 = None
            self.npu_active = False
            self.use_picam2 = False
            print(f"Picamera2 initialization failed: {exc}. Trying GStreamer...")

        pipeline = (
            "libcamerasrc ! "
            f"video/x-raw, width={self.width}, height={self.height}, framerate=30/1 ! "
            "videoconvert ! appsink"
        )
        try:
            self.cap = cv2.VideoCapture(pipeline, cv2.CAP_GSTREAMER)
            if self.cap.isOpened():
                print("Successfully initialized camera using GStreamer libcamerasrc.")
                return
            self.cap.release()
            print("GStreamer libcamerasrc open returned false. Trying standard VideoCapture(0)...")
        except Exception as exc:
            print(f"GStreamer initialization failed: {exc}. Trying standard OpenCV VideoCapture(0)...")

        self.cap = cv2.VideoCapture(0)
        if not self.cap.isOpened():
            self.cap.release()
            raise RuntimeError("Could not open the camera with Picamera2, GStreamer or VideoCapture(0).")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        print("Successfully initialized camera using standard OpenCV VideoCapture(0).")

    def read_with_metadata(self) -> tuple[bool, Optional[np.ndarray], dict]:
        if self.use_picam2 and self.picam2 is not None:
            try:
                req = self.picam2.capture_request()
                try:
                    frame = req.make_array("main")
                    try:
                        raw_meta = req.get_metadata() or {}
                    except Exception as meta_exc:
                        print(f"Warning reading Picamera2 metadata: {meta_exc}")
                        raw_meta = {}
                    detections: list[dict] = []
                    cnn_kpi_ms = None
                    if self.npu_active and self.imx500 is not None:
                        try:
                            detections = decode_imx500_detections(
                                self.imx500,
                                self.picam2,
                                raw_meta,
                                self.imx500_labels,
                            )
                            if hasattr(self.imx500, "get_kpi_info"):
                                cnn_kpi_ms = self.imx500.get_kpi_info(raw_meta)
                        except Exception as exc:
                            print(f"Warning decoding IMX500 metadata: {exc}")
                            detections = []
                            cnn_kpi_ms = None
                finally:
                    req.release()
            except Exception as exc:
                print(f"Error reading frame from Picamera2: {exc}")
                return False, None, {"npu_active": self.npu_active, "post_process_results": []}

            meta_out = {
                "npu_active": self.npu_active,
                "post_process_results": detections,
                "cnn_kpi_ms": cnn_kpi_ms,
                "raw_has_tensor": "CnnOutputTensor" in raw_meta,
            }
            if "SensorTimestamp" in raw_meta:
                meta_out["SensorTimestamp"] = raw_meta["SensorTimestamp"]

            return True, frame, meta_out

        if self.cap is not None:
            try:
                ok, frame = self.cap.read()
            except Exception as exc:
                print(f"Error reading frame from VideoCapture: {exc}")
                return False, None, {"npu_active": False, "post_process_results": []}
            return bool(ok), (frame if ok else None), {"npu_active": False, "post_process_results": []}
        return False, None, {"npu_active": False, "post_process_results": []}

    def read(self) -> tuple[bool, Optional[np.ndarray]]:
        ok, frame, _ = self.read_with_metadata()
        return ok, frame

    def release(self):
        if self.use_picam2 and self.picam2 is not None:
            try:
                self.picam2.stop()
            except Exception as exc:
                print(f"Warning stopping Picamera2: {exc}")
            try:
                self.picam2.close()
            except Exception as exc:
                print(f"Warning closing Picamera2: {exc}")
            self.picam2 = None
            self.use_picam2 = False
            print("Released Picamera2 resources.")
        elif self.cap is not None:
            try:
                self.cap.release()
            except Exception as exc:
                print(f"Warning releasing VideoCapture: {exc}")
            self.cap = None
            print("Released VideoCapture resources.")
        self.imx500 = None
        self.npu_active = False


LiveCameraSource = PiCameraStream


class MediaPipeFaceTracker:
    """Detect multiple faces, retain one stable target and align it for FER."""

    # MediaPipe Face Mesh eye contours.
    RIGHT_EYE = (33, 133)
    LEFT_EYE = (362, 263)

    def __init__(self, model_path: Path, output_face_blendshapes: bool = False):
        if not model_path.exists():
            raise FileNotFoundError(f"Missing MediaPipe model: {model_path}")

        options = mp.tasks.vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path)),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_faces=MAX_TRACKED_FACES,
            min_face_detection_confidence=0.5,
            min_face_presence_confidence=0.5,
            min_tracking_confidence=0.5,
            output_face_blendshapes=output_face_blendshapes,
            output_facial_transformation_matrixes=False,
        )
        self.landmarker = mp.tasks.vision.FaceLandmarker.create_from_options(options)
        self.last_timestamp_ms = -1
        self.target_selector = FaceTargetSelector()
        self.identity = FaceIdentity()
        self.last_landmark_us: Optional[float] = None
        self.last_identity_us: Optional[float] = None
        self.last_sface_us: Optional[float] = None

    @staticmethod
    def _point(landmarks, indices, width, height):
        points = np.array(
            [(landmarks[index].x * width, landmarks[index].y * height) for index in indices],
            dtype=np.float32,
        )
        return points.mean(axis=0)

    def track(self, frame: np.ndarray, timestamp_ms: int):
        timestamp_ms = max(timestamp_ms, self.last_timestamp_ms + 1)
        self.last_timestamp_ms = timestamp_ms

        t_lm_0 = time.perf_counter_ns()
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        result = self.landmarker.detect_for_video(image, timestamp_ms)
        self.last_landmark_us = (time.perf_counter_ns() - t_lm_0) / 1000.0

        if not result.face_landmarks:
            self.target_selector.reset()
            self.last_identity_us = None
            self.last_sface_us = None
            return None

        height, width = frame.shape[:2]
        candidate_boxes = []
        for candidate_landmarks in result.face_landmarks:
            candidate_xs = np.array([point.x * width for point in candidate_landmarks])
            candidate_ys = np.array([point.y * height for point in candidate_landmarks])
            candidate_boxes.append(self._box_from_corners(
                max(0.0, float(candidate_xs.min())),
                max(0.0, float(candidate_ys.min())),
                min(width - 1.0, float(candidate_xs.max())),
                min(height - 1.0, float(candidate_ys.max())),
            ))

        t_sf_0 = time.perf_counter_ns()
        features = []
        for candidate_landmarks, candidate_box in zip(result.face_landmarks, candidate_boxes):
            eye_r = self._point(candidate_landmarks, self.RIGHT_EYE, width, height)
            eye_l = self._point(candidate_landmarks, self.LEFT_EYE, width, height)
            quality, metrics = self._quality(frame, candidate_box, candidate_box,
                                             candidate_landmarks, eye_r, eye_l, width, height)
            features.append(self.identity.feature(
                frame, candidate_landmarks, candidate_box,
                quality if metrics["pose"] >= 0.65 else 0.0,
            ))
        identity_status, face_ids = self.identity.identify(features, timestamp_ms / 1000.0)
        self.last_identity_us = (time.perf_counter_ns() - t_sf_0) / 1000.0
        self.last_sface_us = self.last_identity_us

        # speaker_x is deliberately optional. A future microphone-array module
        # can pass its normalized direction here without changing selection rules.
        target_index = self.target_selector.select(candidate_boxes, width, height)
        if target_index is None:
            return None

        landmarks = result.face_landmarks[target_index]
        xs = np.array([point.x * width for point in landmarks])
        ys = np.array([point.y * height for point in landmarks])

        # Slight margin; FER applies its own original square/offset crop afterward.
        x1, x2 = float(xs.min()), float(xs.max())
        y1, y2 = float(ys.min()), float(ys.max())
        margin_x = (x2 - x1) * 0.08
        margin_y = (y2 - y1) * 0.08
        x1, x2 = max(0.0, x1 - margin_x), min(width - 1.0, x2 + margin_x)
        y1, y2 = max(0.0, y1 - margin_y), min(height - 1.0, y2 + margin_y)
        original_box = self._box_from_corners(x1, y1, x2, y2)

        right_eye = self._point(landmarks, self.RIGHT_EYE, width, height)
        left_eye = self._point(landmarks, self.LEFT_EYE, width, height)
        eye_center = (right_eye + left_eye) * 0.5
        angle = math.degrees(math.atan2(left_eye[1] - right_eye[1], left_eye[0] - right_eye[0]))
        rotation = cv2.getRotationMatrix2D(tuple(eye_center), angle, 1.0)
        aligned = cv2.warpAffine(frame, rotation, (width, height), flags=cv2.INTER_LINEAR)

        homogeneous = np.column_stack((xs, ys, np.ones_like(xs)))
        aligned_points = homogeneous @ rotation.T
        ax1, ax2 = float(aligned_points[:, 0].min()), float(aligned_points[:, 0].max())
        ay1, ay2 = float(aligned_points[:, 1].min()), float(aligned_points[:, 1].max())
        amx, amy = (ax2 - ax1) * 0.08, (ay2 - ay1) * 0.08
        aligned_box = self._box_from_corners(
            max(0.0, ax1 - amx),
            max(0.0, ay1 - amy),
            min(width - 1.0, ax2 + amx),
            min(height - 1.0, ay2 + amy),
        )
        quality, quality_metrics = self._quality(
            aligned, aligned_box, original_box, landmarks, right_eye, left_eye, width, height
        )
        blendshapes = {}
        if result.face_blendshapes and target_index < len(result.face_blendshapes):
            blendshapes = {
                category.category_name: float(category.score)
                for category in result.face_blendshapes[target_index]
            }
        extras = {
            "landmarks": [(int(point.x * width), int(point.y * height)) for point in landmarks],
            "blendshapes": blendshapes,
            "face_count": len(result.face_landmarks),
            "target_index": target_index,
            "vision_epoch": self.identity.epoch,
            "identity_status": identity_status,
            "face_ids": face_ids,
        }
        return original_box, aligned, aligned_box, quality, quality_metrics, extras

    @staticmethod
    def _quality(aligned, aligned_box, original_box, landmarks, right_eye, left_eye, width, height):
        """Estimate whether this frame is reliable enough for FER inference."""
        ax, ay, aw, ah = aligned_box
        crop = aligned[max(0, ay):min(height, ay + ah), max(0, ax):min(width, ax + aw)]
        if crop.size == 0:
            return 0.0, {"size": 0.0, "sharpness": 0.0, "brightness": 0.0, "pose": 0.0}

        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        brightness = float(gray.mean())
        _, _, face_width, face_height = original_box
        size_score = float(np.clip((min(face_width, face_height) - 55.0) / 105.0, 0.0, 1.0))
        sharpness_score = float(np.clip((sharpness - 12.0) / 68.0, 0.0, 1.0))
        brightness_score = float(np.clip(1.0 - abs(brightness - 127.5) / 110.0, 0.0, 1.0))

        eye_center_x = float((right_eye[0] + left_eye[0]) * 0.5)
        eye_distance = max(1.0, float(np.linalg.norm(left_eye - right_eye)))
        nose_x = float(landmarks[1].x * width)
        yaw_ratio = abs(nose_x - eye_center_x) / eye_distance
        pose_score = float(np.clip(1.0 - yaw_ratio / 0.70, 0.0, 1.0))

        quality = (
            0.30 * size_score
            + 0.25 * sharpness_score
            + 0.20 * brightness_score
            + 0.25 * pose_score
        )
        metrics = {
            "size": round(size_score, 3),
            "sharpness": round(sharpness_score, 3),
            "brightness": round(brightness_score, 3),
            "pose": round(pose_score, 3),
        }
        return float(quality), metrics

    @staticmethod
    def _box_from_corners(x1, y1, x2, y2):
        x, y = int(round(x1)), int(round(y1))
        return x, y, max(1, int(round(x2)) - x), max(1, int(round(y2)) - y)

    def close(self):
        self.landmarker.close()


class EmotionSmoother:
    """Adaptive EMA, multi-frame confirmation and short state hold."""

    def __init__(self):
        self.probabilities = {label: 0.0 for label in EMOTION_LABELS}
        self.emotion = "neutral"
        self.confidence = 0.0
        self.last_confident_at = 0.0
        self.initialized = False
        self.pending_emotion = None
        self.pending_count = 0
        self.stable_updates = 0

    def update(self, raw_probabilities: dict[str, float], now: float):
        values = {label: float(raw_probabilities.get(label, 0.0)) for label in EMOTION_LABELS}
        raw_candidate = max(values, key=values.get)
        raw_confidence = values[raw_candidate]
        if not self.initialized:
            self.probabilities = values
            self.initialized = True
            if raw_confidence >= EMOTION_CONFIDENCE_THRESHOLD:
                self.emotion = raw_candidate
                self.last_confident_at = now
        else:
            alpha = EMA_ATTACK_ALPHA if raw_candidate == self.emotion else EMA_RELEASE_ALPHA
            self.probabilities = {
                label: alpha * values[label] + (1.0 - alpha) * self.probabilities[label]
                for label in EMOTION_LABELS
            }

        if raw_confidence >= EMOTION_CONFIDENCE_THRESHOLD and raw_candidate == self.emotion:
            self.stable_updates += 1
            self.pending_emotion = None
            self.pending_count = 0
            self.last_confident_at = now
        elif raw_confidence >= EMOTION_CONFIDENCE_THRESHOLD:
            self.stable_updates = 0
            if raw_candidate == self.pending_emotion:
                self.pending_count += 1
            else:
                self.pending_emotion = raw_candidate
                self.pending_count = 1
            if self.pending_count >= max(1, EMOTION_CONFIRMATIONS):
                self.emotion = raw_candidate
                self.stable_updates = 1
                # Once the change is confirmed, converge quickly toward the
                # repeated CNN evidence instead of exposing a low transition score.
                self.probabilities = {
                    label: EMA_ATTACK_ALPHA * values[label]
                    + (1.0 - EMA_ATTACK_ALPHA) * self.probabilities[label]
                    for label in EMOTION_LABELS
                }
                self.last_confident_at = now
                self.pending_emotion = None
                self.pending_count = 0
        else:
            self.stable_updates = 0
            self.pending_emotion = None
            self.pending_count = 0

        self.confidence = self.probabilities.get(self.emotion, 0.0)
        if now - self.last_confident_at > EMOTION_HOLD_SECONDS:
            self.emotion = "neutral"
            self.confidence = self.probabilities.get("neutral", 0.0)
        return self.emotion, self.confidence, self.probabilities.copy()

    def display_confidence(self):
        """Combine calibrated support and temporal agreement for the GUI only."""
        stability = float(np.clip(
            self.stable_updates / max(1, DISPLAY_STABLE_UPDATES), 0.0, 1.0
        ))
        bonus = float(np.clip(DISPLAY_STABILITY_WEIGHT, 0.0, 1.0)) * stability
        return float(np.clip(self.confidence + (1.0 - self.confidence) * bonus, 0.0, 0.99))

    def hold(self, now: float):
        """Keep the previous state briefly when face quality is insufficient."""
        if now - self.last_confident_at > EMOTION_HOLD_SECONDS:
            self.emotion = "neutral"
            self.confidence = self.probabilities.get("neutral", 0.0)
        return self.emotion, self.confidence, self.probabilities.copy()

    def reset(self):
        self.__init__()


class BlendshapeFusion:
    """Agreement-only blendshape reinforcement with CNN-only fallback."""

    def __init__(self, model_path: Path):
        data = json.loads(model_path.read_text(encoding="utf-8"))
        if tuple(data["labels"]) != EMOTION_LABELS:
            raise ValueError("Blendshape fusion label order does not match FER")
        self.feature_names = tuple(data["feature_names"])
        self.mean = np.asarray(data["mean"], dtype=np.float64)
        self.scale = np.asarray(data["scale"], dtype=np.float64)
        self.weights = np.asarray(data["weights"], dtype=np.float64)
        self.bias = np.asarray(data["bias"], dtype=np.float64)

    @staticmethod
    def _softmax(values):
        values = values - np.max(values)
        exponent = np.exp(values)
        return exponent / exponent.sum()

    def apply(self, cnn_probabilities, blendshapes, pose_score=1.0, face_quality=1.0):
        if not blendshapes:
            return cnn_probabilities, None, False
        features = np.asarray(
            [float(blendshapes.get(name, 0.0)) for name in self.feature_names], dtype=np.float64
        )
        standardized = (features - self.mean) / self.scale
        blendshape_probabilities = self._softmax(standardized @ self.weights + self.bias)
        cnn = np.asarray([cnn_probabilities[label] for label in EMOTION_LABELS], dtype=np.float64)
        cnn /= max(1e-12, cnn.sum())

        eligible = (
            face_quality >= GATED_FUSION_MIN_FACE_QUALITY
            and pose_score >= GATED_FUSION_MIN_POSE
            and float(np.max(blendshape_probabilities))
            >= GATED_FUSION_MIN_BLEND_CONFIDENCE
        )
        fusion_applied = False
        fused = cnn
        if eligible:
            cnn_weight = float(np.clip(GATED_FUSION_CNN_WEIGHT, 0.5, 1.0))
            candidate = cnn_weight * cnn + (1.0 - cnn_weight) * blendshape_probabilities
            candidate /= max(1e-12, candidate.sum())
            fused = candidate
            fusion_applied = True

        return (
            {label: float(fused[index]) for index, label in enumerate(EMOTION_LABELS)},
            {label: float(blendshape_probabilities[index]) for index, label in enumerate(EMOTION_LABELS)},
            fusion_applied,
        )


def _callable_accepts_arg_count(fn, count: int) -> bool:
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return False
    positional = 0
    for param in sig.parameters.values():
        if param.kind == inspect.Parameter.VAR_POSITIONAL or param.kind == inspect.Parameter.VAR_KEYWORD:
            return True
        if param.kind in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        ):
            positional += 1
    return positional >= count


def build_mqtt_client(on_nav_moving=None, on_identity_pin=None):
    print("[Vision MQTT] Đang kết nối tới Mosquitto Broker...")
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    nav_topic = VISION_NAV_MOVING_TOPIC.strip() if VISION_NAV_MOVING_TOPIC else ""
    pin_topic = VISION_IDENTITY_PIN_TOPIC.strip() if VISION_IDENTITY_PIN_TOPIC else ""
    pin_status_topic = (
        VISION_IDENTITY_PIN_STATUS_TOPIC.strip() if VISION_IDENTITY_PIN_STATUS_TOPIC else ""
    )

    has_nav = on_nav_moving is not None and bool(nav_topic)
    has_pin = on_identity_pin is not None and bool(pin_topic)
    nav_accepts_lease = _callable_accepts_arg_count(on_nav_moving, 3) if has_nav else False
    pin_accepts_now = _callable_accepts_arg_count(on_identity_pin, 2) if has_pin else False

    if has_nav or has_pin:
        def _on_connect(client_obj, userdata, flags, reason_code=0, properties=None):
            if getattr(reason_code, "is_failure", False) or (
                isinstance(reason_code, int) and reason_code != 0
            ):
                return
            if has_nav:
                try:
                    client_obj.subscribe(nav_topic)
                except Exception as exc:
                    print(f"[Vision MQTT] Lỗi subscribe {nav_topic}: {exc}")
            if has_pin:
                try:
                    client_obj.subscribe(pin_topic, qos=1)
                except TypeError:
                    client_obj.subscribe(pin_topic)
                except Exception as exc:
                    print(f"[Vision MQTT] Lỗi subscribe {pin_topic}: {exc}")

        def _on_message(client_obj, userdata, msg):
            if getattr(msg, "retain", False) is True:
                return
            topic = getattr(msg, "topic", nav_topic)
            if has_nav and topic == nav_topic:
                try:
                    parsed_moving, parsed_lease = parse_navigation_moving_event(msg.payload)
                    if parsed_moving is not None:
                        if nav_accepts_lease:
                            effective_lease = (
                                parsed_lease
                                if parsed_lease is not None
                                else VISION_NAV_MOVING_DEFAULT_LEASE_S
                            )
                            on_nav_moving(
                                parsed_moving,
                                time.monotonic(),
                                effective_lease if parsed_moving else None,
                            )
                        else:
                            on_nav_moving(parsed_moving)
                except Exception as exc:
                    print(f"[Vision MQTT] Lỗi xử lý payload {nav_topic}: {exc}")
                return

            if has_pin and topic == pin_topic:
                try:
                    if pin_accepts_now:
                        status = on_identity_pin(msg.payload, time.monotonic())
                    else:
                        status = on_identity_pin(msg.payload)
                    if isinstance(status, dict) and pin_status_topic:
                        payload_json = json.dumps(status, ensure_ascii=False)
                        try:
                            client_obj.publish(
                                pin_status_topic, payload_json, qos=1, retain=False
                            )
                        except TypeError:
                            client_obj.publish(pin_status_topic, payload_json)
                except Exception as exc:
                    print(f"[Vision MQTT] Lỗi xử lý payload {pin_topic}: {exc}")

        client.on_connect = _on_connect
        client.on_message = _on_message

    try:
        client.connect(MQTT_BROKER, MQTT_PORT, 60)
        client.loop_start()
        print("[Vision MQTT] Kết nối MQTT Broker thành công!")
        return client, True
    except Exception as exc:
        print(f"[Vision MQTT] Không thể kết nối tới MQTT Broker: {exc}")
        return client, False


def empty_payload():
    probabilities = {label: (1.0 if label == "neutral" else 0.0) for label in EMOTION_LABELS}
    return {
        "face_detected": False,
        "face_x": 0.0,
        "face_y": 0.0,
        "raw_face_x": 0.0,
        "raw_face_y": 0.0,
        "face_count": 0,
        "gaze_updated": True,
        "captured_at_ms": int(time.time() * 1000),
        "name": "",
        "emotion": "neutral",
        "emotion_confidence": 1.0,
        "emotion_probabilities": probabilities,
        "raw_emotion": "neutral",
        "raw_emotion_confidence": 1.0,
        "raw_emotion_probabilities": probabilities.copy(),
        "face_quality": 0.0,
        "face_quality_ok": False,
        "fer_updated": False,
        "tta_used": False,
        "fusion_used": False,
        "fusion_agreement": False,
        "expression_guard_used": False,
        "gesture": None,
        "gesture_seq": None,
        "mouth_action_features": {},
    }


def calibrate_fer_probabilities(probabilities):
    values = np.asarray([probabilities[label] for label in EMOTION_LABELS], dtype=np.float64)
    if SAD_PRIOR_WEIGHT != 1.0:
        sad_idx = EMOTION_LABELS.index("sad")
        values[sad_idx] *= SAD_PRIOR_WEIGHT
        values /= max(1e-12, values.sum())
    logits = np.log(np.clip(values, 1e-9, 1.0)) / max(1e-6, FER_TEMPERATURE)
    logits -= logits.max()
    calibrated = np.exp(logits)
    calibrated /= calibrated.sum()
    return {label: float(calibrated[index]) for index, label in enumerate(EMOTION_LABELS)}


def classify_with_adaptive_tta(fer_detector, aligned_frame, aligned_box):
    """Use a flipped second view only when the first prediction is ambiguous."""
    results = fer_detector.detect_emotions(aligned_frame, face_rectangles=[aligned_box])
    if not results:
        return None, False

    probabilities = {
        label: float(results[0]["emotions"].get(label, 0.0)) for label in EMOTION_LABELS
    }
    ranked = sorted(probabilities.values(), reverse=True)
    margin = ranked[0] - ranked[1]
    if margin >= TTA_MARGIN_THRESHOLD:
        return calibrate_fer_probabilities(probabilities), False

    flipped_frame = cv2.flip(aligned_frame, 1)
    x, y, width, height = aligned_box
    flipped_box = (aligned_frame.shape[1] - (x + width), y, width, height)
    flipped_results = fer_detector.detect_emotions(
        flipped_frame, face_rectangles=[flipped_box]
    )
    if not flipped_results:
        return calibrate_fer_probabilities(probabilities), False

    flipped_probabilities = flipped_results[0]["emotions"]
    averaged = {
        label: 0.5 * (probabilities[label] + float(flipped_probabilities.get(label, 0.0)))
        for label in EMOTION_LABELS
    }
    return calibrate_fer_probabilities(averaged), True


@dataclass
class VisionRuntimeState:
    """Mutable per-loop state for hierarchical IMX500 gating + MediaPipe/FER inference."""

    last_cnn_at: float = float("-inf")
    last_face_seen: bool = False
    last_idle_publish_at: float = float("-inf")
    last_person_box_publish_at: float = float("-inf")
    current_emotion: str = "neutral"
    current_confidence: float = 0.0
    current_probabilities: dict[str, float] = field(
        default_factory=lambda: empty_payload()["emotion_probabilities"]
    )
    raw_emotion: str = "neutral"
    raw_confidence: float = 1.0
    raw_probabilities: dict[str, float] = field(
        default_factory=lambda: empty_payload()["raw_emotion_probabilities"]
    )
    blendshape_probabilities: Optional[dict[str, float]] = None
    fusion_applied: bool = False
    npu_frame_count: int = 0
    frame_count: int = 0
    cnn_count: int = 0
    tta_count: int = 0


def _reset_emotion_runtime_state(
    state: VisionRuntimeState,
    smoother: EmotionSmoother,
    tracker,
    gesture_detector,
) -> None:
    smoother.reset()
    if hasattr(tracker, "target_selector") and tracker.target_selector is not None:
        tracker.target_selector.reset()
    if gesture_detector is not None and hasattr(gesture_detector, "reset"):
        gesture_detector.reset()
    defaults = empty_payload()
    state.current_emotion = "neutral"
    state.current_confidence = 0.0
    state.current_probabilities = defaults["emotion_probabilities"]
    state.raw_emotion = "neutral"
    state.raw_confidence = 1.0
    state.raw_probabilities = defaults["raw_emotion_probabilities"]
    state.blendshape_probabilities = None
    state.fusion_applied = False
    state.last_face_seen = False


def process_vision_step(
    frame: np.ndarray,
    metadata: Optional[dict],
    now: float,
    gating: IMX500GatingController,
    tracker,
    fer_detector,
    fusion,
    smoother: EmotionSmoother,
    gaze_processor: GazeSignalProcessor,
    gesture_detector,
    state: Optional[VisionRuntimeState] = None,
    idle_mqtt_interval: float = VISION_IDLE_MQTT_INTERVAL,
    person_box_max_hz: float = 10.0,
    telemetry_recorder: Optional[VisionTelemetryRecorder] = None,
    frame_index: int = 0,
    frame_duration_s: float = 0.0,
) -> dict:
    """Execute one gated vision pipeline step (NPU gate -> optional MediaPipe + FER)."""
    t_step_start = time.perf_counter_ns()
    if state is None:
        state = VisionRuntimeState()

    state.npu_frame_count += 1
    t_gate_0 = time.perf_counter_ns()
    decision = gating.evaluate(metadata, now)
    t_gating_us = (time.perf_counter_ns() - t_gate_0) / 1000.0

    person_box_interval = 1.0 / max(0.1, float(person_box_max_hz))
    if (
        decision.target_box is not None
        and (now - state.last_person_box_publish_at) >= person_box_interval
    ):
        person_box_payload: Optional[dict] = {
            "target_box": list(decision.target_box),
            "box_ratio": round(float(decision.box_ratio), 4),
            "confidence": round(float(decision.confidence), 4),
            "is_active": decision.is_active,
            "reason": decision.reason,
            "captured_at_ms": int(time.time() * 1000),
        }
        state.last_person_box_publish_at = now
    else:
        person_box_payload = None

    if not decision.is_active:
        was_face_seen = state.last_face_seen
        if was_face_seen:
            _reset_emotion_runtime_state(state, smoother, tracker, gesture_detector)

        should_publish_detection = was_face_seen or (
            (now - state.last_idle_publish_at) >= idle_mqtt_interval
        )
        if should_publish_detection:
            payload: Optional[dict] = empty_payload()
            status, ids = tracker.identity.identify([], now)
            payload.update(
                vision_epoch=tracker.identity.epoch,
                identity_status=status,
                face_ids=ids,
            )
            gaze = gaze_processor.missing(now)
            payload["gaze_updated"] = gaze.should_emit
            state.last_idle_publish_at = now
        else:
            payload = None

        t_total_us = (time.perf_counter_ns() - t_step_start) / 1000.0
        t_unaccounted = round(t_total_us - t_gating_us, 2)
        telemetry = LatencyBreakdown(
            t_gating_us=t_gating_us,
            t_landmark_us=None,
            t_identity_us=None,
            t_fer_us=None,
            t_fusion_us=None,
            t_gaze_us=None,
            t_gesture_us=None,
            t_mqtt_us=None,
            t_unaccounted_us=t_unaccounted,
            t_total_us=t_total_us,
            frame_index=frame_index,
            is_active=False,
            face_detected=False,
            timestamp_ns=t_step_start,
            frame_duration_s=frame_duration_s,
        )
        if telemetry_recorder is not None:
            telemetry_recorder.record_step(telemetry)

        return {
            "gated_idle": True,
            "should_publish_detection": should_publish_detection,
            "payload": payload,
            "person_box_payload": person_box_payload,
            "decision": decision,
            "telemetry": telemetry,
        }

    state.frame_count += 1
    t_tr_0 = time.perf_counter_ns()
    tracked = tracker.track(frame, int(now * 1000))
    t_tr_elapsed_us = (time.perf_counter_ns() - t_tr_0) / 1000.0
    t_landmark_us = float(getattr(tracker, "last_landmark_us", t_tr_elapsed_us))
    raw_identity_us = getattr(tracker, "last_identity_us", getattr(tracker, "last_sface_us", None))
    t_identity_us = float(raw_identity_us) if raw_identity_us is not None else None

    t_fer_us: Optional[float] = None
    t_fusion_us: Optional[float] = None
    t_gaze_us: Optional[float] = None
    t_gesture_us: Optional[float] = None
    face_detected = False

    if tracked is None:
        payload = empty_payload()
        status, ids = tracker.identity.identify([], now)
        payload.update(
            vision_epoch=tracker.identity.epoch,
            identity_status=status,
            face_ids=ids,
        )
        gaze = gaze_processor.missing(now)
        payload["gaze_updated"] = gaze.should_emit
        if state.last_face_seen:
            _reset_emotion_runtime_state(state, smoother, tracker, gesture_detector)
        else:
            state.last_face_seen = False
    else:
        face_detected = True
        box, aligned_frame, aligned_box, face_quality, quality_metrics, extras = tracked
        x, y, w, h = box
        should_run_cnn = (not state.last_face_seen) or (
            now - state.last_cnn_at >= CNN_INTERVAL
        )
        fer_updated = False
        tta_used = False
        if should_run_cnn and face_quality >= FACE_QUALITY_THRESHOLD:
            # Supplying MediaPipe's rectangle bypasses FER's Haar detector while
            # retaining FER's exact crop/gray/resize/normalize/CNN pipeline.
            t_fer_0 = time.perf_counter_ns()
            probabilities, tta_used = classify_with_adaptive_tta(
                fer_detector, aligned_frame, aligned_box
            )
            t_fer_us = (time.perf_counter_ns() - t_fer_0) / 1000.0
            if probabilities:
                state.blendshape_probabilities = None
                state.fusion_applied = False
                if fusion is not None:
                    t_fu_0 = time.perf_counter_ns()
                    (
                        probabilities,
                        state.blendshape_probabilities,
                        state.fusion_applied,
                    ) = fusion.apply(
                        probabilities,
                        extras["blendshapes"],
                        quality_metrics.get("pose", 1.0),
                        face_quality,
                    )
                    t_fusion_us = (time.perf_counter_ns() - t_fu_0) / 1000.0
                state.raw_probabilities = probabilities
                state.raw_emotion = max(
                    state.raw_probabilities, key=state.raw_probabilities.get
                )
                state.raw_confidence = state.raw_probabilities[state.raw_emotion]
                (
                    state.current_emotion,
                    state.current_confidence,
                    state.current_probabilities,
                ) = smoother.update(state.raw_probabilities, now)
                fer_updated = True
                state.tta_count += int(tta_used)
            state.last_cnn_at = now
            state.cnn_count += 1
        elif face_quality < FACE_QUALITY_THRESHOLD:
            (
                state.current_emotion,
                state.current_confidence,
                state.current_probabilities,
            ) = smoother.hold(now)

        frame_height, frame_width = frame.shape[:2]
        raw_face_x = np.clip(
            ((x + w / 2) - frame_width / 2) / (frame_width / 2), -1.0, 1.0
        )
        raw_face_y = np.clip(
            ((y + h / 2) - frame_height / 2) / (frame_height / 2), -1.0, 1.0
        )
        t_gz_0 = time.perf_counter_ns()
        gaze = gaze_processor.update(float(raw_face_x), float(raw_face_y), now)
        t_gaze_us = (time.perf_counter_ns() - t_gz_0) / 1000.0
        payload = {
            "face_detected": True,
            "face_x": round(gaze.x, 4),
            "face_y": round(gaze.y, 4),
            "raw_face_x": round(float(raw_face_x), 4),
            "raw_face_y": round(float(raw_face_y), 4),
            "face_count": extras["face_count"],
            "vision_epoch": extras["vision_epoch"],
            "identity_status": extras["identity_status"],
            "face_ids": extras["face_ids"],
            "gaze_updated": gaze.should_emit,
            "captured_at_ms": int(time.time() * 1000),
            "name": "Khách",
            "emotion": state.current_emotion,
            "emotion_confidence": round(float(state.current_confidence), 4),
            "emotion_probabilities": {
                label: round(float(value), 4)
                for label, value in state.current_probabilities.items()
            },
            "raw_emotion": state.raw_emotion,
            "raw_emotion_confidence": round(float(state.raw_confidence), 4),
            "raw_emotion_probabilities": {
                label: round(float(value), 4)
                for label, value in state.raw_probabilities.items()
            },
            "face_quality": round(float(face_quality), 4),
            "face_quality_ok": face_quality >= FACE_QUALITY_THRESHOLD,
            "face_quality_metrics": quality_metrics,
            "fer_updated": fer_updated,
            "tta_used": tta_used,
            "fusion_used": state.fusion_applied,
            "fusion_agreement": (
                max(state.raw_probabilities, key=state.raw_probabilities.get)
                == max(
                    state.blendshape_probabilities,
                    key=state.blendshape_probabilities.get,
                )
                if state.blendshape_probabilities is not None
                else False
            ),
            "expression_guard_used": False,
            "mouth_action_features": {
                name: round(float(extras["blendshapes"].get(name, 0.0)), 4)
                for name in (
                    "mouthSmileLeft", "mouthSmileRight",
                    "mouthFrownLeft", "mouthFrownRight",
                    "mouthPucker", "mouthPressLeft", "mouthPressRight",
                    "mouthRollLower", "mouthRollUpper", "mouthClose",
                    "mouthShrugLower", "mouthShrugUpper",
                    "eyeSquintLeft", "eyeSquintRight",
                    "eyeBlinkLeft", "eyeBlinkRight",
                    "browDownLeft", "browDownRight", "browInnerUp",
                    "eyeWideLeft", "eyeWideRight", "jawOpen",
                )
            },
            "blendshape_probabilities": (
                {
                    label: round(float(value), 4)
                    for label, value in state.blendshape_probabilities.items()
                }
                if state.blendshape_probabilities is not None
                else {}
            ),
        }

        # Gesture detection from blendshapes
        t_gt_0 = time.perf_counter_ns()
        gesture_events = (
            gesture_detector.update(extras["blendshapes"], now)
            if gesture_detector is not None
            else []
        )
        t_gesture_us = (time.perf_counter_ns() - t_gt_0) / 1000.0
        if gesture_events:
            latest_event = gesture_events[-1]
            payload["gesture"] = latest_event.gesture.name.lower()
            payload["gesture_seq"] = latest_event.seq
            payload["gesture_session_id"] = (
                latest_event.session_id or gesture_detector.session_id
            )
        else:
            payload["gesture"] = None
            payload["gesture_seq"] = None
            payload["gesture_session_id"] = None

        state.last_face_seen = True
        fh_img, fw_img = frame.shape[:2]
        if fw_img > 0 and fh_img > 0:
            payload["bbox"] = [
                round(x / float(fw_img), 4),
                round(y / float(fh_img), 4),
                round(w / float(fw_img), 4),
                round(h / float(fh_img), 4),
            ]
        if SHOW_WINDOW and frame is not None:
            overlay_confidence = smoother.display_confidence()
            if quality_metrics.get("pose", 1.0) < 0.30:
                overlay_confidence = min(overlay_confidence, 0.70)
            elif quality_metrics.get("pose", 1.0) < 0.65:
                overlay_confidence = min(overlay_confidence, 0.84)
            cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
            label_name = f"{payload.get('name')} | " if payload.get("name") else ""
            cv2.putText(
                frame,
                f"{label_name}{state.current_emotion}: {overlay_confidence:.2f}",
                (x, max(25, y - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 0),
                2,
            )

    t_total_us = (time.perf_counter_ns() - t_step_start) / 1000.0
    sum_stages = sum(
        v for v in [t_gating_us, t_landmark_us, t_identity_us, t_fer_us, t_fusion_us, t_gaze_us, t_gesture_us]
        if v is not None
    )
    t_unaccounted = round(t_total_us - sum_stages, 2)
    telemetry = LatencyBreakdown(
        t_gating_us=t_gating_us,
        t_landmark_us=t_landmark_us,
        t_identity_us=t_identity_us,
        t_fer_us=t_fer_us,
        t_fusion_us=t_fusion_us,
        t_gaze_us=t_gaze_us,
        t_gesture_us=t_gesture_us,
        t_mqtt_us=None,
        t_unaccounted_us=t_unaccounted,
        t_total_us=t_total_us,
        frame_index=frame_index,
        is_active=True,
        face_detected=face_detected,
        timestamp_ns=t_step_start,
        frame_duration_s=frame_duration_s,
    )
    if telemetry_recorder is not None:
        telemetry_recorder.record_step(telemetry)

    return {
        "gated_idle": False,
        "should_publish_detection": True,
        "payload": payload,
        "person_box_payload": person_box_payload,
        "decision": decision,
        "telemetry": telemetry,
    }


def run(
    camera: Optional[FrameSource] = None,
    telemetry_recorder: Optional[VisionTelemetryRecorder] = None,
):
    # Keep the existing FER CNN and all preprocessing inside detect_emotions().
    fer_detector = FER(
        cascade_file=str(BASE_DIR / "haarcascade_frontalface_default.xml"),
        mtcnn=False,
        min_neighbors=9,
        min_face_size=80,
    )
    fusion = None
    if ENABLE_PERSONAL_FUSION and BLENDSHAPE_FUSION_MODEL.exists():
        try:
            fusion = BlendshapeFusion(BLENDSHAPE_FUSION_MODEL)
            print(
                f"[Vision Fusion] Đã nạp gated fusion 70/30: "
                f"{BLENDSHAPE_FUSION_MODEL.name} (sad prior {SAD_PRIOR_WEIGHT:.2f}x)"
            )
        except Exception as exc:
            print(f"[Vision Fusion] Không thể nạp model, fallback CNN: {exc}")
    else:
        print("[Vision FER] Gated fusion không khả dụng; dùng CNN FER2013 chuẩn.")
    tracker = MediaPipeFaceTracker(
        MEDIAPIPE_MODEL, output_face_blendshapes=True
    )
    smoother = EmotionSmoother()
    gaze_processor = GazeSignalProcessor(
        alpha=GAZE_EMA_ALPHA,
        dead_zone=GAZE_DEAD_ZONE,
        max_amplitude=GAZE_MAX_AMPLITUDE,
        send_hz=GAZE_SEND_HZ,
    )
    from gesture_detector import GestureDetector
    gesture_detector = GestureDetector()

    client = None
    mqtt_connected = False
    try:
        if camera is None:
            camera = PiCameraStream()
        cam_w = getattr(camera, "width", FRAME_WIDTH)
        cam_h = getattr(camera, "height", FRAME_HEIGHT)
        gating = IMX500GatingController(
            frame_size=(cam_w, cam_h),
            min_confidence=VISION_GATING_MIN_CONF,
            min_box_ratio=VISION_GATING_MIN_BOX_RATIO,
            min_dwell_seconds=VISION_GATING_DWELL_SECONDS,
            hold_seconds=VISION_GATING_HOLD_SECONDS,
            npu_active=camera.npu_active,
        )
        pin_cb = getattr(tracker.identity, "handle_pin_command", None)
        if pin_cb is not None and _callable_accepts_arg_count(build_mqtt_client, 2):
            client, mqtt_connected = build_mqtt_client(
                on_nav_moving=gating.set_robot_moving,
                on_identity_pin=pin_cb,
            )
        else:
            client, mqtt_connected = build_mqtt_client(
                on_nav_moving=gating.set_robot_moving
            )
        state = VisionRuntimeState()
        stats_started = time.monotonic()
        last_frame_now: Optional[float] = None
        mjpeg_srv = None
        try:
            from mjpeg_server import maybe_start_from_env as _start_mjpeg
            mjpeg_srv = _start_mjpeg()
        except Exception as _mjpeg_exc:
            print(f"[Vision MJPEG] Disabled: {_mjpeg_exc}")

        print(f"Bắt đầu MediaPipe + CNN FER ({CNN_FPS:g} CNN FPS). Nhấn ESC để thoát...")
        while True:
            ok, frame, metadata = camera.read_with_metadata()
            if not ok or frame is None:
                print("Không thể nhận diện khung hình từ camera.")
                break

            now = time.monotonic()
            frame_duration_s = max(0.0, now - last_frame_now) if last_frame_now is not None else 0.0
            last_frame_now = now

            step = process_vision_step(
                frame=frame,
                metadata=metadata,
                now=now,
                gating=gating,
                tracker=tracker,
                fer_detector=fer_detector,
                fusion=fusion,
                smoother=smoother,
                gaze_processor=gaze_processor,
                gesture_detector=gesture_detector,
                state=state,
                idle_mqtt_interval=VISION_IDLE_MQTT_INTERVAL,
                person_box_max_hz=VISION_PERSON_BOX_MAX_HZ,
                telemetry_recorder=telemetry_recorder,
                frame_index=state.npu_frame_count - 1,
                frame_duration_s=frame_duration_s,
            )
            decision = step["decision"]

            if mjpeg_srv is not None:
                # Keep MJPEG stream 100% clean (no blurry JPEG-baked boxes); Dashboard draws crisp HiDPI vector Face bbox
                mjpeg_srv.update_frame(frame)

            if mqtt_connected:
                live_fps = round(state.npu_frame_count / max(0.2, now - stats_started), 1)
                if step["should_publish_detection"] and step["payload"] is not None:
                    try:
                        step["payload"]["fps"] = live_fps
                        client.publish(
                            MQTT_TOPIC, json.dumps(step["payload"], ensure_ascii=False)
                        )
                    except Exception as exc:
                        print(f"[Vision MQTT] Lỗi gửi dữ liệu: {exc}")
                if step["person_box_payload"] is not None and VISION_PERSON_BOX_TOPIC:
                    try:
                        step["person_box_payload"]["fps"] = live_fps
                        client.publish(
                            VISION_PERSON_BOX_TOPIC,
                            json.dumps(step["person_box_payload"], ensure_ascii=False),
                        )
                    except Exception as exc:
                        print(f"[Vision MQTT] Lỗi gửi person_boxes: {exc}")

            elapsed = now - stats_started
            if elapsed >= 5.0:
                print(
                    f"[Vision PERF] npu={state.npu_frame_count / elapsed:.1f} FPS, "
                    f"tracking={state.frame_count / elapsed:.1f} FPS, "
                    f"cnn={state.cnn_count / elapsed:.1f} FPS, "
                    f"tta={state.tta_count / elapsed:.1f}/s, "
                    f"gate={decision.reason}"
                )
                state.npu_frame_count = 0
                state.frame_count = 0
                state.cnn_count = 0
                state.tta_count = 0
                stats_started = now

            if SHOW_WINDOW:
                cv2.imshow("Camera AI - Emotion Detection", frame)
                if cv2.waitKey(1) & 0xFF == 27:
                    print("Thoát chương trình nhận diện...")
                    break
            elif step["gated_idle"] and VISION_IDLE_SLEEP_SECONDS > 0:
                # Keep stream smooth while a live dashboard viewer is connected
                if mjpeg_srv is not None and mjpeg_srv.has_clients():
                    time.sleep(min(0.015, VISION_IDLE_SLEEP_SECONDS))
                else:
                    time.sleep(VISION_IDLE_SLEEP_SECONDS)
    except KeyboardInterrupt:
        print("Dừng chương trình nhận diện theo yêu cầu...")
    finally:
        if camera is not None:
            camera.release()
        tracker.close()
        cv2.destroyAllWindows()
        if mqtt_connected and client is not None:
            client.loop_stop()
            client.disconnect()


if __name__ == "__main__":
    run()
