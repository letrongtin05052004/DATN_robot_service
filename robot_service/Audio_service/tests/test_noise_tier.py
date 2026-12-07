"""Comprehensive offline tests for NoiseTierEstimator, VadProfileComposer, and Audio_service integration.

Covers Claude's locked verification gates:
- T0: NAV_LISTEN + Dashboard `_USER_VAD_BASE_RMS` characterization & composition
- S1–S11: X3 acoustic zone scenarios (quiet->loud 5-9s, loud->quiet 2.5-5s, boundary <=2 switches,
  TTS negative control + 1s cooldown, phrase_active deferral, motor/nav/sat/loopback/reset eligibility,
  relocation fast path <=2.5s, shadow/off modes, floor clamp downwards-only, LOUD ceiling headroom)
- G6: 500-event randomized state machine fuzz followed by reset() == exact frozen baseline
- G10/G11: Full `I2SMicrophoneRecorder.record_phrase()` integration with PCM16 chunks
"""

from __future__ import annotations

import json
import os
import random
import struct
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import audio_hardware
import config
import main as audio_main
from noise_tier import (
    DEFAULT_TIER_PROFILES,
    NoiseTier,
    NoiseTierEstimator,
    VadProfile,
    VadProfileComposer,
    compute_composed_threshold,
    nearest_rank_percentile,
    validate_tier_thresholds,
)


CHUNK_DT = 512.0 / 16000.0  # 0.032s per 512-sample chunk @ 16 kHz


def _make_baseline() -> VadProfile:
    return VadProfile(
        base_threshold=130.0,
        multiplier=1.65,
        margin=40.0,
        ceiling=1200.0,
        speech_start_chunks=3,
        min_speech_duration=0.20,
    )


def _make_tracker_and_recorder(initial_floor: float = 80.0):
    tracker = audio_hardware.AdaptiveVADTracker(
        base_threshold=130.0,
        multiplier=1.65,
        margin=40.0,
        ceiling=1200.0,
        speech_start_chunks=3,
        initial_noise_floor=initial_floor,
    )
    recorder = SimpleNamespace(
        vad_tracker=tracker,
        noise_floor=tracker.noise_floor,
        silence_threshold=tracker.threshold,
        min_speech_duration=0.20,
        phrase_active=False,
        loopback_test=False,
        silero_gate=SimpleNamespace(idle_threshold=0.50),
    )
    return tracker, recorder


def _make_pcm16_chunk(amplitude: int, samples: int = 512) -> bytes:
    """Create a deterministic PCM16 square/alternating wave with RMS ~= amplitude."""
    amp = max(0, min(30000, int(amplitude)))
    vals = [amp if (i % 2 == 0) else -amp for i in range(samples)]
    return struct.pack(f"<{samples}h", *vals)


# ---------------------------------------------------------------------------
# T0: Characterization of NAV_LISTEN & Dashboard override via VadProfileComposer
# ---------------------------------------------------------------------------

