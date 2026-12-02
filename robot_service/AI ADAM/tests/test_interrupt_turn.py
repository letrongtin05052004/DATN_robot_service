"""Unit tests for turn-scoped barge-in interrupt, generation gating, and stop_speaking regression."""

import os
import sys
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import robot_backend
from src import camera_server


def _make_minimal_backend() -> robot_backend.RobotBackendService:
    """Create a bare RobotBackendService instance without starting hardware/LLM/MQTT threads."""
    backend = object.__new__(robot_backend.RobotBackendService)
    backend.camera_server = camera_server
    backend.ws_server = MagicMock()
    backend.emotion_policy = SimpleNamespace(
        controller=SimpleNamespace(_current_turn_id="turn_cur", _current_generation=3)
    )
    backend.nav_coordinator = None
    backend._interrupt_lock = threading.Lock()
    backend._active_turn_id = ""
    backend._active_turn_gen = 0
    backend._interrupted_turn_id = ""
    backend._cancel_pending_followup = MagicMock()
    backend._force_close_mouth = MagicMock()
    backend._dispatch_runtime_emotion = MagicMock()
    return backend


@pytest.fixture(autouse=True)
def _reset_camera_server_state():
    old_client = camera_server._MQTT_CLIENT
    old_cb = camera_server._BARGE_IN_CALLBACK
    robot_backend._CURRENT_INTERRUPT.clear()
    camera_server.set_barge_in_callback(None)
    camera_server.set_echo_recovery_callback(None)
    camera_server.begin_turn("")
    with camera_server.STATE_LOCK:
        camera_server.STATE["speaking"] = False
        camera_server.STATE["thinking"] = False
        camera_server.STATE["voice_query"] = ""
    yield
    camera_server._MQTT_CLIENT = old_client
    camera_server.set_barge_in_callback(old_cb)
    robot_backend._CURRENT_INTERRUPT.clear()


def test_stale_barge_in_with_old_turn_id_does_not_interrupt_new_turn():
    backend = _make_minimal_backend()
    fake_mqtt = MagicMock()
    camera_server._MQTT_CLIENT = fake_mqtt

    gen_new = camera_server.begin_turn("turn_new")
    backend._active_turn_id = "turn_new"
    backend._active_turn_gen = gen_new

    # Stale barge_in for turn_old -> MUST be ignored
    triggered = backend.interrupt_current_turn(source="voice_barge_in", turn_id="turn_old")
    assert triggered is False
    assert robot_backend._CURRENT_INTERRUPT.is_set() is False
    assert camera_server.is_turn_generation_current(gen_new) is True
    backend.ws_server.send_speaking.assert_not_called()


def test_envelope_before_barge_in_topic_executes_interrupt_strictly_once_and_blocks_old_turn():
    backend = _make_minimal_backend()
    fake_mqtt = MagicMock()
    camera_server._MQTT_CLIENT = fake_mqtt
    camera_server.set_barge_in_callback(backend.interrupt_current_turn)

    gen1 = camera_server.begin_turn("turn_100")
    backend._active_turn_id = "turn_100"
    backend._active_turn_gen = gen1
    camera_server.track_turn_segment("seg_100_0", b"ID3dummy", initial_status="playing")

    # 1. Envelope arrives BEFORE barge_in topic -> interrupts ONCE
    first = camera_server.handle_barge_in_signal("voice_barge_in_envelope", turn_id="turn_100")
    assert first is True
    assert robot_backend._CURRENT_INTERRUPT.is_set() is True
    assert camera_server.is_turn_generation_current(gen1) is False

    # 2. Duplicate barge_in topic arrives right after -> idempotent no-op
    second = camera_server.handle_barge_in_signal("voice_barge_in", turn_id="turn_100")
    assert second is False
    assert backend.ws_server.send_speaking.call_count == 1

    # 3. Old turn CANNOT publish audio/output or re-lock set_speaking(True)
    fake_mqtt.publish.reset_mock()
    pub_res = camera_server.publish_audio_to_pi(
        b"ID3late", message_id="seg_100_1", turn_id="turn_100", turn_gen=gen1
    )
    assert pub_res is False
    fake_mqtt.publish.assert_not_called()

    camera_server.set_speaking(True, turn_gen=gen1)
    with camera_server.STATE_LOCK:
        assert camera_server.STATE["speaking"] is False


def test_tablet_stop_speaking_regression_uses_unified_interrupt_path():
    backend = _make_minimal_backend()
    fake_mqtt = MagicMock()
    camera_server._MQTT_CLIENT = fake_mqtt

    gen2 = camera_server.begin_turn("turn_200")
    backend._active_turn_id = "turn_200"
    backend._active_turn_gen = gen2
    camera_server.track_turn_segment("seg_200_0", b"ID3dummy", initial_status="playing")

    backend.handle_tablet_action("stop_speaking", {})
    assert robot_backend._CURRENT_INTERRUPT.is_set() is True
    backend.ws_server.send_subtitle.assert_called_with("", message_id="seg_200_0")
    backend._cancel_pending_followup.assert_called_once()
    backend._force_close_mouth.assert_called_once()
    backend.ws_server.send_speaking.assert_called_with(False)
    backend.ws_server.send_cancel_choreography.assert_called_once()
    assert camera_server.is_turn_generation_current(gen2) is False


