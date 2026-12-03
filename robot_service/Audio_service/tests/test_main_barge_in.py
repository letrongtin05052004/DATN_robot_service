"""Unit tests for Audio_service/main.py barge-in MQTT integration (fake MQTT client)."""

import base64
import json
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import config
import main as audio_main
from barge_in import build_wav_from_pcm


class FakeMqttClient:
    def __init__(self) -> None:
        self.published: list[tuple[str, object, int, bool]] = []

    def publish(self, topic, payload, qos=0, retain=False):
        self.published.append((topic, payload, qos, retain))
        return SimpleNamespace(wait_for_publish=lambda timeout=None: None)


@pytest.fixture(autouse=True)
def _clean_audio_main_state():
    old_override = audio_main._barge_in_mode_override
    with audio_main.dedupe_lock:
        audio_main.dedupe_cache.clear()
        audio_main.cancelled_turns.clear()
        audio_main._active_playback = (None, None)
        audio_main._active_turn_id = ""
    while not audio_main.playback_queue.empty():
        try:
            audio_main.playback_queue.get_nowait()
            audio_main.playback_queue.task_done()
        except Exception:
            break
    audio_main.microphone_enabled.set()
    audio_main._barge_in_mode_override = None
    audio_main.init_barge_in_runtime(sm=None, player=None)
    yield
    audio_main._barge_in_mode_override = old_override
    audio_main.init_barge_in_runtime(sm=None, player=None)


def _make_output_msg(message_id: str, turn_id: str) -> SimpleNamespace:
    wav = build_wav_from_pcm(b"\x01\x02" * 512)
    payload = json.dumps({
        "message_id": message_id,
        "turn_id": turn_id,
        "format": "wav",
        "audio_b64": base64.b64encode(wav).decode("ascii"),
    }).encode("utf-8")
    return SimpleNamespace(topic=config.MQTT_AUDIO_OUTPUT_TOPIC, payload=payload, retain=False)


def test_late_packet_for_cancelled_turn_is_dropped_and_acked_cancelled_while_new_turn_plays():
    client = FakeMqttClient()
    audio_main.mark_turn_cancelled("turn_old")

    # Late segment for cancelled turn -> ACK cancelled, NOT enqueued
    audio_main.on_message(client, None, _make_output_msg("seg_old_2", "turn_old"))
    assert audio_main.playback_queue.empty()
    ack_payloads = [json.loads(p) for t, p, _q, _r in client.published if t == config.MQTT_AUDIO_ACK_TOPIC]
    assert len(ack_payloads) == 1
    assert ack_payloads[0]["message_id"] == "seg_old_2"
    assert ack_payloads[0]["status"] == "cancelled"

    # Segment for NEW turn -> queued normally and ACK queued
    audio_main.on_message(client, None, _make_output_msg("seg_new_0", "turn_new"))
    assert audio_main.playback_queue.qsize() == 1
    ack_payloads = [json.loads(p) for t, p, _q, _r in client.published if t == config.MQTT_AUDIO_ACK_TOPIC]
    assert ack_payloads[-1]["message_id"] == "seg_new_0"
    assert ack_payloads[-1]["status"] == "queued"


def test_status_cancel_with_turn_id_marks_turn_cancelled():
    client = FakeMqttClient()
    cancel_msg = SimpleNamespace(
        topic=config.MQTT_AUDIO_STATUS_TOPIC,
        payload=json.dumps({
            "status": "cancel",
            "turn_id": "turn_77",
            "message_ids": ["seg_77_0"],
        }).encode("utf-8"),
        retain=False,
    )
    audio_main.on_message(client, None, cancel_msg)
    assert audio_main.is_turn_cancelled("turn_77") is True


def test_free_vad_mode_bypasses_half_duplex_microphone_mute():
    from barge_in import BargeInConfig, BargeInStateMachine
    from pcm_playback import PausablePlayback

    class _DummySink:
        def write(self, b): pass
        def abort(self): pass
        def close(self): pass

    # Without SM/player wired -> hard fallback to half-duplex (safety invariant)
    audio_main._barge_in_mode_override = "free_vad"
    audio_main.init_barge_in_runtime(sm=None, player=None)
    assert audio_main.is_barge_in_full_duplex() is False
    audio_main.microphone_enabled.set()
    audio_main.pause_microphone("speaker playback seq=0")
    assert audio_main.microphone_enabled.is_set() is False

    # With BOTH SM + pausable player wired -> full-duplex active, mic stays open
    sm = BargeInStateMachine(BargeInConfig(mode="free_vad"))
    player = PausablePlayback(lambda: _DummySink(), sample_rate=16000, channels=1, chunk_frames=512)
    audio_main.init_barge_in_runtime(sm=sm, player=player)
    assert audio_main.is_barge_in_full_duplex() is True
    audio_main.microphone_enabled.set()
    audio_main.pause_microphone("speaker playback seq=1")
    assert audio_main.microphone_enabled.is_set() is True

    audio_main.schedule_microphone_resume()
    assert audio_main.microphone_enabled.is_set() is True