def test_t0_nav_and_dashboard_override_composition_and_mqtt_thread_safety():
    tracker, recorder = _make_tracker_and_recorder(initial_floor=90.0)
    composer = VadProfileComposer(_make_baseline(), mode="1")

    # 1. Dashboard sets user base to 200 via MQTT handler (when composer active)
    orig_rec = audio_main.mic_recorder
    orig_comp = audio_main._vad_profile_composer
    orig_user_base = audio_main._USER_VAD_BASE_RMS
    orig_silence_thr = config.SILENCE_THRESHOLD
    orig_ctrl_dbfs = audio_main._AUDIO_CTRL_STATE.get("vad_threshold_dbfs")
    try:
        audio_main.mic_recorder = recorder
        audio_main._vad_profile_composer = composer
        audio_main._USER_VAD_BASE_RMS = None

        # Simulate phrase_active=True during MQTT command: tracker MUST NOT be mutated by MQTT thread
        recorder.phrase_active = True
        before_base = tracker.base_threshold
        payload = json.dumps({"cmd": "vad", "value": -40}).encode("utf-8")
        audio_main.handle_audio_control_command(MagicMock(), payload)
        assert tracker.base_threshold == before_base
        assert composer.dirty is True

        # Still deferred while phrase_active=True
        assert composer.apply(tracker, recorder, phrase_active=True) is False
        assert tracker.base_threshold == before_base

        # Once phrase ends, mic thread applies it cleanly
        recorder.phrase_active = False
        assert composer.apply(tracker, recorder, phrase_active=False) is True
        expected_user_rms = audio_main._dbfs_to_rms(-40)
        assert tracker.base_threshold == pytest.approx(expected_user_rms)

        # 2. NAV_LISTEN activates -> max() with nav_base (280), nav_margin (120), nav_min_speech (0.40)
        composer.set_nav_active(True)
        assert composer.apply(tracker, recorder, phrase_active=False) is True
        assert tracker.base_threshold == pytest.approx(max(expected_user_rms, 280.0))
        assert tracker.margin == pytest.approx(120.0)
        assert recorder.min_speech_duration == pytest.approx(0.40)

        # 3. NAV_LISTEN deactivates -> preserves user's Dashboard override, restores margin & min_speech
        composer.set_nav_active(False)
        assert composer.apply(tracker, recorder, phrase_active=False) is True
        assert tracker.base_threshold == pytest.approx(expected_user_rms)
        assert tracker.margin == pytest.approx(40.0)
        assert recorder.min_speech_duration == pytest.approx(0.20)
    finally:
        audio_main.mic_recorder = orig_rec
        audio_main._vad_profile_composer = orig_comp
        audio_main._USER_VAD_BASE_RMS = orig_user_base
        config.SILENCE_THRESHOLD = orig_silence_thr
        if orig_ctrl_dbfs is not None:
            audio_main._AUDIO_CTRL_STATE["vad_threshold_dbfs"] = orig_ctrl_dbfs


# ---------------------------------------------------------------------------
# S1–S11: X3 acoustic zone simulation scenarios
# ---------------------------------------------------------------------------

def test_s1_quiet_to_loud_transition_within_5_to_9_seconds():
    t = 0.0
    est = NoiseTierEstimator(clock=lambda: t)

    # 6s of quiet ambient (~80 RMS)
    while t < 6.0:
        est.observe(80.0, now=t)
        t += CHUNK_DT
    assert est.tier == NoiseTier.QUIET

    # Step change to loud hall (~800 RMS)
    t_start = t
    t_reached_loud = None
    while t - t_start <= 12.0:
        tier, changed = est.observe(800.0, now=t)
        if tier == NoiseTier.LOUD and t_reached_loud is None:
            t_reached_loud = t - t_start
            break
        t += CHUNK_DT

    assert t_reached_loud is not None, "Failed to reach LOUD tier"
    assert 5.0 <= t_reached_loud <= 9.0, f"quiet->loud took {t_reached_loud:.2f}s (expected 5-9s)"


def test_s2_loud_to_quiet_transition_within_2_5_to_5_seconds():
    t = 0.0
    est = NoiseTierEstimator(initial_tier=NoiseTier.LOUD, clock=lambda: t)

    # 6s of loud ambient (~800 RMS)
    while t < 6.0:
        est.observe(800.0, now=t)
        t += CHUNK_DT
    assert est.tier == NoiseTier.LOUD

    # Step change into quiet room (~80 RMS)
    t_start = t
    t_reached_quiet = None
    while t - t_start <= 10.0:
        tier, _ = est.observe(80.0, now=t)
        if tier == NoiseTier.QUIET and t_reached_quiet is None:
            t_reached_quiet = t - t_start
            break
        t += CHUNK_DT

    assert t_reached_quiet is not None, "Failed to reach QUIET tier"
    assert 2.5 <= t_reached_quiet <= 5.0, f"loud->quiet took {t_reached_quiet:.2f}s (expected 2.5-5s)"


def test_s3_boundary_oscillation_anti_thrash_at_most_2_switches():
    t = 0.0
    est = NoiseTierEstimator(clock=lambda: t)

    # Oscillate around QUIET/NORMAL boundary (195 +/- 35 -> 160..230) every 1.0s for 60s
    while t < 60.0:
        rms = 230.0 if (int(t) % 2 == 0) else 160.0
        est.observe(rms, now=t)
        t += CHUNK_DT
    assert est.switch_count <= 2, f"Boundary thrashing: {est.switch_count} switches"


