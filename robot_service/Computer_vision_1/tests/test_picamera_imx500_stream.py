from __future__ import annotations

import json
import sys
import types
from dataclasses import dataclass

import numpy as np
import pytest

import emotion_detection


@dataclass
class _RectObj:
    x: int
    y: int
    width: int
    height: int


def test_resolve_imx500_model_config_parses_json_and_fallback_rpk(tmp_path):
    fake_rpk = tmp_path / "network.rpk"
    fake_rpk.write_bytes(b"RPK_FIRMWARE")

    config_json = tmp_path / "imx500_mobilenet_ssd.json"
    config_json.write_text(
        json.dumps(
            {
                "imx500_object_detection": {
                    "network_file": str(fake_rpk),
                    "classes": ["person", "-", "car"],
                    "threshold": 0.62,
                }
            }
        ),
        encoding="utf-8",
    )

    rpk_path, labels, threshold = emotion_detection.resolve_imx500_model_config(
        str(config_json), str(tmp_path / "unused_fallback.rpk")
    )
    assert rpk_path == str(fake_rpk)
    assert labels == ["person", "-", "car"]
    assert threshold == pytest.approx(0.62)

    # Missing JSON falls back to existing fallback_rpk_path with default COCO labels (index 0 = "person")
    fb_rpk, fb_labels, fb_thresh = emotion_detection.resolve_imx500_model_config(
        str(tmp_path / "missing_config.json"), str(fake_rpk)
    )
    assert fb_rpk == str(fake_rpk)
    assert fb_labels[0] == "person"
    assert fb_thresh == pytest.approx(0.55)

    # Direct .rpk passed as config_path also resolves with default COCO labels
    direct_rpk, direct_labels, direct_thresh = emotion_detection.resolve_imx500_model_config(
        str(fake_rpk), str(tmp_path / "missing_fallback.rpk")
    )
    assert direct_rpk == str(fake_rpk)
    assert direct_labels[0] == "person"
    assert direct_thresh == pytest.approx(0.55)

    # JSON pointing to nonexistent .rpk and missing fallback returns (None, [], 0.55)
    broken_json = tmp_path / "broken.json"
    broken_json.write_text(
        json.dumps(
            {
                "imx500_object_detection": {
                    "network_file": str(tmp_path / "does_not_exist.rpk"),
                    "classes": ["person"],
                    "threshold": 0.70,
                }
            }
        ),
        encoding="utf-8",
    )
    # JSON pointing to nonexistent .rpk falls back to existing fallback_rpk_path with default COCO labels
    fb2_rpk, fb2_labels, fb2_thresh = emotion_detection.resolve_imx500_model_config(
        str(broken_json), str(fake_rpk)
    )
    assert fb2_rpk == str(fake_rpk)
    assert len(fb2_labels) > 1 and fb2_labels[0] == "person"
    assert fb2_thresh == pytest.approx(0.55)

    none_rpk, empty_labels, default_thresh = emotion_detection.resolve_imx500_model_config(
        str(broken_json), str(tmp_path / "also_missing.rpk")
    )
    assert none_rpk is None
    assert empty_labels == []
    assert default_thresh == pytest.approx(0.55)


