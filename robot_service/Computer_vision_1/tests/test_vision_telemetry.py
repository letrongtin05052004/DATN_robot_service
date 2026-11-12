from __future__ import annotations

import json
from pathlib import Path
import time
import pytest

from vision_telemetry import (
    HardwareSamplerThread,
    LatencyBreakdown,
    VisionTelemetryRecorder,
    get_hardware_telemetry,
    is_system_currently_throttled,
)


def test_is_system_currently_throttled():
    # Active throttling (bits 0-3)
    assert is_system_currently_throttled(0x0) is False
    assert is_system_currently_throttled("0x0") is False
    assert is_system_currently_throttled(0x1) is True   # Under-voltage now
    assert is_system_currently_throttled(0x2) is True   # ARM freq capped now
    assert is_system_currently_throttled(0x4) is True   # Currently throttled
    assert is_system_currently_throttled(0x8) is True   # Soft temp limit now

    # Past occurred only (bits 16-19) -> NOT actively throttled
    assert is_system_currently_throttled(0x10000) is False
    assert is_system_currently_throttled(0x50000) is False
    assert is_system_currently_throttled("0x50000") is False

    # Edge cases
    assert is_system_currently_throttled(None) is False
    assert is_system_currently_throttled("invalid") is False


def test_latency_breakdown_creation():
    lb = LatencyBreakdown(
        t_gating_us=120.5,
        t_landmark_us=15400.0,
        t_identity_us=4200.0,
        t_fer_us=6300.0,
        t_fusion_us=45.0,
        t_gaze_us=30.0,
        t_gesture_us=25.0,
        t_mqtt_us=85.0,
        t_unaccounted_us=100.0,
        t_total_us=26305.5,
        frame_index=0,
        is_active=True,
        face_detected=True,
    )
    assert lb.t_total_us == pytest.approx(26305.5)
    assert lb.t_sface_us == pytest.approx(4200.0)  # alias
    assert lb.is_active is True
    assert lb.frame_index == 0


def test_vision_telemetry_recorder_statistics():
    recorder = VisionTelemetryRecorder()

    # Feed 100 simulated frames with known latencies
    for i in range(100):
        # Base latency around 20ms (20000 us), with top 2% spikes
        spike = 10000.0 if i >= 98 else 0.0
        # FER only runs every 3 frames; on other frames, it is None
        fer_time = (5000.0 + spike) if (i % 3 == 0) else None

        recorder.record_step(
            LatencyBreakdown(
                t_gating_us=100.0,
                t_landmark_us=10000.0 + spike,
                t_identity_us=4000.0,
                t_fer_us=fer_time,
                t_fusion_us=50.0,
                t_gaze_us=20.0,
                t_gesture_us=20.0,
                t_mqtt_us=None,
                t_total_us=19240.0 + spike,
                frame_index=i,
                is_active=True,
                face_detected=True,
                frame_duration_s=0.0333,
            )
        )

    summary = recorder.get_summary()
    assert summary["total_frames"] == 100
    assert summary["active_frames"] == 100
    assert summary["idle_frames"] == 0

    # Total latency checks
    total_stats = summary["stages"]["total_active"]
    assert total_stats["median_p50_us"] == pytest.approx(19240.0, abs=10.0)
    assert total_stats["p99_us"] >= 29000.0  # Captured the 99th percentile spike
    assert total_stats["max_us"] == pytest.approx(29240.0, abs=10.0)
    assert total_stats["tail_jitter_us"] == pytest.approx(total_stats["p99_us"] - total_stats["median_p50_us"])

    # FER was run on 34 frames out of 100 -> count must be 34, NOT 100, and median must NOT be 0!
    fer_stats = summary["stages"]["fer"]
    assert fer_stats["samples_ran"] == 34
    assert fer_stats["median_p50_us"] == pytest.approx(5000.0, abs=10.0)

    # MQTT was not run -> samples_ran == 0 and mean_us is None
    mqtt_stats = summary["stages"]["mqtt"]
    assert mqtt_stats["samples_ran"] == 0
    assert mqtt_stats["mean_us"] is None

    # Verify explicit active vs idle separation
    assert "active" in summary["stages"]
    assert "idle" in summary["stages"]
    assert summary["stages"]["active"]["fer"]["samples_ran"] == 34
    assert summary["stages"]["idle"]["total"]["samples_ran"] == 0

    # FPS checks: with 100 frames, 1% low is computed, 0.1% low requires 1000 frames -> None
    assert "mean_fps" in summary
    assert summary["fps_1_percent_low"] is not None
    assert summary["fps_0_1_percent_low"] is None


def test_fps_sample_size_guards():
    recorder = VisionTelemetryRecorder()
    # Feed only 50 frames
    for i in range(50):
        recorder.record_step(
            LatencyBreakdown(
                t_total_us=30000.0,
                frame_duration_s=0.033,
                is_active=False,
            )
        )
    summary = recorder.get_summary()
    # Less than 100 frames -> fps_1_percent_low is None
    assert summary["fps_1_percent_low"] is None
    assert summary["fps_0_1_percent_low"] is None


def test_telemetry_export_json_and_csv(tmp_path):
    recorder = VisionTelemetryRecorder()
    for i in range(5):
        recorder.record_step(
            LatencyBreakdown(
                t_gating_us=100.0,
                t_landmark_us=5000.0,
                t_identity_us=2000.0,
                t_fer_us=3000.0,
                t_fusion_us=40.0,
                t_gaze_us=20.0,
                t_gesture_us=20.0,
                t_mqtt_us=50.0,
                t_total_us=10230.0,
                frame_index=i,
                is_active=(i > 0),
                face_detected=(i > 1),
                frame_duration_s=0.033,
            )
        )

    json_path = tmp_path / "summary.json"
    csv_path = tmp_path / "per_frame.csv"

    recorder.export_json(json_path, extra_metadata={"scenario": "test_scenario", "git_sha": "abc1234"})
    recorder.export_csv(csv_path)

    assert json_path.exists()
    assert csv_path.exists()

    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["total_frames"] == 5
    assert data["benchmark_context"]["scenario"] == "test_scenario"
    assert "stages" in data
    assert "active" in data["stages"]
    assert "idle" in data["stages"]

    lines = csv_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 6  # Header + 5 frames
    assert "t_total_us" in lines[0]


def test_hardware_sampler_thread_measures_process_cpu():
    sampler = HardwareSamplerThread(interval_s=0.05)
    sampler.start()

    # Burn significant CPU in this process so psutil delta registers positive usage
    t0 = time.time()
    total = 0.0
    while (time.time() - t0) < 0.25:
        total += sum(i * i for i in range(2000))

    samples = sampler.stop(timeout=1.0)
    assert len(samples) >= 1
    s = samples[-1]
    assert "cpu_percent_total" in s
    assert "cpu_percent_process" in s
    assert "ram_rss_mb" in s
    assert s["ram_rss_mb"] > 0.0
    # Explicitly prove process CPU is non-zero after prime and CPU consumption
    assert s["cpu_percent_process"] > 0.0
