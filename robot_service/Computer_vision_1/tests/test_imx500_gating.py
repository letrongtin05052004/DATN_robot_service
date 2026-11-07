from __future__ import annotations

import threading
import pytest

from imx500_gating import (
    GatingDecision,
    IMX500GatingController,
    parse_navigation_moving_payload,
)


def _person_meta(box: list[float], confidence: float = 0.85, **extra) -> dict:
    payload = {
        "post_process_results": [
            {"category": "person", "confidence": confidence, "box": box}
        ]
    }
    payload.update(extra)
    return payload


def test_no_detection_returns_idle():
    controller = IMX500GatingController()

    decision_empty = controller.evaluate({}, now=1.0)
    assert decision_empty == GatingDecision(
        is_active=False,
        target_box=None,
        reason="no_target",
        box_ratio=0.0,
        confidence=0.0,
    )

    decision_none = controller.evaluate(None, now=1.1)
    assert not decision_none.is_active
    assert decision_none.target_box is None
    assert decision_none.reason == "no_target"


def test_non_person_or_low_confidence_ignored():
    controller = IMX500GatingController(min_confidence=0.55)
    metadata = {
        "post_process_results": [
            {"category": "chair", "confidence": 0.95, "box": [50, 50, 300, 300]},
            {"category": "person", "confidence": 0.40, "box": [60, 60, 250, 250]},
            {"category": "person", "confidence": 0.90, "box": [10, 10, -20, 50]},
            {"category": "person", "confidence": 0.90, "box": [10, 10]},
            "malformed_entry",
        ]
    }

    decision = controller.evaluate(metadata, now=2.0)
    assert not decision.is_active
    assert decision.target_box is None
    assert decision.reason == "no_target"
    assert decision.box_ratio == 0.0
    assert decision.confidence == 0.0


def test_small_box_filtered_out():
    controller = IMX500GatingController(
        frame_size=(640, 480),
        min_confidence=0.55,
        min_box_ratio=0.10,
    )
    metadata = _person_meta([100, 100, 30, 30], confidence=0.80)

    decision = controller.evaluate(metadata, now=1.0)
    assert not decision.is_active
    assert decision.reason == "target_too_far"
    assert decision.target_box == (100, 100, 30, 30)
    assert decision.box_ratio == pytest.approx((30 * 30) / (640 * 480))
    assert decision.confidence == pytest.approx(0.80)


def test_valid_box_requires_dwell_time_and_picks_largest_person():
    controller = IMX500GatingController(
        frame_size=(640, 480),
        min_confidence=0.55,
        min_box_ratio=0.05,
        min_dwell_seconds=0.5,
    )
    # First person has larger unclipped area (300x300=90000) but mostly outside frame
    # -> clipped to [0, 0, 100, 100] = 10000.
    # Second person is fully inside frame: 200x150 = 30000 (> 5% of 307200 = 15360).
    metadata = {
        "post_process_results": [
            {"category": "person", "confidence": 0.92, "box": [-200, -200, 300, 300]},
            {"category": "person", "confidence": 0.78, "box": [120, 80, 200, 150]},
        ]
    }

    first = controller.evaluate(metadata, now=1.0)
    assert not first.is_active
    assert first.reason == "waiting_dwell_time"
    assert first.target_box == (120, 80, 200, 150)
    assert first.box_ratio == pytest.approx((200 * 150) / (640 * 480))
    assert first.confidence == pytest.approx(0.78)

    engaged = controller.evaluate(metadata, now=1.6)
    assert engaged.is_active
    assert engaged.reason == "target_engaged"
    assert engaged.target_box == (120, 80, 200, 150)


def test_hysteresis_hold_prevents_flicker_then_expires():
    controller = IMX500GatingController(
        frame_size=(640, 480),
        min_box_ratio=0.05,
        min_dwell_seconds=0.5,
        hold_seconds=1.2,
    )
    valid_meta = _person_meta([100, 100, 200, 200], confidence=0.88)

    assert controller.evaluate(valid_meta, now=1.4).reason == "waiting_dwell_time"
    engaged = controller.evaluate(valid_meta, now=2.0)
    assert engaged.is_active
    assert engaged.reason == "target_engaged"

    held = controller.evaluate({}, now=2.5)
    assert held.is_active
    assert held.reason == "holding_target"
    assert held.target_box == (100, 100, 200, 200)

    expired = controller.evaluate({}, now=3.3)
    assert not expired.is_active
    assert expired.reason == "no_target"
    assert expired.target_box is None

    reacquire = controller.evaluate(valid_meta, now=3.5)
    assert not reacquire.is_active
    assert reacquire.reason == "waiting_dwell_time"


