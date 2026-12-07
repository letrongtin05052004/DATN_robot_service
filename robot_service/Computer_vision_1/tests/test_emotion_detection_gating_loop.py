from __future__ import annotations

import json
import types
import numpy as np
import pytest

import emotion_detection
from gaze_tracking import FaceTargetSelector, GazeSignalProcessor
from gesture_detector import GestureDetector
from imx500_gating import IMX500GatingController


class _FakeIdentity:
    def __init__(self, epoch: str = "epoch-test-123"):
        self.epoch = epoch
        self.calls: list[tuple[list, float]] = []

    def identify(self, features, now: float):
        self.calls.append((list(features), float(now)))
        if not features:
            return "ok", []
        return "ok", ["face-1"]


class _FakeTargetSelector(FaceTargetSelector):
    def __init__(self):
        super().__init__()
        self.reset_calls = 0

    def reset(self) -> None:
        self.reset_calls += 1
        super().reset()


class _FakeTracker:
    def __init__(self, tracked_result=None):
        self.tracked_result = tracked_result
        self.track_calls: list[tuple[int, tuple[int, ...]]] = []
        self.target_selector = _FakeTargetSelector()
        self.identity = _FakeIdentity()
        self.closed = False

    def track(self, frame: np.ndarray, timestamp_ms: int):
        self.track_calls.append((int(timestamp_ms), tuple(frame.shape)))
        if callable(self.tracked_result):
            return self.tracked_result(frame, timestamp_ms)
        return self.tracked_result

    def close(self):
        self.closed = True


class _FakeFER:
    def __init__(self, emotions: dict[str, float] | None = None):
        self.calls: list[list[tuple[int, int, int, int]]] = []
        self.emotions = emotions or {
            "angry": 0.01,
            "disgust": 0.01,
            "fear": 0.01,
            "happy": 0.90,
            "sad": 0.02,
            "surprise": 0.02,
            "neutral": 0.03,
        }

    def detect_emotions(self, frame, face_rectangles=None):
        self.calls.append(list(face_rectangles or []))
        return [{"box": face_rectangles[0], "emotions": dict(self.emotions)}]


class _SpySmoother(emotion_detection.EmotionSmoother):
    def __init__(self):
        self.reset_calls = 0
        super().__init__()

    def reset(self):
        prev_calls = self.reset_calls + 1
        super().reset()
        self.reset_calls = prev_calls


def _sample_tracked_face(frame: np.ndarray):
    box = (180, 90, 220, 220)
    aligned_box = (180, 90, 220, 220)
    quality = 0.86
    quality_metrics = {"size": 0.9, "sharpness": 0.85, "brightness": 0.88, "pose": 0.92}
    extras = {
        "landmarks": [(290, 200)],
        "blendshapes": {
            "mouthSmileLeft": 0.75,
            "mouthSmileRight": 0.77,
            "jawOpen": 0.10,
        },
        "face_count": 1,
        "target_index": 0,
        "vision_epoch": "epoch-test-123",
        "identity_status": "ok",
        "face_ids": ["face-1"],
    }
    return box, frame.copy(), aligned_box, quality, quality_metrics, extras