def test_s4_tts_negative_control_and_1s_post_tts_cooldown():
    t = 0.0
    est = NoiseTierEstimator(clock=lambda: t)

    # Seed quiet baseline
    while t < 6.0:
        est.observe(80.0, now=t)
        t += CHUNK_DT
    assert est.tier == NoiseTier.QUIET

    # 10s of loud robot TTS playback (2500 RMS) must be completely ignored
    while t < 16.0:
        est.observe(2500.0, now=t, playback_active=True)
        t += CHUNK_DT
    assert est.tier == NoiseTier.QUIET
    assert est.switch_count == 0

    # Playback ends; during 1.0s post-TTS cooldown, reverberation (2000 RMS) must still be ignored
    est.mark_playback_ended(now=t)
    t_end = t
    while t - t_end < 0.98:
        assert est.is_eligible(now=t) is False
        est.observe(2000.0, now=t)
        t += CHUNK_DT
    assert est.tier == NoiseTier.QUIET
    assert est.switch_count == 0

    # After 1.0s cooldown expires, eligibility resumes
    t = t_end + 1.05
    assert est.is_eligible(now=t) is True


def test_s5_s6_eligibility_gates_block_contamination():
    t = 10.0
    est = NoiseTierEstimator(clock=lambda: t)

    assert est.is_eligible(now=t, phrase_active=True) is False
    assert est.is_eligible(now=t, playback_active=True) is False
    assert est.is_eligible(now=t, nav_moving=True) is False
    assert est.is_eligible(now=t, motor_busy=True) is False
    assert est.is_eligible(now=t, saturated=True) is False
    assert est.is_eligible(now=t, loopback=True) is False

    est.mark_capture_reset(now=t)
    assert est.is_eligible(now=t + 0.10) is False
    assert est.is_eligible(now=t + 0.25) is True


def test_s7_relocation_fast_path_after_nav_stops_within_2_5s():
    t = 0.0
    est = NoiseTierEstimator(clock=lambda: t)

    # Start in quiet room
    while t < 6.0:
        est.observe(75.0, now=t)
        t += CHUNK_DT
    assert est.tier == NoiseTier.QUIET

    # Robot navigates into loud lobby
    while t < 10.0:
        est.observe(900.0, now=t, nav_moving=True)
        t += CHUNK_DT
    assert est.tier == NoiseTier.QUIET

    # Robot stops in loud lobby -> relocation fast path activates
    t_stop = t
    est.on_nav_stopped(now=t_stop)
    t_switched = None
    while t - t_stop <= 3.0:
        tier, _ = est.observe(900.0, now=t)
        if tier == NoiseTier.LOUD and t_switched is None:
            t_switched = t - t_stop
            break
        t += CHUNK_DT

    assert t_switched is not None, "Relocation fast path failed to reach LOUD"
    assert t_switched <= 2.5, f"Relocation took {t_switched:.2f}s (must be <= 2.5s)"


def test_s8_modes_off_and_shadow_do_not_mutate_tracker_profile():
    for mode in ("0", "shadow"):
        tracker, recorder = _make_tracker_and_recorder(initial_floor=90.0)
        composer = VadProfileComposer(_make_baseline(), mode=mode)
        composer.set_tier(NoiseTier.LOUD)
        composer.apply(tracker, recorder, phrase_active=False, force=True)
        assert tracker.ceiling == pytest.approx(1200.0)
        assert tracker.multiplier == pytest.approx(1.65)
        assert tracker.margin == pytest.approx(40.0)
        assert tracker.speech_start_chunks == 3