def test_speak_text_without_explicit_turn_id_does_not_inherit_cancelled_turn_id():
    """P1-a: publish_audio_to_pi without explicit turn_id must NOT attach stale cancelled turn_id."""
    import json

    fake_mqtt = MagicMock()
    pub_info = MagicMock()
    pub_info.is_published.return_value = True
    fake_mqtt.publish.return_value = pub_info
    camera_server._MQTT_CLIENT = fake_mqtt

    camera_server.begin_turn("turn_cancelled_99")
    # Pre-seed queued ACK so publish_audio_to_pi returns immediately without waiting
    with camera_server._ACK_LOCK:
        camera_server._ACK_RESULTS["greeting_1"] = {"status": "queued"}
    # Call without turn_id (like speak_text / nav announcement) -> packet must NOT have turn_id
    camera_server.publish_audio_to_pi(b"ID3hello", message_id="greeting_1")
    # Verify payload builder when actually publishing a new message_id
    with camera_server._ACK_LOCK:
        camera_server._ACK_RESULTS.pop("greeting_2", None)
    # Trigger immediate queued ACK on publish
    def _fake_pub(topic, payload, qos=1):
        if topic == camera_server.config.MQTT_AUDIO_OUTPUT_TOPIC:
            pkt = json.loads(payload.decode("utf-8"))
            assert "turn_id" not in pkt, f"Unexpected stale turn_id attached: {pkt}"
            with camera_server._ACK_LOCK:
                camera_server._ACK_RESULTS["greeting_2"] = {"status": "queued"}
                ev = camera_server._ACK_WAITERS.get("greeting_2")
                if ev is not None:
                    ev.set()
        return pub_info

    fake_mqtt.publish.side_effect = _fake_pub
    ok = camera_server.publish_audio_to_pi(b"ID3hello", message_id="greeting_2")
    assert ok is True


def test_late_playing_ack_after_interrupt_does_not_relock_speaking():
    """P1-5 + P2: late 'playing' ACK from cancelled turn blocked, while new speak_text still works."""
    backend = _make_minimal_backend()
    backend._mouth_lock = threading.Lock()
    backend._playing_segments = set()
    backend._is_current_turn_message = lambda mid: True
    backend._is_terminal_segment = lambda mid: False
    backend._send_mouth_active_with_duration = MagicMock()
    fake_mqtt = MagicMock()
    camera_server._MQTT_CLIENT = fake_mqtt

    gen = camera_server.begin_turn("turn_late_ack")
    backend._active_turn_id = "turn_late_ack"
    backend._active_turn_gen = gen
    camera_server.record_segment_text("seg_late_0", "Câu trả lời cũ", turn_id="turn_late_ack")
    camera_server.track_turn_segment("seg_late_0", b"ID3old", initial_status="queued")

    backend.interrupt_current_turn(source="voice_barge_in", turn_id="turn_late_ack")
    backend.ws_server.send_speaking.reset_mock()

    # 1. Late playing ACK from cancelled turn -> blocked!
    backend._on_audio_ack("seg_late_0", "playing", duration_ms=1500)
    backend.ws_server.send_speaking.assert_not_called()
    with camera_server.STATE_LOCK:
        assert camera_server.STATE["speaking"] is False

    # 2. P1-5: New speak_text greeting (NOT belonging to cancelled turn) -> MUST open mouth & set speaking=True!
    backend._on_audio_ack("greeting_after_barge_in", "playing", duration_ms=900)
    backend.ws_server.send_speaking.assert_called_once_with(True)
    with camera_server.STATE_LOCK:
        assert camera_server.STATE["speaking"] is True


def test_end_to_end_echo_guard_wired_through_playing_ack_and_voice_listener():
    """P0-2 + P1-6 + P1-7: echo guard runs ONLY for barge-in envelopes and invokes recovery on echo."""
    from src.barge_in_guard import POST_ECHO_RECOVERY_PROMPT, SelfEchoGuard
    from src.voice_listener import WakeWordListener

    guard = SelfEchoGuard(ttl_s=10.0)
    recovery_calls: list[str] = []
    camera_server.set_echo_guard(guard)
    camera_server.set_echo_recovery_callback(recovery_calls.append)
    camera_server.record_segment_text(
        "seg_echo_1",
        "Phòng Trưởng Khoa Công nghệ Cơ khí nằm ở tầng ba tòa nhà X.",
        turn_id="turn_echo",
    )
    # Before playing ACK -> not recorded yet
    assert camera_server.check_self_echo("phong truong khoa cong nghe co khi")["action"] == "accept"

    # Pi 5 sends playing ACK -> recorded into SelfEchoGuard
    camera_server.on_segment_playing_ack("seg_echo_1")

    vl = object.__new__(WakeWordListener)
    vl._session_packet_current = lambda: True

    # P1-6: In BARGE_IN_MODE=off (non-barge-in audio), echo guard MUST NOT reject
    with camera_server.STATE_LOCK:
        camera_server.STATE["voice_query"] = ""
    camera_server.mark_audio_input_barge_in(False)
    assert vl._publish_voice_query(camera_server, "phòng trưởng khoa công nghệ cơ khí", is_wake=False) is True
    assert recovery_calls == []

    # P0-2 + P1-7: From barge-in envelope -> verbatim echo rejected AND triggers recovery_prompt!
    with camera_server.STATE_LOCK:
        camera_server.STATE["voice_query"] = ""
    camera_server.mark_audio_input_barge_in(True)
    accepted_echo = vl._publish_voice_query(camera_server, "phòng trưởng khoa công nghệ cơ khí", is_wake=False)
    assert accepted_echo is False
    assert recovery_calls == [POST_ECHO_RECOVERY_PROMPT]

    # Real user barge-in question with new intent accepted
    with camera_server.STATE_LOCK:
        camera_server.STATE["voice_query"] = ""
    camera_server.mark_audio_input_barge_in(True)
    accepted_real = vl._publish_voice_query(camera_server, "phòng trưởng khoa dẫn mình qua đó đi", is_wake=False)
    assert accepted_real is True