def test_end_to_end_synthetic_chunks_pause_confirm_publish_once_and_600ms_envelope():
    import io
    import wave
    from barge_in import BargeInConfig, BargeInStateMachine
    from pcm_playback import PausablePlayback

    class _FakeClock:
        def __init__(self):
            self.t = 10.0
        def __call__(self):
            return self.t
        def advance(self, dt):
            self.t += dt

    class _DummySink:
        def __init__(self):
            self.aborted = False
        def write(self, b): pass
        def abort(self): self.aborted = True
        def close(self): pass

    clk = _FakeClock()
    cfg = BargeInConfig(
        mode="free_vad",
        pre_roll_ms=640,
        trigger_chunks=3,
        blanking_s=0.150,
        confirm_speech_chunks=3,
    )
    sm = BargeInStateMachine(cfg, clock=clk)
    player = PausablePlayback(lambda: _DummySink(), sample_rate=16000, channels=1, chunk_frames=512)
    client = FakeMqttClient()

    audio_main._barge_in_mode_override = "free_vad"
    audio_main.init_barge_in_runtime(sm=sm, player=player)
    sm.on_playback_start(turn_id="turn_e2e", message_id="seg_e2e_0")

    chunk_bytes = b"\x01\x02" * 512  # 32 ms @ 16 kHz mono S16_LE
    # 1. Pre-fill 22 chunks (> 640 ms) of ambient post-AEC audio
    for _ in range(22):
        clk.advance(0.032)
        acts = sm.feed(chunk_bytes, is_speech=False, ref_active=True)
        assert acts == []

    # 2. User speaks -> Stage 1 PAUSE
    paused = False
    for _ in range(4):
        clk.advance(0.032)
        acts = sm.feed(chunk_bytes, is_speech=True, ref_active=True)
        if acts:
            done = audio_main.execute_barge_in_actions(acts, client=client)
            assert done == ["PAUSE_PLAYBACK"]
            assert player.is_paused is True
            assert not audio_main._barge_in_pause_gate.is_set()
            paused = True
            break
    assert paused is True

    # 3. Past 150 ms blanking -> user continues speaking -> Stage 2 CONFIRM
    clk.advance(0.160)
    confirmed = False
    for _ in range(4):
        clk.advance(0.032)
        acts = sm.feed(chunk_bytes, is_speech=True, ref_active=False)
        if acts:
            done = audio_main.execute_barge_in_actions(
                acts,
                client=client,
                capture_tail_fn=lambda: b"\x03\x04" * 512,
            )
            assert done == ["STOP_AND_CANCEL_TURN", "PUBLISH_BARGE_IN", "START_CAPTURE"]
            confirmed = True
            break
    assert confirmed is True

    # Verify barge_in published STRICTLY ONCE, turn_e2e is cancelled, and WAV envelope has >= 600 ms pre-roll
    barge_pubs = [p for t, p, q, r in client.published if t == config.MQTT_AUDIO_BARGE_IN_TOPIC]
    assert len(barge_pubs) == 1
    assert json.loads(barge_pubs[0])["turn_id"] == "turn_e2e"
    assert audio_main.is_turn_cancelled("turn_e2e") is True

    in_pubs = [p for t, p, q, _r in client.published if t == config.MQTT_AUDIO_INPUT_TOPIC and q == 1]
    assert len(in_pubs) == 1
    env = json.loads(in_pubs[0].decode("utf-8"))
    assert env["turn_id"] == "turn_e2e"
    assert env["barge_in"]["turn_id"] == "turn_e2e"
    wav_raw = base64.b64decode(env["wav_b64"])
    with wave.open(io.BytesIO(wav_raw), "rb") as wf:
        dur_ms = (wf.getnframes() / float(wf.getframerate())) * 1000.0
        assert dur_ms >= 600.0


