"""Deterministic unit tests for Audio_service/barge_in.py (injectable clock)."""

import io
import os
import sys
import wave

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from barge_in import (
    BargeInAction,
    BargeInConfig,
    BargeInState,
    BargeInStateMachine,
    PreRollBuffer,
    build_audio_input_envelope,
    build_wav_from_pcm,
)


class FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.t = start

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def _chunk(tag: int, size: int = 1024) -> bytes:
    """512 samples * 2 bytes = 1024 bytes (32 ms @ 16 kHz mono S16_LE)."""
    return bytes([tag % 256]) * size


def test_mode_off_never_triggers():
    clk = FakeClock()
    sm = BargeInStateMachine(BargeInConfig(mode="off"), clock=clk)
    sm.on_playback_start(turn_id="turn_1", message_id="seg_1")
    assert sm.state == BargeInState.IDLE
    for i in range(10):
        clk.advance(0.032)
        assert sm.feed(_chunk(i), is_speech=True, ref_active=True) == []


def test_stage1_pause_latency_and_stage2_confirm_once_with_600ms_preroll():
    clk = FakeClock()
    cfg = BargeInConfig(
        mode="free_vad",
        chunk_duration_s=0.032,
        pre_roll_ms=640,
        trigger_chunks=4,
        blanking_s=0.150,
        confirm_window_s=0.450,
        confirm_speech_chunks=5,
        resume_silence_chunks=8,
    )
    sm = BargeInStateMachine(cfg, clock=clk)
    sm.on_playback_start(turn_id="turn_10", message_id="seg_10_0")
    assert sm.state == BargeInState.SPEAKING

    # Fill 25 chunks of ambient post-AEC audio (> 640 ms) before user starts speaking
    for i in range(25):
        clk.advance(0.032)
        assert sm.feed(_chunk(i), is_speech=False, ref_active=True) == []

    # Speech begins -> MUST pause within <= trigger_chunks + 1 chunks
    pause_action = None
    chunks_until_pause = 0
    for i in range(cfg.trigger_chunks + 1):
        clk.advance(0.032)
        chunks_until_pause += 1
        acts = sm.feed(_chunk(100 + i), is_speech=True, ref_active=True)
        if acts:
            pause_action = acts
            break

    assert pause_action is not None
    assert chunks_until_pause <= cfg.trigger_chunks + 1
    assert pause_action[0]["action"] == BargeInAction.PAUSE_PLAYBACK.value
    assert sm.state == BargeInState.PAUSED_CONFIRM

    # During 150 ms blanking window, speech chunks MUST NOT confirm or emit duplicate pause
    for i in range(4):  # 4 * 32 ms = 128 ms < 150 ms
        clk.advance(0.032)
        assert sm.feed(_chunk(150 + i), is_speech=True, ref_active=False) == []
    assert sm.state == BargeInState.PAUSED_CONFIRM

    # Advance past 150 ms blanking and feed confirm_speech_chunks of real user speech
    confirm_actions = []
    for i in range(cfg.confirm_speech_chunks + 2):
        clk.advance(0.032)
        acts = sm.feed(_chunk(200 + i), is_speech=True, ref_active=False)
        if acts:
            confirm_actions.extend(acts)
            break

    assert sm.state == BargeInState.CONFIRMED
    action_names = [a["action"] for a in confirm_actions]
    assert action_names == [
        BargeInAction.STOP_AND_CANCEL_TURN.value,
        BargeInAction.PUBLISH_BARGE_IN.value,
        BargeInAction.START_CAPTURE.value,
    ]
    assert confirm_actions[1]["turn_id"] == "turn_10"

    # Re-feeding while CONFIRMED or re-starting same cancelled turn MUST NOT emit duplicate barge_in
    clk.advance(0.032)
    assert sm.feed(_chunk(250), is_speech=True) == []
    sm.on_playback_start(turn_id="turn_10", message_id="seg_10_1")
    assert sm.state == BargeInState.CONFIRMED

    # Verify captured pre-roll PCM wraps into valid WAV >= 600 ms
    capture_act = confirm_actions[2]
    wav_bytes = build_wav_from_pcm(capture_act["pre_roll_pcm"], sample_rate=16000, channels=1, sample_width=2)
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getframerate() == 16000
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        dur_ms = (wf.getnframes() / 16000.0) * 1000.0
        assert dur_ms >= 600.0


def test_false_trigger_resumes_playback_cleanly():
    clk = FakeClock()
    cfg = BargeInConfig(
        mode="free_vad",
        trigger_chunks=3,
        blanking_s=0.150,
        confirm_window_s=0.450,
        confirm_speech_chunks=5,
        resume_silence_chunks=4,
    )
    sm = BargeInStateMachine(cfg, clock=clk)
    sm.on_playback_start(turn_id="turn_20", message_id="seg_20_0")

    # Trigger Stage 1 pause
    for i in range(3):
        clk.advance(0.032)
        acts = sm.feed(_chunk(i), is_speech=True, ref_active=True)
    assert acts and acts[0]["action"] == BargeInAction.PAUSE_PLAYBACK.value
    assert sm.state == BargeInState.PAUSED_CONFIRM

    # Advance past blanking + feed silence -> MUST emit RESUME_PLAYBACK and return to SPEAKING
    clk.advance(0.160)
    resume_acts = []
    for i in range(4):
        clk.advance(0.032)
        resume_acts.extend(sm.feed(_chunk(50 + i), is_speech=False, ref_active=False))

    assert [a["action"] for a in resume_acts] == [BargeInAction.RESUME_PLAYBACK.value]
    assert sm.state == BargeInState.SPEAKING