def test_decode_imx500_detections_converts_person_boxes():
    converted_calls: list[tuple] = []

    class FakeIMX500Normalized:
        network_intrinsics = None

        def get_input_size(self):
            return (320, 320)

        def get_outputs(self, metadata, add_batch=True):
            assert add_batch is True
            boxes = np.array(
                [
                    [
                        [0.10, 0.20, 0.80, 0.60],  # person, valid
                        [0.05, 0.05, 0.50, 0.50],  # person, low score (0.18 < 0.30)
                        [0.15, 0.15, 0.45, 0.45],  # "-" label -> skipped
                        [0.20, 0.30, 0.70, 0.80],  # zero width after conversion -> skipped
                        [0.30, 0.40, 0.60, 0.90],  # car, valid
                    ]
                ],
                dtype=np.float32,
            )
            scores = np.array([[0.85, 0.18, 0.91, 0.77, 0.60]], dtype=np.float32)
            classes = np.array([[0.0, 0.0, 1.0, 0.0, 2.0]], dtype=np.float32)
            return (boxes, scores, classes)

        def convert_inference_coords(self, coords, metadata, picam2, stream="main"):
            converted_calls.append((coords, stream))
            assert isinstance(coords, tuple) and len(coords) == 4
            assert all(type(v) is float for v in coords)
            if coords[0] == pytest.approx(0.20):
                return (50, 60, 0, 100)
            if coords[0] == pytest.approx(0.10):
                return (100, 50, 200, 320)
            return (400, 120, 80, 60)

    fake_picam2 = object()
    raw_meta = {"CnnOutputTensor": [1, 2, 3]}
    detections = emotion_detection.decode_imx500_detections(
        FakeIMX500Normalized(),
        fake_picam2,
        raw_meta,
        labels=["person", "-", "car"],
        min_score=0.30,
    )

    assert len(converted_calls) == 3  # low-score & "-" skipped before or without output
    assert detections == [
        {"category": "person", "confidence": pytest.approx(0.85), "box": [100, 50, 200, 320]},
        {"category": "car", "confidence": pytest.approx(0.60), "box": [400, 120, 80, 60]},
    ]

    # Case 2: Unnormalized [0, 320] boxes in (4, N) shape + bbox_order="xy" + Rect object return
    unnorm_calls: list[tuple] = []

    class FakeIntrinsics:
        bbox_normalization = True
        bbox_order = "xy"
        labels = ["person", "bicycle"]

    class FakeIMX500Unnormalized:
        network_intrinsics = FakeIntrinsics()

        def get_input_size(self):
            return (320, 320)

        def get_outputs(self, metadata, add_batch=True):
            # Shape (1, 4, 2) -> np_outputs[0][0] has shape (4, 2)
            boxes_4_n = np.array(
                [
                    [32.0, 16.0],   # x0
                    [64.0, 16.0],   # y0
                    [192.0, 80.0],  # x1
                    [288.0, 80.0],  # y1
                ],
                dtype=np.float32,
            )[np.newaxis, ...]
            scores = np.array([[0.92, 0.10]], dtype=np.float32)
            classes = np.array([[0.0, 1.0]], dtype=np.float32)
            return (boxes_4_n, scores, classes)

        def convert_inference_coords(self, coords, metadata, picam2, stream="main"):
            unnorm_calls.append(coords)
            assert all(type(v) is float for v in coords)
            return _RectObj(x=64, y=96, width=320, height=336)

    detections_unnorm = emotion_detection.decode_imx500_detections(
        FakeIMX500Unnormalized(),
        fake_picam2,
        raw_meta,
        labels=[],
        min_score=0.30,
    )
    assert len(unnorm_calls) == 1
    # (32, 64, 192, 288) / 320 = (0.1, 0.2, 0.6, 0.9), swapped "xy" -> (0.2, 0.1, 0.9, 0.6)
    assert unnorm_calls[0] == pytest.approx((0.2, 0.1, 0.9, 0.6))
    assert detections_unnorm == [
        {"category": "person", "confidence": pytest.approx(0.92), "box": [64, 96, 320, 336]}
    ]

    # Case 3: Unnormalized [0, 320] boxes with a NaN padded row and network_intrinsics=None
    nan_calls: list[tuple] = []

    class FakeIMX500WithNaNRow:
        network_intrinsics = None

        def get_input_size(self):
            return (320, 320)

        def get_outputs(self, metadata, add_batch=True):
            boxes = np.array(
                [[[32.0, 64.0, 160.0, 256.0], [np.nan, np.nan, np.nan, np.nan]]],
                dtype=np.float32,
            )
            scores = np.array([[0.81, 0.95]], dtype=np.float32)
            classes = np.array([[0.0, 0.0]], dtype=np.float32)
            return (boxes, scores, classes)

        def convert_inference_coords(self, coords, metadata, picam2, stream="main"):
            nan_calls.append(coords)
            return (40, 80, 180, 260)

    detections_nan = emotion_detection.decode_imx500_detections(
        FakeIMX500WithNaNRow(), fake_picam2, raw_meta, labels=["person"], min_score=0.30
    )
    assert nan_calls == [pytest.approx((0.1, 0.2, 0.5, 0.8))]
    assert detections_nan == [
        {"category": "person", "confidence": pytest.approx(0.81), "box": [40, 80, 180, 260]}
    ]

    # Case 4: Missing / empty tensors returns []
    class FakeIMX500Empty:
        def get_outputs(self, metadata, add_batch=True):
            return ([], [], [])

    assert emotion_detection.decode_imx500_detections(
        FakeIMX500Empty(), fake_picam2, {}, labels=["person"]
    ) == []


