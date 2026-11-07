from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import emotion_detection
from face_identity import FaceIdentity
from imx500_gating import IMX500GatingController, parse_navigation_moving_event


def _make_mock_identity(epoch: str = "epoch-pin-001") -> FaceIdentity:
    identity = FaceIdentity.__new__(FaceIdentity)
    identity.epoch = epoch
    identity.recognizer = object()
    identity.templates = {}
    return identity


def test_pinned_owner_survives_beyond_60s_and_protects_against_16_template_crowd():
    identity = _make_mock_identity()
    basis = np.eye(128)
    owner_vec = basis[0]
    stranger_vec = basis[1]

    status, ids = identity.identify([owner_vec], 0.0)
    assert status == "ok"
    owner_id = ids[0]

    _, stranger_ids = identity.identify([stranger_vec], 1.0)
    stranger_id = stranger_ids[0]

    pin_resp = identity.handle_pin_command(
        {
            "request_id": "req-1",
            "action": "pin",
            "face_id": owner_id,
            "vision_epoch": identity.epoch,
            "session_id": "sess-1",
            "lease_s": 180.0,
        },
        now=2.0,
    )
    assert pin_resp["state"] == "PINNED"
    assert identity.get_pinned_face_id(now=120.0) == owner_id

    # After 120s (> 60s TTL), unpinned stranger is evicted while pinned owner keeps exact face_id.
    status_re, ids_re = identity.identify([owner_vec], 120.0)
    assert status_re == "ok"
    assert ids_re == [owner_id]
    assert stranger_id not in identity.templates

    # Crowd of 16 additional strangers cannot evict pinned owner or block admission.
    for i in range(2, 18):
        st, new_ids = identity.identify([basis[i]], 121.0 + i * 0.1)
        assert st == "ok"
        assert len(new_ids) == 1
    assert owner_id in identity.templates
    assert identity.identify([owner_vec], 125.0) == ("ok", [owner_id])


def test_pin_epoch_mismatch_renew_unpin_and_lease_expiration():
    identity = _make_mock_identity("epoch-good")
    owner_vec = np.eye(128)[0]
    owner_id = identity.identify([owner_vec], 10.0)[1][0]

    bad_epoch = identity.handle_pin_command(
        {
            "request_id": "req-bad",
            "action": "pin",
            "face_id": owner_id,
            "vision_epoch": "epoch-stale",
            "session_id": "s1",
        },
        now=11.0,
    )
    assert bad_epoch["state"] == "REJECTED"
    assert bad_epoch["reason"] == "epoch_mismatch"

    ok_pin = identity.handle_pin_command(
        json.dumps(
            {
                "request_id": "req-ok",
                "action": "pin",
                "face_id": owner_id,
                "vision_epoch": "epoch-good",
                "session_id": "s1",
                "lease_s": 30.0,
            }
        ).encode("utf-8"),
        now=12.0,
    )
    assert ok_pin["state"] == "PINNED"

    renewed = identity.handle_pin_command(
        {
            "request_id": "req-renew",
            "action": "renew",
            "face_id": owner_id,
            "vision_epoch": "epoch-good",
            "session_id": "s1",
            "lease_s": 50.0,
        },
        now=35.0,
    )
    assert renewed["state"] == "RENEWED"
    assert identity.get_pinned_face_id(now=80.0) == owner_id

    # Lease expires at 35 + 50 = 85.0; after 85.0 + >60s unseen, template evicts normally.
    assert identity.get_pinned_face_id(now=86.0) is None
    new_id = identity.identify([owner_vec], 100.0)[1][0]
    assert new_id != owner_id

    # Explicit unpin with purge=True deletes template immediately.
    identity.handle_pin_command(
        {
            "request_id": "req-pin2",
            "action": "pin",
            "face_id": new_id,
            "vision_epoch": "epoch-good",
            "session_id": "s2",
        },
        now=101.0,
    )
    unpin_resp = identity.handle_pin_command(
        {
            "request_id": "req-unpin2",
            "action": "unpin",
            "face_id": new_id,
            "vision_epoch": "epoch-good",
            "purge": True,
        },
        now=102.0,
    )
    assert unpin_resp["state"] == "UNPINNED"
    assert new_id not in identity.templates


def test_imx500_moving_lease_auto_expires_and_ignores_retained_mqtt(monkeypatch):
    assert parse_navigation_moving_event('{"moving": true, "lease_s": 3.5}') == (True, 3.5)
    assert parse_navigation_moving_event('{"moving": false}') == (False, None)

    controller = IMX500GatingController(
        frame_size=(640, 480),
        min_box_ratio=0.05,
        min_dwell_seconds=0.0,
        npu_active=True,
    )
    person_meta = {
        "npu_active": True,
        "post_process_results": [
            {"category": "person", "confidence": 0.9, "box": [100, 80, 200, 240]}
        ],
    }

    controller.set_robot_moving(True, now=10.0, lease_seconds=3.5)
    suppressed = controller.evaluate(person_meta, now=12.0)
    assert suppressed.is_active is False
    assert suppressed.reason == "suppressed_by_robot_movement"

    recovered = controller.evaluate(person_meta, now=13.6)
    assert recovered.is_active is True
    assert recovered.reason == "target_engaged"

    published: list[tuple[str, dict, int, bool]] = []

    class _DummyMQTT:
        def __init__(self, api_version):
            self.on_connect = None
            self.on_message = None
            self.subscribed = []

        def connect(self, host, port, keepalive):
            pass

        def loop_start(self):
            pass

        def subscribe(self, topic, qos=0):
            self.subscribed.append((topic, qos))

        def publish(self, topic, payload, qos=0, retain=False):
            published.append((topic, json.loads(payload), qos, retain))

    monkeypatch.setattr(emotion_detection.mqtt, "Client", _DummyMQTT)
    monkeypatch.setattr(emotion_detection.time, "monotonic", lambda: 50.0)

    identity = _make_mock_identity("epoch-mqtt")
    owner_id = identity.identify([np.eye(128)[0]], 49.0)[1][0]

    client, ok = emotion_detection.build_mqtt_client(
        on_nav_moving=controller.set_robot_moving,
        on_identity_pin=identity.handle_pin_command,
    )
    assert ok is True
    client.on_connect(client, None, None, 0, None)

    # Retained moving=True packet must be ignored!
    retained_msg = types.SimpleNamespace(
        topic=emotion_detection.VISION_NAV_MOVING_TOPIC,
        payload=b'{"moving": true, "lease_s": 3.5}',
        retain=True,
    )
    client.on_message(client, None, retained_msg)
    assert controller.evaluate(person_meta, now=50.5).is_active is True

    # Live pin command publishes PINNED status on pin_status topic with retain=False
    pin_msg = types.SimpleNamespace(
        topic=emotion_detection.VISION_IDENTITY_PIN_TOPIC,
        payload=json.dumps(
            {
                "request_id": "pin-live-1",
                "action": "pin",
                "face_id": owner_id,
                "vision_epoch": "epoch-mqtt",
                "session_id": "sess-live",
            }
        ).encode("utf-8"),
        retain=False,
    )
    client.on_message(client, None, pin_msg)
    assert len(published) == 1
    topic, data, qos, retain = published[0]
    assert topic == emotion_detection.VISION_IDENTITY_PIN_STATUS_TOPIC
    assert data["state"] == "PINNED"
    assert data["face_id"] == owner_id
    assert qos == 1
    assert retain is False