def test_keyword_mode_ignores_generic_speech_until_keyword_hit():
    clk = FakeClock()
    sm = BargeInStateMachine(BargeInConfig(mode="keyword"), clock=clk)
    sm.on_playback_start(turn_id="turn_30", message_id="seg_30_0")

    for i in range(10):
        clk.advance(0.032)
        assert sm.feed(_chunk(i), is_speech=True, keyword_hit=False) == []
    assert sm.state == BargeInState.SPEAKING

    clk.advance(0.032)
    acts = sm.feed(_chunk(99), is_speech=True, keyword_hit=True)
    assert [a["action"] for a in acts] == [BargeInAction.PAUSE_PLAYBACK.value]
    assert sm.state == BargeInState.PAUSED_CONFIRM


def test_effective_vad_threshold_boosts_for_ref_active_and_nav_moving():
    sm = BargeInStateMachine(BargeInConfig(mode="free_vad", vad_ref_active_boost=1.5, vad_nav_moving_boost=1.2))
    assert sm.effective_vad_threshold(200.0) == pytest.approx(200.0)
    assert sm.effective_vad_threshold(200.0, ref_active=True) == pytest.approx(300.0)
    assert sm.effective_vad_threshold(200.0, nav_moving=True) == pytest.approx(240.0)
    assert sm.effective_vad_threshold(200.0, ref_active=True, nav_moving=True) == pytest.approx(360.0)


def test_audio_input_envelope_roundtrip():
    wav_bytes = build_wav_from_pcm(_chunk(7, size=2048))
    env = build_audio_input_envelope(
        wav_bytes,
        turn_id="turn_55",
        barge_in_meta={"message_id": "seg_55_0", "ts_ms": 123456},
    )
    import base64
    import json

    parsed = json.loads(env.decode("utf-8"))
    assert parsed["turn_id"] == "turn_55"
    assert parsed["barge_in"]["message_id"] == "seg_55_0"
    assert base64.b64decode(parsed["wav_b64"]) == wav_bytes


def test_on_playback_start_and_end_ignored_during_paused_confirm_and_confirmed():
    clk = FakeClock()
    cfg = BargeInConfig(mode="free_vad", trigger_chunks=2, blanking_s=0.150, confirm_speech_chunks=2)
    sm = BargeInStateMachine(cfg, clock=clk)
    sm.on_playback_start(turn_id="turn_p1b", message_id="seg_0")

    # Trigger PAUSED_CONFIRM
    clk.advance(0.032)
    sm.feed(_chunk(1), is_speech=True)
    clk.advance(0.032)
    acts = sm.feed(_chunk(2), is_speech=True)
    assert acts[0]["action"] == BargeInAction.PAUSE_PLAYBACK.value
    assert sm.state == BargeInState.PAUSED_CONFIRM

    # P1-b: on_playback_end / next segment on_playback_start MUST NOT clobber PAUSED_CONFIRM
    sm.on_playback_end()
    assert sm.state == BargeInState.PAUSED_CONFIRM
    sm.on_playback_start(turn_id="turn_p1b", message_id="seg_1")
    assert sm.state == BargeInState.PAUSED_CONFIRM

    # Confirm barge-in -> CONFIRMED
    clk.advance(0.200)
    sm.feed(_chunk(3), is_speech=True)
    clk.advance(0.032)
    acts2 = sm.feed(_chunk(4), is_speech=True)
    assert any(a["action"] == BargeInAction.PUBLISH_BARGE_IN.value for a in acts2)
    assert sm.state == BargeInState.CONFIRMED

    # P1-b: on_playback_end / on_playback_start MUST NOT clobber CONFIRMED
    sm.on_playback_end()
    sm.on_playback_start(turn_id="turn_other", message_id="seg_9")
    assert sm.state == BargeInState.CONFIRMED


def test_motor_busy_suppresses_stage1_barge_in_and_300ms_tail():
    clk = FakeClock()
    cfg = BargeInConfig(mode="free_vad", trigger_chunks=2)
    sm = BargeInStateMachine(cfg, clock=clk)
    sm.on_playback_start(turn_id="turn_mb", message_id="seg_0")

    # While motor_busy=True, motor noise speech chunks MUST NOT trigger Stage-1 pause
    sm.set_motor_busy(True)
    assert sm.is_motor_busy() is True
    for i in range(6):
        clk.advance(0.032)
        assert sm.feed(_chunk(i), is_speech=True) == []
    assert sm.state == BargeInState.SPEAKING

    # After motor_busy=False, 300ms tail still suppresses Stage-1 pause
    sm.set_motor_busy(False, tail_s=0.30)
    clk.advance(0.15)
    assert sm.is_motor_busy() is True
    assert sm.feed(_chunk(7), is_speech=True) == []
    assert sm.feed(_chunk(8), is_speech=True) == []
    assert sm.state == BargeInState.SPEAKING

    # Past 300ms tail, real speech triggers Stage-1 pause normally
    clk.advance(0.20)
    assert sm.is_motor_busy() is False
    sm.feed(_chunk(9), is_speech=True)
    acts = sm.feed(_chunk(10), is_speech=True)
    assert acts and acts[0]["action"] == BargeInAction.PAUSE_PLAYBACK.value
    assert sm.state == BargeInState.PAUSED_CONFIRM
