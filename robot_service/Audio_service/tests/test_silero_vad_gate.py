from __future__ import annotations

import sys
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

if "pyaudio" not in sys.modules:
    _mock_pa = MagicMock()
    _mock_pa.paInt16 = 8
    sys.modules["pyaudio"] = _mock_pa

TESTS_DIR = Path(__file__).resolve().parent
AUDIO_DIR = TESTS_DIR.parent
for _d in (str(AUDIO_DIR), str(TESTS_DIR)):
    if _d not in sys.path:
        sys.path.insert(0, _d)

import silero_vad_gate  # noqa: E402
from silero_vad_gate import SileroVadGate, parse_silero_mode  # noqa: E402


class _FakeOrtSession:
    def __init__(self, probs: list[float], *, delay_s: float = 0.0, fail_on_call: int | None = None):
        self._probs = list(probs)
        self._delay_s = delay_s
        self._fail_on_call = fail_on_call
        self.calls = 0
        self.last_input_shape = None

    def run(self, _out, feeds):
        self.calls += 1
        self.last_input_shape = tuple(feeds["input"].shape)
        if self._fail_on_call is not None and self.calls >= self._fail_on_call:
            raise RuntimeError("boom")
        if self._delay_s > 0.0:
            time.sleep(self._delay_s)
        idx = min(self.calls - 1, len(self._probs) - 1)
        p = self._probs[idx]
        return [[p]], feeds["state"]


def test_parse_silero_mode_variants():
    assert parse_silero_mode("0") == "0"
    assert parse_silero_mode("false") == "0"
    assert parse_silero_mode("shadow") == "shadow"
    assert parse_silero_mode("SHADOW") == "shadow"
    assert parse_silero_mode("1") == "1"
    assert parse_silero_mode("true") == "1"


def test_mode_zero_is_disabled_and_passthrough():
    called = []
    gate = SileroVadGate(mode="0", session_factory=lambda _p: called.append(1))
    assert gate.active is False
    assert called == []
    res = gate.process_pcm16_chunk(b"\x00\x00" * 1024)
    assert res["active"] is False
    assert gate.admit_speech(moving=False)[0] is True
    assert gate.check_pre_stt_gate(speech_s=0.0, probs=[])[0] is True


def test_mode_shadow_runs_continuously_but_never_blocks_or_drops():
    sess = _FakeOrtSession([0.05, 0.08, 0.10, 0.12])
    gate = SileroVadGate(mode="shadow", session_factory=lambda _p: sess)
    assert gate.active is True

    # 1024 samples = 2 frames of 512 samples; each input must include 64-sample context => (1, 576)
    res = gate.process_pcm16_chunk(b"\x01\x00" * 1024)
    assert sess.calls == 2
    assert sess.last_input_shape == (1, 576)
    assert res["probs"] == [0.05, 0.08]

    ok_adm, max_p, tag = gate.admit_speech(moving=False)
    assert ok_adm is True
    assert max_p == pytest.approx(0.08)
    assert tag == "shadow_would_block"

    ok_pre, tag_pre = gate.check_pre_stt_gate(speech_s=0.0, probs=res["probs"])
    assert ok_pre is True
    assert tag_pre == "shadow_would_drop"


def test_mode_enforce_admission_idle_vs_moving_and_pre_stt_gate():
    # Prob 0.42 is below idle threshold (0.50) but above moving threshold (0.38)
    sess = _FakeOrtSession([0.10, 0.42, 0.12, 0.15])
    gate = SileroVadGate(
        mode="1",
        idle_threshold=0.50,
        moving_threshold=0.38,
        pre_stt_prob_threshold=0.45,
        pre_stt_min_speech_s=0.25,
        session_factory=lambda _p: sess,
    )
    gate.process_pcm16_chunk(b"\x02\x00" * 1024)  # probs: 0.10, 0.42 -> max_recent=0.42
    ok_idle, _, tag_idle = gate.admit_speech(moving=False)
    ok_mov, _, tag_mov = gate.admit_speech(moving=True)
    assert ok_idle is False and tag_idle == "blocked"
    assert ok_mov is True and tag_mov == "admit"

    # Pre-STT gate drops short non-speech (<0.25s) and passes valid speech (>=0.25s)
    assert gate.check_pre_stt_gate(speech_s=0.096, probs=[0.1, 0.5, 0.1])[0] is False
    assert gate.check_pre_stt_gate(speech_s=0.32, probs=[0.8, 0.9, 0.7])[0] is True

    # Reset clears recent_probs
    gate.reset_state()
    assert gate.admit_speech(moving=True)[0] is False