def test_s9_s10_floor_invariant_loud_ceiling_and_p50_clamp():
    # P1-1: 1000 random floor values must match audio_hardware.compute_vad_threshold identically
    rng = random.Random(42)
    tracker, recorder = _make_tracker_and_recorder(initial_floor=100.0)
    composer = VadProfileComposer(_make_baseline(), mode="1")
    for _ in range(1000):
        nf = rng.uniform(0.0, 4000.0)
        tier = rng.choice([NoiseTier.QUIET, NoiseTier.NORMAL, NoiseTier.LOUD])
        composer.set_tier(tier)
        tracker.noise_floor = nf
        composer.apply(tracker, recorder, phrase_active=False, force=True)
        expected = audio_hardware.compute_vad_threshold(
            nf,
            base_threshold=tracker.base_threshold,
            multiplier=tracker.multiplier,
            margin=tracker.margin,
            ceiling=tracker.ceiling,
        )
        assert tracker.threshold == pytest.approx(expected)
        assert tracker.noise_floor == pytest.approx(nf)

    # P1-1: Mode 0 at floor=1300, ceiling=1200, margin=40 MUST preserve floor=1300, threshold=1340 (HEAD parity)
    t0, r0 = _make_tracker_and_recorder(initial_floor=1300.0)
    c0 = VadProfileComposer(_make_baseline(), mode="0")
    c0.set_nav_active(True)
    c0.apply(t0, r0, phrase_active=False)
    assert t0.noise_floor == pytest.approx(1300.0)
    assert t0.threshold == pytest.approx(1300.0 + 120.0)  # nav margin=120 -> 1420
    c0.set_nav_active(False)
    c0.apply(t0, r0, phrase_active=False)
    assert t0.noise_floor == pytest.approx(1300.0)
    assert t0.threshold == pytest.approx(1340.0)  # floor 1300 + margin 40, NOT 1200!

    # S10: In LOUD zone with ambient floor=1000, ceiling=3000 -> threshold=2000 (not capped at 1200)
    t_loud, r_loud = _make_tracker_and_recorder(initial_floor=1000.0)
    c_loud = VadProfileComposer(_make_baseline(), mode="1")
    c_loud.set_tier(NoiseTier.LOUD)
    c_loud.apply(t_loud, r_loud, phrase_active=False)
    assert t_loud.ceiling == pytest.approx(3000.0)
    assert t_loud.threshold == pytest.approx(2000.0)
    assert r_loud.silence_threshold == pytest.approx(2000.0)

    # P2-3: Downwards-only p50 floor clamp (only in mode "1", stationary, never raises floor)
    t_cl, r_cl = _make_tracker_and_recorder(initial_floor=900.0)
    c_cl = VadProfileComposer(_make_baseline(), mode="1", calib_floor=80.0)
    c_cl.apply(t_cl, r_cl, phrase_active=False, force=True, ambient_p50=100.0)
    assert t_cl.noise_floor == pytest.approx(150.0)  # min(900, max(100*1.5, 80))
    # Never raises floor when cur_floor < p50*1.5
    t_cl.noise_floor = 60.0
    c_cl.apply(t_cl, r_cl, phrase_active=False, force=True, ambient_p50=100.0)
    assert t_cl.noise_floor == pytest.approx(60.0)
    # Never clamps when nav_active=True
    t_cl.noise_floor = 900.0
    c_cl.set_nav_active(True)
    c_cl.apply(t_cl, r_cl, phrase_active=False, force=True, ambient_p50=100.0)
    assert t_cl.noise_floor == pytest.approx(900.0)


def test_p1_2_adaptive_motion_vad_still_applies_dashboard_override():
    for mode in ("0", "1"):
        tracker, recorder = _make_tracker_and_recorder(initial_floor=90.0)
        composer = VadProfileComposer(
            _make_baseline(),
            mode=mode,
            adaptive_motion_vad=True,
        )
        # Dashboard sets user base to 350 RMS while motion VAD is enabled
        composer.set_user_base(350.0)
        composer.set_nav_active(True)
        assert composer.apply(tracker, recorder, phrase_active=False) is True
        # Dashboard override applied; NAV overlay skipped because adaptive_motion_vad=True
        assert tracker.base_threshold == pytest.approx(350.0)
        assert tracker.margin == pytest.approx(40.0)


def test_p2_1_silero_baseline_preserved_and_restored():
    tracker, recorder = _make_tracker_and_recorder(initial_floor=90.0)
    baseline = _make_baseline()  # silero_idle_threshold = 0.50
    composer = VadProfileComposer(baseline, mode="1")

    # QUIET tier profile has 0.45, but max(baseline=0.50, 0.45) must keep 0.50
    composer.set_tier(NoiseTier.QUIET)
    composer.apply(tracker, recorder, phrase_active=False, force=True)
    assert recorder.silero_gate.idle_threshold == pytest.approx(0.50)

    # LOUD tier raises silero threshold to 0.60
    composer.set_tier(NoiseTier.LOUD)
    composer.apply(tracker, recorder, phrase_active=False)
    assert recorder.silero_gate.idle_threshold == pytest.approx(0.60)

    # Switching to mode "0" or "shadow" restores baseline 0.50 (never stuck at 0.60)
    for off_mode in ("0", "shadow"):
        composer.set_mode(off_mode)
        composer.apply(tracker, recorder, phrase_active=False)
        assert recorder.silero_gate.idle_threshold == pytest.approx(0.50)