def test_idle_gate_skips_mediapipe_and_cnn_and_throttles_mqtt():
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    empty_meta = {"npu_active": True, "post_process_results": []}

    gating = IMX500GatingController(
        frame_size=(640, 480),
        min_confidence=0.55,
        min_box_ratio=0.06,
        min_dwell_seconds=0.5,
        hold_seconds=1.2,
        npu_active=True,
    )
    tracker = _FakeTracker(tracked_result=lambda f, _ts: _sample_tracked_face(f))
    fer_detector = _FakeFER()
    smoother = _SpySmoother()
    gaze_processor = GazeSignalProcessor()
    gesture_detector = GestureDetector()
    state = emotion_detection.VisionRuntimeState()

    # 10 empty frames across ~1.5s: 0.00, 0.16, 0.32, 0.48, 0.64, 0.80, 0.96, 1.12, 1.28, 1.44
    timestamps = [round(i * 0.16, 2) for i in range(10)]
    steps = [
        emotion_detection.process_vision_step(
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
        for t in timestamps
    ]

    assert len(tracker.track_calls) == 0
    assert len(fer_detector.calls) == 0
    assert state.npu_frame_count == 10
    assert state.frame_count == 0
    assert state.cnn_count == 0

    emitted_indices = [idx for idx, s in enumerate(steps) if s["should_publish_detection"]]
    assert emitted_indices == [0, 7]  # t=0.00 and t=1.12 (>= 1.0s)

    for idx, step in enumerate(steps):
        assert step["gated_idle"] is True
        assert step["person_box_payload"] is None
        assert step["decision"].reason == "no_target"
        if idx in emitted_indices:
            payload = step["payload"]
            assert payload is not None
            assert payload["face_detected"] is False
            assert payload["vision_epoch"] == "epoch-test-123"
            assert payload["identity_status"] == "ok"
            assert payload["face_ids"] == []
            assert "gaze_updated" in payload
        else:
            assert step["payload"] is None


def test_engaged_gate_wakes_mediapipe_and_resets_cleanly_on_exit():
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    person_meta = {
        "npu_active": True,
        "post_process_results": [
            {"category": "person", "confidence": 0.88, "box": [120, 40, 240, 360]}
        ],
    }
    empty_meta = {"npu_active": True, "post_process_results": []}

    gating = IMX500GatingController(
        frame_size=(640, 480),
        min_confidence=0.55,
        min_box_ratio=0.06,
        min_dwell_seconds=0.5,
        hold_seconds=1.2,
        npu_active=True,
    )
    tracker = _FakeTracker(tracked_result=lambda f, _ts: _sample_tracked_face(f))
    fer_detector = _FakeFER()
    smoother = _SpySmoother()
    gaze_processor = GazeSignalProcessor()
    gesture_detector = GestureDetector(smile_min_frames=1)
    state = emotion_detection.VisionRuntimeState()

    # Use a long idle_mqtt_interval (10.0s) to prove exit-from-engaged emits IMMEDIATELY
    # due to state transition rather than periodic idle timer expiration.
    # 1) t=0.0: person appears, still in dwell window -> gated_idle=True
    s0 = emotion_detection.process_vision_step(
        frame, person_meta, 0.0, gating, tracker, fer_detector, None,
        smoother, gaze_processor, gesture_detector, state, idle_mqtt_interval=10.0,
    )
    assert s0["gated_idle"] is True
    assert s0["decision"].reason == "waiting_dwell_time"
    assert len(tracker.track_calls) == 0
    assert s0["person_box_payload"] is not None
    assert s0["person_box_payload"]["target_box"] == [120, 40, 240, 360]
    assert s0["person_box_payload"]["is_active"] is False

    # 2) t=0.6 (>= 0.5s dwell): gate engages -> MediaPipe & FER wake up!
    s1 = emotion_detection.process_vision_step(
        frame, person_meta, 0.6, gating, tracker, fer_detector, None,
        smoother, gaze_processor, gesture_detector, state, idle_mqtt_interval=10.0,
    )
    assert s1["gated_idle"] is False
    assert s1["decision"].reason == "target_engaged"
    assert len(tracker.track_calls) == 1
    assert len(fer_detector.calls) == 1
    assert s1["should_publish_detection"] is True
    assert s1["payload"] is not None
    assert s1["payload"]["face_detected"] is True
    assert s1["payload"]["emotion"] == "happy"
    assert s1["payload"]["gesture"] == "smile"
    assert gesture_detector.last_seq == 1
    assert state.last_face_seen is True

    # 3) t=1.0: person leaves NPU metadata, still within hold_seconds (1.0 - 0.6 = 0.4 <= 1.2)
    s2 = emotion_detection.process_vision_step(
        frame, empty_meta, 1.0, gating, tracker, fer_detector, None,
        smoother, gaze_processor, gesture_detector, state, idle_mqtt_interval=10.0,
    )
    assert s2["gated_idle"] is False
    assert s2["decision"].reason == "holding_target"
    assert len(tracker.track_calls) == 2

    # 4) t=1.9: hold_seconds expired (1.9 - 0.6 = 1.3 > 1.2) -> IMMEDIATELY emits face_detected=False
    # and resets smoother, target_selector, and gesture_detector!
    s3 = emotion_detection.process_vision_step(
        frame, empty_meta, 1.9, gating, tracker, fer_detector, None,
        smoother, gaze_processor, gesture_detector, state, idle_mqtt_interval=10.0,
    )
    assert s3["gated_idle"] is True
    assert s3["decision"].reason == "no_target"
    assert len(tracker.track_calls) == 2  # MediaPipe NOT called on gated exit
    assert smoother.reset_calls == 1
    assert tracker.target_selector.reset_calls == 1
    assert gesture_detector._smile_gate._state is False
    assert gesture_detector.last_seq == 1  # monotonic seq preserved for same session_id
    assert state.last_face_seen is False
    assert s3["should_publish_detection"] is True
    assert s3["payload"] is not None
    assert s3["payload"]["face_detected"] is False

    # 5) t=2.1: back in deep idle sleep -> throttled (no MQTT spam)
    s4 = emotion_detection.process_vision_step(
        frame, empty_meta, 2.1, gating, tracker, fer_detector, None,
        smoother, gaze_processor, gesture_detector, state, idle_mqtt_interval=10.0,
    )
    assert s4["gated_idle"] is True
    assert s4["should_publish_detection"] is False
    assert s4["payload"] is None
    assert len(tracker.track_calls) == 2


def test_robot_moving_emits_person_box_without_running_mediapipe():
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    person_meta = {
        "npu_active": True,
        "post_process_results": [
            {"category": "person", "confidence": 0.91, "box": [100, 50, 200, 300]}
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
    gating.set_robot_moving(True)

    tracker = _FakeTracker(tracked_result=lambda f, _ts: _sample_tracked_face(f))
    fer_detector = _FakeFER()
    smoother = _SpySmoother()
    gaze_processor = GazeSignalProcessor()
    gesture_detector = GestureDetector()
    state = emotion_detection.VisionRuntimeState()

    # Frame at t=0.0 -> emits person_box_payload
    step0 = emotion_detection.process_vision_step(
        frame, person_meta, 0.0, gating, tracker, fer_detector, None,
        smoother, gaze_processor, gesture_detector, state, person_box_max_hz=10.0,
    )
    assert step0["gated_idle"] is True
    assert len(tracker.track_calls) == 0
    assert len(fer_detector.calls) == 0
    assert step0["person_box_payload"] is not None
    assert step0["person_box_payload"]["target_box"] == [100, 50, 200, 300]
    assert step0["person_box_payload"]["reason"] == "suppressed_by_robot_movement"
    assert step0["person_box_payload"]["is_active"] is False
    assert step0["person_box_payload"]["confidence"] == pytest.approx(0.91, abs=1e-4)
    assert step0["person_box_payload"]["box_ratio"] == pytest.approx(
        round((200 * 300) / (640 * 480), 4)
    )
    assert isinstance(step0["person_box_payload"]["captured_at_ms"], int)

    # Frame at t=0.04 (< 0.1s for 10 Hz cap) -> person_box_payload throttled to None
    step1 = emotion_detection.process_vision_step(
        frame, person_meta, 0.04, gating, tracker, fer_detector, None,
        smoother, gaze_processor, gesture_detector, state, person_box_max_hz=10.0,
    )
    assert step1["gated_idle"] is True
    assert step1["person_box_payload"] is None
    assert len(tracker.track_calls) == 0

    # Frame at t=0.11 (>= 0.1s) -> person_box_payload emitted again
    step2 = emotion_detection.process_vision_step(
        frame, person_meta, 0.11, gating, tracker, fer_detector, None,
        smoother, gaze_processor, gesture_detector, state, person_box_max_hz=10.0,
    )
    assert step2["gated_idle"] is True
    assert step2["person_box_payload"] is not None
    assert step2["person_box_payload"]["target_box"] == [100, 50, 200, 300]
    assert step2["person_box_payload"]["reason"] == "suppressed_by_robot_movement"


def test_build_mqtt_client_registers_navigation_moving_callbacks_safely(monkeypatch):
    created_clients = []

    class _DummyMQTTClient:
        def __init__(self, api_version):
            self.api_version = api_version
            self.on_connect = None
            self.on_message = None
            self.subscribed = []
            self.connected = False
            self.loop_started = False
            created_clients.append(self)

        def connect(self, host, port, keepalive):
            self.connected = True

        def loop_start(self):
            self.loop_started = True

        def subscribe(self, topic):
            self.subscribed.append(topic)

    monkeypatch.setattr(emotion_detection.mqtt, "Client", _DummyMQTTClient)

    # 1) Backward compatibility: no arguments
    client_plain, ok_plain = emotion_detection.build_mqtt_client()
    assert ok_plain is True
    assert client_plain.on_connect is None
    assert client_plain.on_message is None

    # 2) With on_nav_moving callback
    observed_states: list[bool] = []

    def _callback(moving: bool):
        if len(observed_states) == 2:
            raise RuntimeError("simulated downstream callback failure")
        observed_states.append(moving)

    client_nav, ok_nav = emotion_detection.build_mqtt_client(on_nav_moving=_callback)
    assert ok_nav is True
    assert callable(client_nav.on_connect)
    assert callable(client_nav.on_message)

    client_nav.on_connect(client_nav, None, None, 0, None)
    assert client_nav.subscribed == [emotion_detection.VISION_NAV_MOVING_TOPIC]

    # Valid JSON moving=True
    msg_true = types.SimpleNamespace(
        topic=emotion_detection.VISION_NAV_MOVING_TOPIC,
        payload=b'{"moving": true}',
    )
    client_nav.on_message(client_nav, None, msg_true)
    assert observed_states == [True]

    # Unparsed / invalid payload ignored without calling callback
    msg_bad = types.SimpleNamespace(
        topic=emotion_detection.VISION_NAV_MOVING_TOPIC,
        payload=b"\xff\xfe",
    )
    client_nav.on_message(client_nav, None, msg_bad)
    assert observed_states == [True]

    # Valid velocity stopped=False
    msg_false = types.SimpleNamespace(
        topic=emotion_detection.VISION_NAV_MOVING_TOPIC,
        payload=b'{"linear_velocity": 0.0}',
    )
    client_nav.on_message(client_nav, None, msg_false)
    assert observed_states == [True, False]

    # Exception inside callback is caught safely (never crashes MQTT loop)
    client_nav.on_message(client_nav, None, msg_true)
    assert observed_states == [True, False]


def test_run_loop_wires_gating_mqtt_perf_log_and_headless_idle_sleep(monkeypatch, capsys):
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    person_far_meta = {
        "npu_active": True,
        "post_process_results": [
            {"category": "person", "confidence": 0.80, "box": [10, 10, 40, 40]}
        ],
    }

    class _FakeCamera:
        def __init__(self):
            self.npu_active = True
            self.reads = 0
            self.released = False

        def read_with_metadata(self):
            self.reads += 1
            if self.reads == 1:
                return True, frame.copy(), person_far_meta
            return False, None, {"npu_active": True, "post_process_results": []}

        def release(self):
            self.released = True

    published: list[tuple[str, dict]] = []
    captured_nav_cb = {}

    class _FakeBrokerClient:
        def publish(self, topic: str, payload_str: str):
            published.append((topic, json.loads(payload_str)))

        def loop_stop(self):
            pass

        def disconnect(self):
            pass

    fake_cam = _FakeCamera()
    fake_tracker = _FakeTracker()
    fake_client = _FakeBrokerClient()
    slept: list[float] = []

    # Monotonic clock: stats_started=100.0, loop iteration now=105.5 (>=5.0s -> triggers PERF log)
    monotonic_values = iter([100.0, 105.5])

    monkeypatch.setattr(emotion_detection, "FER", lambda **_kw: _FakeFER())
    monkeypatch.setattr(emotion_detection, "ENABLE_PERSONAL_FUSION", False)
    monkeypatch.setattr(emotion_detection, "MediaPipeFaceTracker", lambda *_a, **_kw: fake_tracker)
    monkeypatch.setattr(emotion_detection, "PiCameraStream", lambda: fake_cam)
    monkeypatch.setattr(
        emotion_detection,
        "build_mqtt_client",
        lambda on_nav_moving=None: (captured_nav_cb.setdefault("cb", on_nav_moving) and (fake_client, True)),
    )
    monkeypatch.setattr(emotion_detection, "SHOW_WINDOW", False)
    monkeypatch.setattr(emotion_detection, "VISION_IDLE_SLEEP_SECONDS", 0.03)
    monkeypatch.setattr(emotion_detection.time, "monotonic", lambda: next(monotonic_values))
    monkeypatch.setattr(emotion_detection.time, "sleep", lambda s: slept.append(s))

    emotion_detection.run()

    assert callable(captured_nav_cb.get("cb"))
    assert len(fake_tracker.track_calls) == 0
    assert fake_cam.released is True
    assert fake_tracker.closed is True
    assert slept == [0.03]

    topics = [t for t, _ in published]
    assert emotion_detection.MQTT_TOPIC in topics
    assert emotion_detection.VISION_PERSON_BOX_TOPIC in topics

    out = capsys.readouterr().out
    assert "[Vision PERF] npu=" in out
    assert "tracking=0.0 FPS" in out
    assert "gate=target_too_far" in out


def test_active_gate_preserves_tta_fusion_and_resets_gesture_when_face_lost_in_hold():
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    person_meta = {
        "npu_active": True,
        "post_process_results": [
            {"category": "person", "confidence": 0.92, "box": [120, 40, 240, 360]}
        ],
    }
    empty_meta = {"npu_active": True, "post_process_results": []}

    gating = IMX500GatingController(
        frame_size=(640, 480),
        min_confidence=0.55,
        min_box_ratio=0.06,
        min_dwell_seconds=0.0,
        hold_seconds=1.2,
        npu_active=True,
    )

    face_visible = {"value": True}
    tracker = _FakeTracker(
        tracked_result=lambda f, _ts: _sample_tracked_face(f) if face_visible["value"] else None
    )
    # Ambiguous top-2 margin (0.42 - 0.36 = 0.06 < TTA_MARGIN_THRESHOLD=0.12) triggers TTA
    ambiguous_fer = _FakeFER(
        emotions={
            "angry": 0.02,
            "disgust": 0.02,
            "fear": 0.03,
            "happy": 0.42,
            "sad": 0.05,
            "surprise": 0.10,
            "neutral": 0.36,
        }
    )

    class _FakeFusion:
        def __init__(self):
            self.calls = 0

        def apply(self, cnn_probs, blendshapes, pose_score=1.0, face_quality=1.0):
            self.calls += 1
            blend_probs = {
                label: (0.85 if label == "happy" else 0.025)
                for label in emotion_detection.EMOTION_LABELS
            }
            fused = {
                label: 0.7 * cnn_probs[label] + 0.3 * blend_probs[label]
                for label in emotion_detection.EMOTION_LABELS
            }
            return fused, blend_probs, True

    fusion = _FakeFusion()
    smoother = _SpySmoother()
    gaze_processor = GazeSignalProcessor()
    gesture_detector = GestureDetector(smile_min_frames=1)
    state = emotion_detection.VisionRuntimeState()

    # Frame 1 (t=0.5): active gate -> runs MediaPipe + TTA (2 FER calls) + 70/30 Fusion + Smile gesture
    step_active = emotion_detection.process_vision_step(
        frame, person_meta, 0.5, gating, tracker, ambiguous_fer, fusion,
        smoother, gaze_processor, gesture_detector, state,
    )
    assert step_active["gated_idle"] is False
    assert len(ambiguous_fer.calls) == 2  # initial + horizontal flip TTA
    assert fusion.calls == 1
    assert state.cnn_count == 1
    assert state.tta_count == 1
    assert step_active["payload"]["tta_used"] is True
    assert step_active["payload"]["fusion_used"] is True
    assert step_active["payload"]["fusion_agreement"] is True
    assert step_active["payload"]["gesture"] == "smile"
    assert gesture_detector.last_seq == 1

    # Frame 2 (t=0.8): person walks out during hold_seconds -> gate still active ("holding_target"),
    # MediaPipe returns None -> smoother, target_selector, AND gesture_detector all reset!
    face_visible["value"] = False
    step_hold_missing = emotion_detection.process_vision_step(
        frame, empty_meta, 0.8, gating, tracker, ambiguous_fer, fusion,
        smoother, gaze_processor, gesture_detector, state,
    )
    assert step_hold_missing["gated_idle"] is False
    assert step_hold_missing["decision"].reason == "holding_target"
    assert step_hold_missing["payload"]["face_detected"] is False
    assert smoother.reset_calls == 1
    assert tracker.target_selector.reset_calls == 1
    assert gesture_detector._smile_gate._state is False
    assert gesture_detector.last_seq == 1  # monotonic seq preserved for same session_id


def test_process_vision_step_records_microsecond_telemetry():
    from vision_telemetry import VisionTelemetryRecorder

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    gating = IMX500GatingController(frame_size=(640, 480), npu_active=False)
    tracker = _FakeTracker(tracked_result=None)
    fer = _FakeFER()
    smoother = emotion_detection.EmotionSmoother()
    gaze_processor = GazeSignalProcessor()
    gesture_detector = GestureDetector()
    state = emotion_detection.VisionRuntimeState()
    recorder = VisionTelemetryRecorder()

    step = emotion_detection.process_vision_step(
        frame=frame,
        metadata={"npu_active": False, "post_process_results": []},
        now=1.0,
        gating=gating,
        tracker=tracker,
        fer_detector=fer,
        fusion=None,
        smoother=smoother,
        gaze_processor=gaze_processor,
        gesture_detector=gesture_detector,
        state=state,
        telemetry_recorder=recorder,
        frame_index=42,
    )

    assert "telemetry" in step
    telemetry = step["telemetry"]
    assert telemetry.frame_index == 42
    assert telemetry.t_total_us > 0.0
    assert telemetry.t_gating_us >= 0.0
    assert telemetry.is_active is True
    assert telemetry.face_detected is False
    assert telemetry.t_identity_us is None  # Active frame with no face must NOT record 0.0 us
    assert telemetry.t_fer_us is None
    assert len(recorder.records) == 1
    assert recorder.records[0] == telemetry