def test_auto_fallback_on_missing_model_sha_mismatch_runtime_error_and_slow_frames(tmp_path):
    # 1. Missing model
    g1 = SileroVadGate(mode="1", model_path=str(tmp_path / "does_not_exist.onnx"))
    assert g1.active is False
    assert g1.fallback_reason and "model_missing" in g1.fallback_reason

    # 2. SHA256 mismatch
    bad = tmp_path / "bad.onnx"
    bad.write_bytes(b"corrupt")
    g2 = SileroVadGate(mode="1", model_path=str(bad), expected_sha256="deadbeef")
    assert g2.active is False
    assert g2.fallback_reason and "sha256_mismatch" in g2.fallback_reason

    # 3. Runtime exception during inference
    sess_err = _FakeOrtSession([0.8], fail_on_call=1)
    g3 = SileroVadGate(mode="1", session_factory=lambda _p: sess_err)
    assert g3.active is True
    res = g3.process_pcm16_chunk(b"\x01\x00" * 1024)
    assert res["active"] is False
    assert g3.active is False
    assert g3.admit_speech(moving=False)[0] is True  # clean fallback passthrough

    # 4. Sustained slow inference (> max_latency_ms x max_slow_frames)
    sess_slow = _FakeOrtSession([0.8] * 10, delay_s=0.006)
    g4 = SileroVadGate(
        mode="1",
        max_latency_ms=2.0,
        max_slow_frames=2,
        session_factory=lambda _p: sess_slow,
    )
    assert g4.active is True
    res4 = g4.process_pcm16_chunk(b"\x01\x00" * 1024)  # 2 frames, both > 2ms -> trips fallback
    assert res4["active"] is False
    assert g4.active is False
    assert g4.fallback_reason and "slow_inference" in g4.fallback_reason


def test_auto_reset_after_time_gap_over_300ms(monkeypatch):
    t = [10.0]
    monkeypatch.setattr(time, "monotonic", lambda: t[0])
    sess = _FakeOrtSession([0.9, 0.9, 0.1, 0.1])
    gate = SileroVadGate(mode="1", session_factory=lambda _p: sess)
    gate.process_pcm16_chunk(b"\x01\x00" * 1024)
    assert gate.admit_speech(moving=False)[0] is True  # max_recent=0.9

    # Gap > 0.3s -> must auto-reset before inference so stale 0.9 does NOT linger
    t[0] += 0.5
    gate.process_pcm16_chunk(b"\x01\x00" * 1024)  # next 2 probs are 0.1, 0.1
    assert gate.admit_speech(moving=False)[0] is False


@pytest.mark.parametrize("moving", [False, True])
def test_short_0_6s_phrase_with_ramping_silero_probs_admitted_and_passes_pre_stt(monkeypatch, moving):
    """Claude mandatory test: 0.6s 'dung lai' with slow-ramping Silero probs must NOT be dropped."""
    from test_adaptive_motion_vad import _make_recorder_for_chunks, _make_sine_pcm16

    # 10 chunks (~0.64s) of varying speech followed by 20 chunks (~1.28s) of silence
    speech_chunks = [
        _make_sine_pcm16(800.0, amp)
        for amp in (450, 1200, 600, 1500, 700, 1400, 550, 1300, 650, 1100)
    ]
    silence_chunks = [b"\x00\x00" * 1024 for _ in range(20)]
    chunks = speech_chunks + silence_chunks

    rec = _make_recorder_for_chunks(chunks, monkeypatch, moving=moving)
    rec.silence_duration = 0.5  # shorter silence tail for fast deterministic test
    # Ramping Silero probabilities (2 frames per 1024-sample chunk):
    # Chunks 0..2 (6 frames): [0.1, 0.15, 0.2, 0.25, 0.3, 0.35] -> below idle 0.50 at chunk 2!
    # Chunks 3..9 (14 frames): ramp up to 0.60, 0.80, 0.85... -> confirmed inside pending window!
    ramping_probs = [0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.45, 0.60] + [0.85] * 12 + [0.05] * 40
    sess = _FakeOrtSession(ramping_probs)
    rec.silero_gate = SileroVadGate(
        mode="1",
        idle_threshold=0.50,
        moving_threshold=0.38,
        pre_stt_prob_threshold=0.45,
        pre_stt_min_speech_s=0.25,
        session_factory=lambda _p: sess,
    )

    t = [100.0]
    orig_read = rec.stream.read

    def _timed_read(n, exception_on_overflow=False):
        t[0] += 0.064
        return orig_read(n, exception_on_overflow=exception_on_overflow)

    rec.stream.read = _timed_read
    monkeypatch.setattr(time, "monotonic", lambda: t[0])

    wav = rec.record_phrase(stop_checker=lambda: rec.stream._idx < len(chunks))
    assert wav is not None and len(wav) > 44