def test_p2_2_relocation_fast_path_survives_arrival_tts_and_cooldown():
    t = 0.0
    est = NoiseTierEstimator(clock=lambda: t)

    # Start in quiet room
    while t < 6.0:
        est.observe(75.0, now=t)
        t += CHUNK_DT
    assert est.tier == NoiseTier.QUIET

    # Navigate to loud lobby and stop
    t_stop = t
    est.on_nav_stopped(now=t_stop)

    # Robot speaks a 3.5s arrival announcement ("Đã đến nơi") -> playback_active=True
    while t - t_stop < 3.5:
        est.observe(2200.0, now=t, playback_active=True)
        t += CHUNK_DT
    t_tts_end = t
    est.mark_playback_ended(now=t_tts_end)

    # 1.0s post-TTS cooldown + ambient loud lobby (850 RMS)
    t_switched = None
    while t - t_tts_end <= 4.0:
        tier, _ = est.observe(850.0, now=t)
        if tier == NoiseTier.LOUD and t_switched is None:
            t_switched = t - t_tts_end
            break
        t += CHUNK_DT

    assert t_switched is not None, "Relocation failed after arrival TTS"
    # 1.0s cooldown + <= 1.5s relocation fast path -> <= 2.5s after TTS ends
    assert t_switched <= 2.5, f"Took {t_switched:.2f}s after TTS ended (expected <= 2.5s)"


def test_p2_4_gaussian_noisy_scenarios():
    rng = random.Random(777)

    # 10 minutes quiet (60 +/- 15) -> QUIET, 0 switches
    t = 0.0
    est = NoiseTierEstimator(clock=lambda: t)
    while t < 600.0:
        est.observe(max(0.0, rng.gauss(60.0, 15.0)), now=t)
        t += CHUNK_DT
    assert est.tier == NoiseTier.QUIET
    assert est.switch_count == 0

    # 10 minutes boundary oscillation (480 / 600) -> <= 2 switches
    t = 0.0
    est_b = NoiseTierEstimator(clock=lambda: t)
    while t < 600.0:
        mean = 600.0 if (int(t / 2.0) % 2 == 0) else 480.0
        est_b.observe(max(0.0, rng.gauss(mean, 25.0)), now=t)
        t += CHUNK_DT
    assert est_b.switch_count <= 2