def test_robot_moving_suppresses_engagement_and_clears_hold():
    controller = IMX500GatingController(
        frame_size=(640, 480),
        min_box_ratio=0.05,
        min_dwell_seconds=0.5,
        hold_seconds=1.2,
    )
    valid_meta = _person_meta([100, 100, 200, 200], confidence=0.90)

    controller.evaluate(valid_meta, now=1.0)
    engaged = controller.evaluate(valid_meta, now=1.6)
    assert engaged.is_active
    assert engaged.reason == "target_engaged"

    controller.set_robot_moving(True)
    suppressed = controller.evaluate(valid_meta, now=1.8)
    assert not suppressed.is_active
    assert suppressed.reason == "suppressed_by_robot_movement"
    assert suppressed.target_box == (100, 100, 200, 200)

    controller.set_robot_moving(False)
    after_stop = controller.evaluate({}, now=1.9)
    assert not after_stop.is_active
    assert after_stop.reason == "no_target"
    assert after_stop.target_box is None


def test_npu_bypass_and_navigation_payload_parser():
    bypass_init = IMX500GatingController(npu_active=False)
    dec1 = bypass_init.evaluate({}, now=1.0)
    assert dec1.is_active
    assert dec1.target_box is None
    assert dec1.reason == "npu_bypass"

    controller = IMX500GatingController(npu_active=True)
    dec2 = controller.evaluate({"npu_active": False}, now=1.0)
    assert dec2.is_active
    assert dec2.target_box is None
    assert dec2.reason == "npu_bypass"

    controller.set_npu_active(False)
    dec3 = controller.evaluate(_person_meta([100, 100, 200, 200]), now=1.2)
    assert dec3.is_active
    assert dec3.reason == "npu_bypass"

    assert parse_navigation_moving_payload("true") is True
    assert parse_navigation_moving_payload("1") is True
    assert parse_navigation_moving_payload("YES") is True
    assert parse_navigation_moving_payload(b"moving\n") is True
    assert parse_navigation_moving_payload("0") is False
    assert parse_navigation_moving_payload("false") is False
    assert parse_navigation_moving_payload("idle") is False
    assert parse_navigation_moving_payload("stopped") is False
    assert parse_navigation_moving_payload('{"moving": true}') is True
    assert parse_navigation_moving_payload('{"moving": false}') is False
    assert parse_navigation_moving_payload('{"linear_velocity": 0.08}') is True
    assert parse_navigation_moving_payload('{"linear_velocity": -0.08}') is True
    assert parse_navigation_moving_payload('{"linear_velocity": 0.01}') is False
    assert parse_navigation_moving_payload('{"linear_velocity": true}') is None
    assert parse_navigation_moving_payload("invalid-json") is None
    assert parse_navigation_moving_payload(b"\xff\xfe") is None


def test_dwell_gap_and_reset_and_thread_safety():
    controller = IMX500GatingController(
        frame_size=(640, 480),
        min_box_ratio=0.05,
        min_dwell_seconds=0.5,
        hold_seconds=1.2,
    )
    valid_meta = _person_meta([100, 100, 200, 200], confidence=0.85)

    # Start dwell at t=1.0, then stall longer than hold_seconds until t=3.0:
    # dwell timer must reset instead of engaging from stale sighting.
    assert controller.evaluate(valid_meta, now=1.0).reason == "waiting_dwell_time"
    after_stall = controller.evaluate(valid_meta, now=3.0)
    assert not after_stall.is_active
    assert after_stall.reason == "waiting_dwell_time"

    assert controller.evaluate(valid_meta, now=3.6).reason == "target_engaged"
    controller.reset()
    after_reset = controller.evaluate({}, now=3.7)
    assert not after_reset.is_active
    assert after_reset.reason == "no_target"

    errors: list[Exception] = []

    def toggle_motion() -> None:
        try:
            for i in range(100):
                controller.set_robot_moving(i % 2 == 0)
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    def run_evaluations() -> None:
        try:
            for i in range(100):
                controller.evaluate(valid_meta, now=10.0 + i * 0.05)
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    t1 = threading.Thread(target=toggle_motion)
    t2 = threading.Thread(target=run_evaluations)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    assert errors == []


