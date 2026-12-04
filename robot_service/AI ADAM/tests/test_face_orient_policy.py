"""Unit & wiring tests for FaceOrientPolicy, GazeBridge center-hold, VAD MQTT wiring, and motor_busy guard."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.gaze_bridge import GazeBridge
from src.navigation.face_orient_policy import FaceOrientPolicy, face_x_to_delta_yaw_rad
from src.navigation.mqtt_nav_client import MqttNavClient
from src import camera_server


def _mk_policy(**kw) -> FaceOrientPolicy:
    defaults = dict(
        enabled=True,
        hfov_deg=66.0,
        sign=-1.0,
        deadzone_deg=15.0,
        hold_s=1.2,
        cooldown_s=5.5,
        vad_quiet_s=0.8,
        vad_interrupt_confirm_s=0.40,
        max_frame_age_s=0.30,
        max_step_deg=45.0,
        max_turns_per_min=3,
        allow_during_tts=False,
        return_home_enabled=True,
        return_home_delay_s=1.5,
    )
    defaults.update(kw)
    return FaceOrientPolicy(**defaults)


def test_default_feature_flag_is_off(monkeypatch):
    monkeypatch.delenv("ADAM_FACE_ORIENT_ENABLED", raising=False)
    p = FaceOrientPolicy.from_env()
    assert p.enabled is False
    act = p.step_vision(
        now_mono=10.0,
        now_ms=10_000,
        frame_rx_mono=9.95,
        face_detected=True,
        face_x=0.8,
        session_active=True,
        session_id="s1",
        owner_present=True,
        nav_busy=False,
        tts_speaking=False,
        vad_active=False,
        last_vad_mono=0.0,
    )
    assert act is None


def test_idle_never_rotates_and_deadzone_holds():
    p = _mk_policy()
    assert (
        p.step_vision(
            now_mono=10.0,
            now_ms=10_000,
            frame_rx_mono=9.95,
            face_detected=True,
            face_x=0.8,
            session_active=False,
            session_id=None,
            owner_present=False,
            nav_busy=False,
            tts_speaking=False,
            vad_active=False,
            last_vad_mono=0.0,
        )
        is None
    )
    assert p.last_reject_reason == "idle"

    assert (
        p.step_vision(
            now_mono=12.0,
            now_ms=12_000,
            frame_rx_mono=11.95,
            face_detected=True,
            face_x=0.2,
            session_active=True,
            session_id="s1",
            owner_present=True,
            nav_busy=False,
            tts_speaking=False,
            vad_active=False,
            last_vad_mono=0.0,
        )
        is None
    )
    assert p.last_reject_reason == "within_deadzone"


def test_each_reject_gate_individually_and_laptop_frame_rx_staleness():
    p = _mk_policy()
    p.on_session_start("s1")

    # 1) nav_busy
    assert p.step_vision(
        now_mono=10.0, now_ms=10_000, frame_rx_mono=9.98, face_detected=True, face_x=0.8,
        session_active=True, session_id="s1", owner_present=True, nav_busy=True,
        tts_speaking=False, vad_active=False, last_vad_mono=0.0,
    ) is None
    assert p.last_reject_reason == "nav_busy"

    # 2) tts_speaking
    assert p.step_vision(
        now_mono=10.5, now_ms=10_500, frame_rx_mono=10.48, face_detected=True, face_x=0.8,
        session_active=True, session_id="s1", owner_present=True, nav_busy=False,
        tts_speaking=True, vad_active=False, last_vad_mono=0.0,
    ) is None
    assert p.last_reject_reason == "tts_speaking"

    # 3) vad_recent (< 0.8s)
    assert p.step_vision(
        now_mono=11.0, now_ms=11_000, frame_rx_mono=10.98, face_detected=True, face_x=0.8,
        session_active=True, session_id="s1", owner_present=True, nav_busy=False,
        tts_speaking=False, vad_active=False, last_vad_mono=10.5,
    ) is None
    assert p.last_reject_reason == "vad_recent"

    # 4) owner_absent
    assert p.step_vision(
        now_mono=12.0, now_ms=12_000, frame_rx_mono=11.98, face_detected=True, face_x=0.8,
        session_active=True, session_id="s1", owner_present=False, nav_busy=False,
        tts_speaking=False, vad_active=False, last_vad_mono=0.0,
    ) is None
    assert p.last_reject_reason == "owner_absent"

    # 5) frame_stale (missing frame_rx_mono OR > 0.30s old on laptop clock)
    assert p.step_vision(
        now_mono=13.0, now_ms=13_000, frame_rx_mono=None, face_detected=True, face_x=0.8,
        session_active=True, session_id="s1", owner_present=True, nav_busy=False,
        tts_speaking=False, vad_active=False, last_vad_mono=0.0,
    ) is None
    assert p.last_reject_reason == "frame_stale"

    assert p.step_vision(
        now_mono=13.5, now_ms=13_500, frame_rx_mono=13.0, face_detected=True, face_x=0.8,
        session_active=True, session_id="s1", owner_present=True, nav_busy=False,
        tts_speaking=False, vad_active=False, last_vad_mono=0.0,
    ) is None
    assert p.last_reject_reason == "frame_stale"


def test_p1_2_canceled_turn_preserves_actual_delta_and_400ms_vad_confirm(tmp_path):
    log_file = tmp_path / "face_orient.jsonl"
    p = _mk_policy(log_path=str(log_file))
    p.on_session_start("s1")

    # Hold >= 1.2s -> TURN; motor_busy engages IMMEDIATELY on TURN dispatch (P2 #4)
    p.step_vision(
        now_mono=10.0, now_ms=10_000, frame_rx_mono=9.98, face_detected=True, face_x=0.80,
        session_active=True, session_id="s1", owner_present=True, nav_busy=False,
        tts_speaking=False, vad_active=False, last_vad_mono=0.0,
    )
    act = p.step_vision(
        now_mono=11.3, now_ms=11_300, frame_rx_mono=11.28, face_detected=True, face_x=0.80,
        session_active=True, session_id="s1", owner_present=True, nav_busy=False,
        tts_speaking=False, vad_active=False, last_vad_mono=0.0,
    )
    assert act is not None and act.kind == "TURN"
    assert act.ts_ms == 11_300  # laptop wall clock
    assert p.motor_busy is True and p.gaze_center_hold is True

    # Brief 150ms VAD spike (motor noise) MUST NOT self-cancel rotation (P1-1)
    assert p.step_vision(
        now_mono=11.50, now_ms=11_500, frame_rx_mono=11.48, face_detected=True, face_x=0.60,
        session_active=True, session_id="s1", owner_present=True, nav_busy=False,
        tts_speaking=False, vad_active=True, last_vad_mono=11.50,
    ) is None
    assert p.step_vision(
        now_mono=11.65, now_ms=11_650, frame_rx_mono=11.63, face_detected=True, face_x=0.60,
        session_active=True, session_id="s1", owner_present=True, nav_busy=False,
        tts_speaking=False, vad_active=True, last_vad_mono=11.65,
    ) is None
    assert p.state == "ROTATING"

    # Sustained >= 400ms VAD DOES cancel rotation and keeps motor_busy until terminal status (P1-2)
    cancel_act = p.step_vision(
        now_mono=11.95, now_ms=11_950, frame_rx_mono=11.93, face_detected=True, face_x=0.50,
        session_active=True, session_id="s1", owner_present=True, nav_busy=False,
        tts_speaking=False, vad_active=True, last_vad_mono=11.95,
    )
    assert cancel_act is not None and cancel_act.kind == "CANCEL"
    assert cancel_act.reason == "vad_interrupt"
    assert p.motor_busy is True  # held until terminal status arrives (max 1s)

    # Late FACE_FAIL,canceled with partial actual_delta=-0.22 MUST accumulate into accumulated_yaw_rad
    p.on_turn_status(
        {"status": "FAIL", "req_id": act.req_id, "reason": "canceled", "actual_delta_rad": -0.22},
        now_mono=12.10,
    )
    assert abs(p.accumulated_yaw_rad - (-0.22)) < 1e-6
    assert p.motor_busy is False and p.gaze_center_hold is False
    lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["reason"] == "canceled"


def test_p1_3_nav_busy_mid_session_wipes_accumulated_yaw_and_prevents_arrival_rotation():
    p = _mk_policy(return_home_delay_s=1.5)
    p.on_session_start("s1")

    # Robot turns -0.45 rad during conversation
    p.step_vision(
        now_mono=10.0, now_ms=10_000, frame_rx_mono=9.98, face_detected=True, face_x=0.8,
        session_active=True, session_id="s1", owner_present=True, nav_busy=False,
        tts_speaking=False, vad_active=False, last_vad_mono=0.0,
    )
    act = p.step_vision(
        now_mono=11.3, now_ms=11_300, frame_rx_mono=11.28, face_detected=True, face_x=0.8,
        session_active=True, session_id="s1", owner_present=True, nav_busy=False,
        tts_speaking=False, vad_active=False, last_vad_mono=0.0,
    )
    assert act is not None
    p.on_turn_status({"status": "DONE", "req_id": act.req_id, "actual_delta_rad": -0.45}, now_mono=12.5)
    assert abs(p.accumulated_yaw_rad - (-0.45)) < 1e-6

    # User asks "dẫn tôi tới phòng X" -> Nav2 runs while session is still active!
    p.step_vision(
        now_mono=15.0, now_ms=15_000, frame_rx_mono=14.98, face_detected=True, face_x=0.0,
        session_active=True, session_id="s1", owner_present=True, nav_busy=True,
        tts_speaking=False, vad_active=False, last_vad_mono=0.0,
    )
    assert p.accumulated_yaw_rad == 0.0  # P1-3: wiped immediately when Nav2 takes over!

    # Robot arrives at room X (nav_busy=False), then session ends normally -> MUST NOT rotate old -0.45 rad!
    p.step_vision(
        now_mono=30.0, now_ms=30_000, frame_rx_mono=29.98, face_detected=False, face_x=0.0,
        session_active=False, session_id=None, owner_present=False, nav_busy=False,
        tts_speaking=False, vad_active=False, last_vad_mono=0.0,
    )
    assert p.state == "IDLE"
    assert p.step_vision(
        now_mono=32.0, now_ms=32_000, frame_rx_mono=31.98, face_detected=False, face_x=0.0,
        session_active=False, session_id=None, owner_present=False, nav_busy=False,
        tts_speaking=False, vad_active=False, last_vad_mono=0.0,
    ) is None


def test_return_home_yaw_and_p2_3_preserve_across_back_to_back_sessions():
    p = _mk_policy(return_home_delay_s=1.5)
    p.on_session_start("s1")
    p.accumulated_yaw_rad = -0.35

    # Session 1 ends -> PENDING_RETURN
    p.on_session_end(ended_by_nav=False, now_mono=20.0, now_ms=20_000)
    assert p.state == "PENDING_RETURN"

    # Session 2 starts BEFORE return completes -> MUST preserve accumulated_yaw_rad (P2 #3)
    p.on_session_start("s2")
    assert p.state == "SESSION_ACTIVE"
    assert abs(p.accumulated_yaw_rad - (-0.35)) < 1e-6

    # Session 2 ends -> after 1.5s returns +0.35 rad back to original home heading
    p.on_session_end(ended_by_nav=False, now_mono=25.0, now_ms=25_000)
    assert p.state == "PENDING_RETURN"
    ret = p.step_vision(
        now_mono=26.6, now_ms=26_600, frame_rx_mono=None, face_detected=False, face_x=0.0,
        session_active=False, session_id=None, owner_present=False, nav_busy=False,
        tts_speaking=False, vad_active=False, last_vad_mono=0.0,
    )
    assert ret is not None and ret.kind == "TURN" and ret.reason == "return_home_yaw"
    assert abs(ret.delta_yaw_rad - 0.35) < 1e-6
    p.on_turn_status({"status": "DONE", "req_id": ret.req_id, "actual_delta_rad": 0.35}, now_mono=28.0)
    assert p.state == "IDLE" and abs(p.accumulated_yaw_rad) < 1e-6


def test_real_wiring_vad_mqtt_to_state_to_policy_and_motor_busy_mqtt():
    # 1) Real MQTT VAD payload -> camera_server.STATE -> FaceOrientPolicy blocks on vad_recent
    assert camera_server.handle_vad_mqtt_payload(b'{"active":true,"ts_ms":10000}', now_mono=50.0) is True
    assert camera_server.STATE["vad_active"] is True
    assert camera_server.STATE["last_vad_mono"] == 50.0

    p = _mk_policy()
    p.on_session_start("s1")
    assert p.step_vision(
        now_mono=50.3, now_ms=50_300, frame_rx_mono=50.28, face_detected=True, face_x=0.8,
        session_active=True, session_id="s1", owner_present=True, nav_busy=False,
        tts_speaking=False,
        vad_active=bool(camera_server.STATE["vad_active"]),
        last_vad_mono=float(camera_server.STATE["last_vad_mono"]),
    ) is None
    assert p.last_reject_reason == "vad_recent"

    assert camera_server.handle_vad_mqtt_payload(b'{"active":false,"ts_ms":10400}', now_mono=50.4) is True
    assert camera_server.STATE["vad_active"] is False

    # 1b) Stuck vad_active=True (dropped QoS0 end packet) auto-expires after 8s
    camera_server.handle_vad_mqtt_payload(b'{"active":true,"ts_ms":60000}', now_mono=60.0)
    assert camera_server.get_vad_state(now_mono=65.0)[0] is True
    assert camera_server.get_vad_state(now_mono=68.5)[0] is False

    # 2) GazeBridge center-hold
    sent = []

    class DummyWS:
        def send_gaze(self, x, y, detected, **kw):
            sent.append((x, y, detected))

    gb = GazeBridge(DummyWS(), send_hz=15.0, clock=lambda: 100.0)
    gb.set_center_hold(True)
    gb.handle({"face_detected": True, "face_x": 0.75, "face_y": 0.1})
    assert sent[-1][0] == 0.0

    # 3) MqttNavClient publishes both robot/navigation/face_turn and robot/audio/motor_busy
    published = []
    cli = MqttNavClient(publish_override=lambda topic, payload: published.append((topic, payload)) or True)
    assert cli.publish_motor_busy(busy=True, tail_s=0.30, ts_ms=123456) is True
    assert published[-1][0] == "robot/audio/motor_busy"
    assert published[-1][1]["busy"] is True
    assert cli.publish_face_turn(req_id="ft-9", delta_yaw_rad=0.3, ts_ms=123456) is True
    assert published[-1][0] == "robot/navigation/face_turn"