def test_picamera_stream_releases_request_even_on_decode_error():
    frame_rgb = np.zeros((480, 640, 3), dtype=np.uint8)
    frame_rgb[10, 20] = [12, 34, 56]

    class FakeRequest:
        def __init__(self, fail_make_array: bool = False, meta: dict | None = None):
            self.fail_make_array = fail_make_array
            self.meta = meta if meta is not None else {"CnnOutputTensor": [1]}
            self.release_count = 0

        def make_array(self, name: str = "main"):
            assert name == "main"
            if self.fail_make_array:
                raise RuntimeError("DMA buffer error")
            return frame_rgb

        def get_metadata(self):
            return self.meta

        def release(self):
            self.release_count += 1

    requests_issued: list[FakeRequest] = []

    class FakePicam2:
        def __init__(self):
            self.next_request: FakeRequest | None = None

        def capture_request(self):
            req = self.next_request or FakeRequest()
            self.next_request = None
            requests_issued.append(req)
            return req

    class FakeIMX500:
        network_intrinsics = None

        def __init__(self):
            self.raise_on_outputs = False

        def get_input_size(self):
            return (320, 320)

        def get_outputs(self, metadata, add_batch=True):
            if self.raise_on_outputs:
                raise ValueError("corrupted NPU output tensor")
            boxes = np.array([[[0.1, 0.1, 0.8, 0.8]]], dtype=np.float32)
            scores = np.array([[0.88]], dtype=np.float32)
            classes = np.array([[0.0]], dtype=np.float32)
            return (boxes, scores, classes)

        def convert_inference_coords(self, coords, metadata, picam2, stream="main"):
            return (80, 60, 240, 300)

        def get_kpi_info(self, metadata):
            return (11.5, 2.3)

    stream = emotion_detection.PiCameraStream.__new__(emotion_detection.PiCameraStream)
    stream.width = 640
    stream.height = 480
    stream.picam2 = FakePicam2()
    stream.cap = None
    stream.use_picam2 = True
    stream.imx500 = FakeIMX500()
    stream.npu_active = True
    stream.imx500_labels = ["person"]
    stream.imx500_threshold = 0.55

    # 1. Backward-compatible read() returns 2-tuple (True, frame) and releases request
    ok, got_frame = stream.read()
    assert ok is True
    assert got_frame is frame_rgb
    assert requests_issued[-1].release_count == 1

    # 2. Normal read_with_metadata() returns 3-tuple and releases request
    ok2, got_frame2, meta2 = stream.read_with_metadata()
    assert ok2 is True
    assert got_frame2 is frame_rgb
    assert meta2 == {
        "npu_active": True,
        "post_process_results": [
            {"category": "person", "confidence": pytest.approx(0.88), "box": [80, 60, 240, 300]}
        ],
        "cnn_kpi_ms": (11.5, 2.3),
        "raw_has_tensor": True,
    }
    assert requests_issued[-1].release_count == 1

    # 3. Error during NPU tensor decode keeps valid camera frame AND releases request once
    stream.imx500.raise_on_outputs = True
    ok3, got_frame3, meta3 = stream.read_with_metadata()
    assert ok3 is True
    assert got_frame3 is frame_rgb
    assert meta3["npu_active"] is True
    assert meta3["post_process_results"] == []
    assert meta3["cnn_kpi_ms"] is None
    assert meta3["raw_has_tensor"] is True
    assert requests_issued[-1].release_count == 1

    # 4. Error in make_array("main") returns (False, None, ...) AND still releases request once
    failing_req = FakeRequest(fail_make_array=True)
    stream.picam2.next_request = failing_req
    ok4, got_frame4, meta4 = stream.read_with_metadata()
    assert ok4 is False
    assert got_frame4 is None
    assert meta4 == {"npu_active": True, "post_process_results": []}
    assert failing_req.release_count == 1


def test_picamera_stream_opencv_fallback_sets_npu_inactive(monkeypatch):
    monkeypatch.setitem(sys.modules, "picamera2", None)
    fake_frame = np.ones((480, 640, 3), dtype=np.uint8) * 42

    class FakeCapture:
        def __init__(self, src, api_preference=None):
            self.src = src
            self.api_preference = api_preference
            self.released = False
            self.props: dict[int, float] = {}

        def isOpened(self):
            # GStreamer pipeline fails, index 0 webcam succeeds
            return self.src == 0

        def set(self, prop_id, value):
            self.props[prop_id] = value
            return True

        def read(self):
            return True, fake_frame

        def release(self):
            self.released = True

    created_caps: list[FakeCapture] = []

    def fake_videocapture(*args, **kwargs):
        cap = FakeCapture(*args, **kwargs)
        created_caps.append(cap)
        return cap

    monkeypatch.setattr(emotion_detection.cv2, "VideoCapture", fake_videocapture)

    stream = emotion_detection.PiCameraStream(width=640, height=480)
    assert stream.use_picam2 is False
    assert stream.npu_active is False
    assert stream.imx500 is None

    ok, frame, meta = stream.read_with_metadata()
    assert ok is True
    assert frame is fake_frame
    assert meta == {"npu_active": False, "post_process_results": []}

    ok_legacy, frame_legacy = stream.read()
    assert ok_legacy is True
    assert frame_legacy is fake_frame

    stream.release()
    assert created_caps[-1].released is True