def test_g9_concurrent_mqtt_and_mic_threads_10k_iterations():
    import threading as _threading

    tracker, recorder = _make_tracker_and_recorder(initial_floor=100.0)
    composer = VadProfileComposer(_make_baseline(), mode="1")
    errors: list[Exception] = []

    def _mqtt_writer():
        try:
            for i in range(10000):
                composer.set_user_base(130.0 + (i % 5) * 40.0)
                if i % 10 == 0:
                    composer.set_nav_active((i // 10) % 2 == 0)
        except Exception as exc:
            errors.append(exc)

    def _mic_applier():
        try:
            for i in range(10000):
                if i % 7 == 0:
                    composer.set_tier([NoiseTier.QUIET, NoiseTier.NORMAL, NoiseTier.LOUD][i % 3])
                composer.apply(tracker, recorder, phrase_active=(i % 4 == 0))
        except Exception as exc:
            errors.append(exc)

    t1 = _threading.Thread(target=_mqtt_writer)
    t2 = _threading.Thread(target=_mic_applier)
    t1.start()
    t2.start()
    t1.join(timeout=10.0)
    t2.join(timeout=10.0)
    assert errors == []
    assert tracker.threshold >= tracker.noise_floor + tracker.margin


def test_g10_g11_noisy_hall_false_triggers_and_soft_quiet_speech(monkeypatch):
    monkeypatch.setattr(audio_hardware, "pyaudio", SimpleNamespace(PyAudio=MagicMock()))
    rng = random.Random(12345)

    # Part A: Noisy hall (900 +/- 200 RMS + short 4-chunk 1300-1550 RMS bursts)
    # mode 0 (ceiling=1200) false-triggers; mode 1 LOUD (ceiling=3000, mult=2.0 -> thr=1800) has 0 false triggers,
    # while speech (3500 RMS) still triggers!
    noise_samples = [max(200.0, rng.gauss(900.0, 200.0)) for _ in range(300)]
    for burst_start in (40, 120, 210):
        noise_samples[burst_start : burst_start + 4] = [1320.0, 1480.0, 1390.0, 1520.0]

    t_m0, r_m0 = _make_tracker_and_recorder(initial_floor=900.0)
    c_m0 = VadProfileComposer(_make_baseline(), mode="0")
    c_m0.apply(t_m0, r_m0, phrase_active=False, force=True)
    m0_triggers = sum(1 for x in noise_samples if t_m0.feed_idle_chunk(x))

    t_m1, r_m1 = _make_tracker_and_recorder(initial_floor=900.0)
    c_m1 = VadProfileComposer(_make_baseline(), mode="1")
    c_m1.set_tier(NoiseTier.LOUD)
    c_m1.apply(t_m1, r_m1, phrase_active=False, force=True)
    m1_triggers = sum(1 for x in noise_samples if t_m1.feed_idle_chunk(x))

    assert m0_triggers > 0, "Expected mode 0 to false-trigger on 900+/-250 hall noise"
    assert m1_triggers == 0, f"Expected mode 1 LOUD to have 0 false triggers, got {m1_triggers}"

    # Speech at 3500 RMS (dynamic) in LOUD tier still triggers
    speech_triggered = any(
        t_m1.feed_idle_chunk(3200.0 + (i % 3) * 400.0) for i in range(6)
    )
    assert speech_triggered is True

    # Part B: Quiet room with soft speech (~400 RMS) in mode 1 QUIET still triggers cleanly
    t_q, r_q = _make_tracker_and_recorder(initial_floor=70.0)
    c_q = VadProfileComposer(_make_baseline(), mode="1")
    c_q.set_tier(NoiseTier.QUIET)
    c_q.apply(t_q, r_q, phrase_active=False, force=True)
    soft_triggered = any(
        t_q.feed_idle_chunk(360.0 + (i % 3) * 45.0) for i in range(5)
    )
    assert soft_triggered is True


def test_validate_tier_thresholds():
    assert validate_tier_thresholds(
        normal_down_rms=170, normal_up_rms=220, loud_down_rms=420, loud_up_rms=550
    ) is True
    assert validate_tier_thresholds(
        normal_down_rms=250, normal_up_rms=220, loud_down_rms=420, loud_up_rms=550
    ) is False


# ---------------------------------------------------------------------------
# G6: 500-event randomized sequence followed by reset() == exact baseline
# ---------------------------------------------------------------------------

def test_g6_500_random_events_then_reset_restores_exact_baseline():
    rng = random.Random(20261208)
    baseline = _make_baseline()
    tracker, recorder = _make_tracker_and_recorder(initial_floor=100.0)
    composer = VadProfileComposer(baseline, mode="1")

    tiers = [NoiseTier.QUIET, NoiseTier.NORMAL, NoiseTier.LOUD]
    modes = ["0", "shadow", "1"]

    for _ in range(500):
        action = rng.choice(["user", "nav", "tier", "mode", "apply"])
        if action == "user":
            composer.set_user_base(rng.choice([None, 150.0, 260.0, 400.0]))
        elif action == "nav":
            composer.set_nav_active(rng.choice([True, False]))
        elif action == "tier":
            composer.set_tier(rng.choice(tiers))
        elif action == "mode":
            composer.set_mode(rng.choice(modes))
        else:
            phrase_active = rng.choice([True, False])
            composer.apply(tracker, recorder, phrase_active=phrase_active)

    composer.set_mode("1")
    composer.reset()
    assert composer.apply(tracker, recorder, phrase_active=False) is True

    assert tracker.base_threshold == pytest.approx(baseline.base_threshold)
    assert tracker.multiplier == pytest.approx(baseline.multiplier)
    assert tracker.margin == pytest.approx(baseline.margin)
    assert tracker.ceiling == pytest.approx(baseline.ceiling)
    assert tracker.speech_start_chunks == baseline.speech_start_chunks
    assert recorder.min_speech_duration == pytest.approx(baseline.min_speech_duration)


# ---------------------------------------------------------------------------
# G10/G11: Full record_phrase() integration with NoiseTierEstimator + Composer
# ---------------------------------------------------------------------------

def test_g10_g11_record_phrase_integration_and_deferred_apply(monkeypatch):
    monkeypatch.setattr(audio_hardware, "pyaudio", SimpleNamespace(PyAudio=MagicMock()))
    t = 0.0
    monkeypatch.setattr(audio_hardware.time, "monotonic", lambda: t)
    est = NoiseTierEstimator(
        window_s=1.5,
        attack_s=0.3,
        min_samples=10,
        clock=lambda: t,
    )
    recorder = audio_hardware.I2SMicrophoneRecorder()
    recorder.loopback_test = False
    recorder.enable_noise_reduction = False
    recorder.silence_duration = 0.15
    recorder.idle_silence_duration = 0.15
    recorder.min_speech_duration = 0.10
    recorder.vad_tracker.noise_floor = 80.0
    recorder.vad_tracker.threshold = 130.0
    recorder.silence_threshold = 130.0

    _raw_ceil = getattr(recorder.vad_tracker, "ceiling", None)
    baseline = VadProfile(
        base_threshold=float(recorder.vad_tracker.base_threshold),
        multiplier=float(recorder.vad_tracker.multiplier),
        margin=float(recorder.vad_tracker.margin),
        ceiling=float(_raw_ceil if _raw_ceil is not None else getattr(config, "VAD_THRESHOLD_CEILING", 1200)),
        speech_start_chunks=int(recorder.vad_tracker.speech_start_chunks),
        min_speech_duration=float(recorder.min_speech_duration),
    )
    composer = VadProfileComposer(baseline, mode="1")

    # Build a synthetic PCM stream:
    # - 70 chunks (~2.24s) of steady moderate noise (~300 RMS after MIC_GAIN=2.5 -> raw=120)
    #   to push NoiseTier from QUIET -> NORMAL
    # - 15 chunks (~0.48s) of speech (raw=2000 -> proc=5000 RMS, dynamic alternating)
    # - 10 chunks (~0.32s) of post-speech quiet (raw=20 -> proc=50 RMS) to close phrase
    idle_chunk = _make_pcm16_chunk(120)
    speech_chunks = [_make_pcm16_chunk(1500 + (i % 5) * 400) for i in range(15)]
    silence_chunk = _make_pcm16_chunk(20)
    stream_chunks = [idle_chunk] * 70 + speech_chunks + [silence_chunk] * 15
    idx = 0

    class _FakeStream:
        def read(self, _n, exception_on_overflow=False):
            nonlocal idx, t
            t += CHUNK_DT
            if idx < len(stream_chunks):
                data = stream_chunks[idx]
                idx += 1
                return data
            return silence_chunk

    recorder.stream = _FakeStream()
    observed_phrase_active_during_speech = []

    def _on_idle(rms_val: float, is_bad: bool):
        tier, changed = est.observe(
            rms_val,
            now=t,
            phrase_active=recorder.phrase_active,
            saturated=is_bad,
        )
        if changed:
            composer.set_tier(tier)
            composer.apply(recorder.vad_tracker, recorder, phrase_active=recorder.phrase_active)

    def _stop_checker():
        if recorder.phrase_active:
            observed_phrase_active_during_speech.append(True)
            # Trigger a pending NAV update mid-phrase -> must be DEFERRED until phrase ends
            composer.set_nav_active(True)
            assert composer.apply(recorder.vad_tracker, recorder, phrase_active=True) is False
        return idx < len(stream_chunks)

    recorder.on_idle_rms_sample = _on_idle
    wav_bytes = recorder.record_phrase(stop_checker=_stop_checker)

    assert wav_bytes is not None and wav_bytes[:4] == b"RIFF"
    assert recorder.phrase_active is False
    assert len(observed_phrase_active_during_speech) > 0
    assert est.tier == NoiseTier.NORMAL
    # Deferred NAV update can now be applied after phrase completes
    assert composer.apply(recorder.vad_tracker, recorder, phrase_active=False) is True
    assert recorder.vad_tracker.base_threshold >= 280.0


def test_nearest_rank_percentile_basic():
    assert nearest_rank_percentile([], 20.0) == 0.0
    assert nearest_rank_percentile([10.0, 20.0, 30.0, 40.0, 50.0], 20.0) == 10.0
    assert nearest_rank_percentile([10.0, 20.0, 30.0, 40.0, 50.0], 90.0) == 50.0