def test_setup_barge_in_from_config_wires_real_sm_and_pausable_player():
    """P0-1: startup helper called by main() initializes real SM + PausablePlayback in free_vad mode."""
    class _DummySink:
        def write(self, b): pass
        def abort(self): pass
        def close(self): pass

    audio_main._barge_in_mode_override = "off"
    assert audio_main.setup_barge_in_from_config(sink_factory=lambda: _DummySink()) is False
    assert audio_main.is_barge_in_full_duplex() is False

    audio_main._barge_in_mode_override = "free_vad"
    assert audio_main.setup_barge_in_from_config(sink_factory=lambda: _DummySink()) is True
    assert audio_main._barge_in_sm is not None
    assert audio_main.pausable_player is not None
    assert audio_main.is_barge_in_full_duplex() is True


def test_autospec_real_recorder_and_player_methods_and_capture_tail():
    """P0-2 + P0-4: verify real I2SMicrophoneRecorder & PausablePlayback expose all wired methods."""
    import struct
    from unittest.mock import create_autospec
    from audio_hardware import I2SMicrophoneRecorder
    from pcm_playback import PausablePlayback

    rec_spec = create_autospec(I2SMicrophoneRecorder, instance=True)
    play_spec = create_autospec(PausablePlayback, instance=True)
    assert callable(rec_spec.read_chunk)
    assert callable(rec_spec.compute_rms)
    assert callable(rec_spec.capture_utterance_tail)
    assert callable(play_spec.pause)
    assert callable(play_spec.resume)
    assert callable(play_spec.stop)
    assert callable(play_spec.play_pcm)

    # Exercise real compute_rms + capture_utterance_tail on a bare I2SMicrophoneRecorder instance
    rec = object.__new__(I2SMicrophoneRecorder)
    rec.chunk_size = 512
    rec.target_sample_rate = 16000
    rec.silence_threshold = 500.0
    rec.silence_duration = 0.064  # 2 silent chunks stop tail capture

    loud = struct.pack("<512h", *([2000] * 512))
    quiet = struct.pack("<512h", *([10] * 512))
    assert rec.compute_rms(loud) == pytest.approx(2000.0, rel=1e-2)
    assert rec.compute_rms(quiet) == pytest.approx(10.0, rel=1e-2)

    stream_chunks = iter([loud, loud, quiet, quiet, loud])
    rec.stream = SimpleNamespace(read=lambda n, exception_on_overflow=False: next(stream_chunks, b""))
    tail = rec.capture_utterance_tail()
    # Must capture 2 loud + 2 quiet chunks and stop right on silence threshold (4 * 1024 bytes)
    assert len(tail) == 4 * len(loud)


def test_record_phrase_aborts_on_playback_active_discards_raw_wav_and_routes_to_sm():
    """R3 P0: when playback_active fires mid-record_phrase in full-duplex, abort & discard raw WAV,
    then hand subsequent chunks to _barge_in_sm.feed (no raw WAV published to robot/audio/input)."""
    from unittest.mock import create_autospec, patch
    from audio_hardware import I2SMicrophoneRecorder
    from barge_in import BargeInConfig, BargeInStateMachine
    from pcm_playback import PausablePlayback

    class _DummySink:
        def write(self, b): pass
        def abort(self): pass
        def close(self): pass

    clk_t = [10.0]
    cfg = BargeInConfig(mode="free_vad", trigger_chunks=2, blanking_s=0.150, confirm_speech_chunks=2)
    sm = BargeInStateMachine(cfg, clock=lambda: clk_t[0])
    player = PausablePlayback(lambda: _DummySink(), sample_rate=16000, channels=1, chunk_frames=512)
    client = FakeMqttClient()

    audio_main._barge_in_mode_override = "free_vad"
    audio_main.init_barge_in_runtime(sm=sm, player=player)
    audio_main.playback_active.clear()
    audio_main.running = True
    audio_main.microphone_enabled.set()

    rec = create_autospec(I2SMicrophoneRecorder, instance=True)
    rec.open_stream.return_value = True
    rec.silence_threshold = 200.0
    rec.noise_floor = 100.0
    rec.vad_tracker = None
    rec.loopback_test = False

    fed_chunks: list[bytes] = []
    orig_feed = sm.feed

    def _spy_feed(chunk, is_speech, **kw):
        fed_chunks.append(chunk)
        clk_t[0] += 0.032
        acts = orig_feed(chunk, is_speech, **kw)
        if len(fed_chunks) >= 3:
            audio_main.running = False
        return acts

    sm.feed = _spy_feed

    # Simulate playback starting while record_phrase is mid-capture (returning partial WAV)
    def _fake_record_phrase(stop_checker=None):
        assert stop_checker() is True
        audio_main.playback_active.set()
        sm.on_playback_start(turn_id="turn_r3", message_id="seg_r3_0")
        assert stop_checker() is False
        # Even if record_phrase returned partial bytes on abort, worker MUST discard them
        return build_wav_from_pcm(b"\x10\x20" * 512)

    rec.record_phrase.side_effect = _fake_record_phrase
    rec.read_chunk.return_value = b"\x05\x06" * 512
    rec.compute_rms.return_value = 900.0

    try:
        with patch.object(audio_main, "I2SMicrophoneRecorder", return_value=rec):
            audio_main.microphone_worker(client)
    finally:
        audio_main.running = True
        audio_main.playback_active.clear()

    # 1. ZERO raw WAV packets published to robot/audio/input!
    for topic, payload, _q, _r in client.published:
        if topic == config.MQTT_AUDIO_INPUT_TOPIC:
            assert isinstance(payload, (bytes, bytearray)) and payload.lstrip().startswith(b"{"), (
                "Raw WAV leaked to robot/audio/input during full-duplex playback!"
            )
    # 2. Subsequent chunks were routed directly to _barge_in_sm.feed!
    assert len(fed_chunks) >= 3