def test_picamera_stream_initializes_imx500_before_picamera2_and_cleans_up(monkeypatch, tmp_path):
    events: list[tuple] = []
    fake_rpk = tmp_path / "ssd.rpk"
    fake_rpk.write_bytes(b"RPK")
    config_json = tmp_path / "ssd.json"
    config_json.write_text(
        json.dumps(
            {
                "imx500_object_detection": {
                    "network_file": str(fake_rpk),
                    "classes": ["person", "cat"],
                    "threshold": 0.55,
                }
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("VISION_ENABLE_IMX500", "1")
    monkeypatch.setenv("IMX500_CONFIG_PATH", str(config_json))

    class FakeIMX500Driver:
        def __init__(self, rpk_path: str):
            events.append(("IMX500.__init__", rpk_path))
            self.camera_num = 1

    class FakePicamera2Driver:
        def __init__(self, camera_num=None):
            events.append(("Picamera2.__init__", camera_num))
            self.configured_with = None

        def create_preview_configuration(self, main=None):
            events.append(("create_preview_configuration", main))
            return {"main": main}

        def configure(self, config):
            self.configured_with = config
            events.append(("configure", config))

        def start(self):
            events.append(("start",))

        def stop(self):
            events.append(("stop",))
            raise RuntimeError("already stopped")

        def close(self):
            events.append(("close",))

    picam2_mod = types.ModuleType("picamera2")
    picam2_mod.Picamera2 = FakePicamera2Driver
    devices_mod = types.ModuleType("picamera2.devices")
    imx500_mod = types.ModuleType("picamera2.devices.imx500")
    imx500_mod.IMX500 = FakeIMX500Driver

    monkeypatch.setitem(sys.modules, "picamera2", picam2_mod)
    monkeypatch.setitem(sys.modules, "picamera2.devices", devices_mod)
    monkeypatch.setitem(sys.modules, "picamera2.devices.imx500", imx500_mod)

    stream = emotion_detection.PiCameraStream(width=640, height=480)
    assert stream.use_picam2 is True
    assert stream.npu_active is True
    assert stream.imx500 is not None
    assert events[:3] == [
        ("IMX500.__init__", str(fake_rpk)),
        ("Picamera2.__init__", 1),
        ("create_preview_configuration", {"format": "RGB888", "size": (640, 480)}),
    ]

    # Even if stop() raises, close() must still execute and imx500 reference must be cleared
    stream.release()
    assert ("stop",) in events
    assert ("close",) in events
    assert stream.imx500 is None
    assert stream.npu_active is False


def test_picamera_stream_respects_vision_enable_imx500_and_imx500_init_failure(monkeypatch, tmp_path):
    fake_rpk = tmp_path / "ssd.rpk"
    fake_rpk.write_bytes(b"RPK")
    monkeypatch.setenv("IMX500_CONFIG_PATH", str(fake_rpk))

    calls: list[tuple] = []
    raise_imx500 = False

    class FakeIMX500Driver:
        def __init__(self, rpk_path: str):
            calls.append(("IMX500", rpk_path))
            if raise_imx500:
                raise RuntimeError("IMX500 hardware not detected")
            self.camera_num = 0

    class FakePicamera2Driver:
        def __init__(self, camera_num=None):
            calls.append(("Picamera2", camera_num))

        def create_preview_configuration(self, main=None):
            return {"main": main}

        def configure(self, config):
            pass

        def start(self):
            pass

        def stop(self):
            pass

        def close(self):
            pass

    picam2_mod = types.ModuleType("picamera2")
    picam2_mod.Picamera2 = FakePicamera2Driver
    devices_mod = types.ModuleType("picamera2.devices")
    imx500_mod = types.ModuleType("picamera2.devices.imx500")
    imx500_mod.IMX500 = FakeIMX500Driver

    monkeypatch.setitem(sys.modules, "picamera2", picam2_mod)
    monkeypatch.setitem(sys.modules, "picamera2.devices", devices_mod)
    monkeypatch.setitem(sys.modules, "picamera2.devices.imx500", imx500_mod)

    # Disabled via VISION_ENABLE_IMX500="false"
    monkeypatch.setenv("VISION_ENABLE_IMX500", "false")
    stream_disabled = emotion_detection.PiCameraStream(width=640, height=480)
    assert stream_disabled.use_picam2 is True
    assert stream_disabled.npu_active is False
    assert stream_disabled.imx500 is None
    assert calls == [("Picamera2", None)]
    stream_disabled.release()

    # Enabled, but IMX500 driver raises -> falls back to standard Picamera2() with npu_active=False
    calls.clear()
    raise_imx500 = True
    monkeypatch.setenv("VISION_ENABLE_IMX500", "1")
    stream_fallback = emotion_detection.PiCameraStream(width=640, height=480)
    assert stream_fallback.use_picam2 is True
    assert stream_fallback.npu_active is False
    assert stream_fallback.imx500 is None
    assert calls == [("IMX500", str(fake_rpk)), ("Picamera2", None)]
    stream_fallback.release()