def test_offscreen_boxes_ignored_and_partial_box_clamped_to_frame():
    controller = IMX500GatingController(
        frame_size=(640, 480),
        min_confidence=0.55,
        min_box_ratio=0.0,
        min_dwell_seconds=0.0,
    )
    offscreen_meta = {
        "post_process_results": [
            {"category": "person", "confidence": 0.95, "box": [-100, -100, 50, 50]},
            {"category": "person", "confidence": 0.90, "box": [700, 100, 50, 50]},
            {"category": "person", "confidence": 0.88, "box": [639.9, 100, 50, 50]},
        ]
    }

    offscreen_dec = controller.evaluate(offscreen_meta, now=1.0)
    assert not offscreen_dec.is_active
    assert offscreen_dec.reason == "no_target"
    assert offscreen_dec.target_box is None
    assert offscreen_dec.box_ratio == 0.0
    assert offscreen_dec.confidence == 0.0

    bounded_controller = IMX500GatingController(
        frame_size=(640, 480),
        min_confidence=0.55,
        min_box_ratio=0.05,
        min_dwell_seconds=0.5,
    )
    partial_left_meta = _person_meta([-25, 10, 300, 350], confidence=0.86)
    waiting = bounded_controller.evaluate(partial_left_meta, now=2.0)
    assert not waiting.is_active
    assert waiting.reason == "waiting_dwell_time"
    assert waiting.target_box == (0, 10, 275, 350)
    assert waiting.box_ratio == pytest.approx((275 * 350) / (640 * 480))

    partial_right_bottom_meta = _person_meta([450, 300, 250, 250], confidence=0.91)
    engaged = bounded_controller.evaluate(partial_right_bottom_meta, now=2.6)
    assert engaged.is_active
    assert engaged.reason == "target_engaged"
    assert engaged.target_box == (450, 300, 190, 180)
    assert engaged.box_ratio == pytest.approx((190 * 180) / (640 * 480))


def test_alternating_isp_frames_without_tensor_preserve_dwell_until_real_tensor():
    controller = IMX500GatingController(
        frame_size=(640, 480),
        min_confidence=0.55,
        min_box_ratio=0.06,
        min_dwell_seconds=0.50,
        hold_seconds=1.20,
        npu_active=True,
    )
    tensor_person_meta = _person_meta(
        [100, 100, 200, 200], confidence=0.82, npu_active=True, raw_has_tensor=True
    )
    isp_no_tensor_meta = {
        "npu_active": True,
        "post_process_results": [],
        "raw_has_tensor": False,
    }
    tensor_empty_meta = {
        "npu_active": True,
        "post_process_results": [],
        "raw_has_tensor": True,
    }

    # (a) 1:2 ISP-to-NPU cadence every 0.04s:
    # Even indices (0.00, 0.08, ..., 0.48) have raw_has_tensor=True + person;
    # Odd indices (0.04, 0.12, ..., 0.52) have raw_has_tensor=False + empty results.
    for i in range(14):  # t = 0.00 .. 0.52
        t = round(i * 0.04, 2)
        meta = tensor_person_meta if (i % 2 == 0) else isp_no_tensor_meta
        dec = controller.evaluate(meta, now=t)
        assert not dec.is_active, f"Expected inactive during dwell at t={t}"
        assert dec.reason == "waiting_dwell_time", f"Unexpected reason {dec.reason} at t={t}"
        assert dec.target_box == (100, 100, 200, 200)
        assert dec.confidence == pytest.approx(0.82)

    # First real tensor frame at t=0.56 (>= 0.50s dwell) promotes to target_engaged
    dec_engaged = controller.evaluate(tensor_person_meta, now=0.56)
    assert dec_engaged.is_active is True
    assert dec_engaged.reason == "target_engaged"
    assert dec_engaged.target_box == (100, 100, 200, 200)

    # Subsequent interleaved raw_has_tensor=False ISP frame stays active via holding_target
    dec_hold = controller.evaluate(isp_no_tensor_meta, now=0.60)
    assert dec_hold.is_active is True
    assert dec_hold.reason == "holding_target"
    assert dec_hold.target_box == (100, 100, 200, 200)

    # (b) Single tensor blip followed by empty real tensor frame immediately clears dwell
    controller2 = IMX500GatingController(
        frame_size=(640, 480),
        min_confidence=0.55,
        min_box_ratio=0.06,
        min_dwell_seconds=0.50,
        hold_seconds=1.20,
        npu_active=True,
    )
    assert controller2.evaluate(tensor_person_meta, now=0.00).reason == "waiting_dwell_time"
    assert controller2.evaluate(isp_no_tensor_meta, now=0.04).reason == "waiting_dwell_time"

    dec_cleared = controller2.evaluate(tensor_empty_meta, now=0.08)
    assert dec_cleared.is_active is False
    assert dec_cleared.reason == "no_target"
    assert dec_cleared.target_box is None

    # Ensure dwell was genuinely cleared (reappearing at t=0.55 starts dwell fresh)
    dec_fresh = controller2.evaluate(tensor_person_meta, now=0.55)
    assert dec_fresh.is_active is False
    assert dec_fresh.reason == "waiting_dwell_time"

    # If only raw_has_tensor=False frames arrive beyond hold_seconds, dwell also expires
    dec_expired = controller2.evaluate(isp_no_tensor_meta, now=1.85)
    assert dec_expired.is_active is False
    assert dec_expired.reason == "no_target"
    assert dec_expired.target_box is None