def test_publish_barge_in_and_envelope_audio_input_qos1():
    client = FakeMqttClient()
    audio_main.publish_barge_in_event(client, turn_id="turn_99", message_id="seg_99_0", mode="free_vad")
    barge_pubs = [p for t, p, q, r in client.published if t == config.MQTT_AUDIO_BARGE_IN_TOPIC and q == 1 and r is False]
    assert len(barge_pubs) == 1
    assert json.loads(barge_pubs[0])["turn_id"] == "turn_99"

    wav = build_wav_from_pcm(b"\x11\x22" * 512)
    audio_main.publish_audio_input(
        client,
        wav,
        turn_id="turn_99",
        barge_in_meta={"message_id": "seg_99_0", "turn_id": "turn_99", "ts_ms": 999},
    )
    in_pubs = [(p, q) for t, p, q, _r in client.published if t == config.MQTT_AUDIO_INPUT_TOPIC]
    assert len(in_pubs) == 1
    assert in_pubs[0][1] == 1
    parsed = json.loads(in_pubs[0][0].decode("utf-8"))
    assert parsed["turn_id"] == "turn_99"
    assert base64.b64decode(parsed["wav_b64"]) == wav


def test_motor_busy_boosts_nav_vad_discards_phrase_suppresses_vad_and_works_without_sm():
    client = FakeMqttClient()
    old_sm = audio_main._barge_in_sm
    try:
        # 1) Works even when _barge_in_sm is None (barge-in OFF / half-duplex mode)
        audio_main._barge_in_sm = None
        assert audio_main.handle_motor_busy_payload({"busy": True, "tail_s": 0.30}, now_mono=100.0) is True
        assert audio_main.is_motor_busy_active(now_mono=100.5) is True
        # 2) OR'd into _is_nav_moving_active so VAD threshold automatically boosts to NAV profile
        assert audio_main._is_nav_moving_active(now_mono=100.5) is True
        # 3) Suppresses vad active=True publish while motor_busy
        assert audio_main.publish_vad_state(client, True, now_mono=100.5) is False
        assert not [p for t, p, _q, _r in client.published if t == config.MQTT_AUDIO_VAD_TOPIC]
        # 4) Phrase started during motor_busy is discarded
        assert audio_main.should_discard_motor_busy_phrase(True, now_mono=102.0) is True
        # 5) Auto-expires after max 6.0s if busy=False is lost
        assert audio_main.is_motor_busy_active(now_mono=106.1) is False

        # 6) Explicit busy=False keeps 300ms tail then clears
        audio_main.handle_motor_busy_payload({"busy": True, "tail_s": 0.30}, now_mono=200.0)
        audio_main.handle_motor_busy_payload({"busy": False, "tail_s": 0.30}, now_mono=201.0)
        assert audio_main.is_motor_busy_active(now_mono=201.20) is True
        assert audio_main.is_motor_busy_active(now_mono=201.35) is False
        assert audio_main.publish_vad_state(client, True, now_mono=201.35) is True
        assert len([p for t, p, _q, _r in client.published if t == config.MQTT_AUDIO_VAD_TOPIC]) == 1
    finally:
        audio_main._barge_in_sm = old_sm
        audio_main.handle_motor_busy_payload({"busy": False, "tail_s": 0.0}, now_mono=999.0)
