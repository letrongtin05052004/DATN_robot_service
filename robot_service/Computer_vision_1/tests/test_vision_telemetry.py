from __future__ import annotations

import json
from pathlib import Path
import pytest

from vision_telemetry import LatencyBreakdown, VisionTelemetryRecorder, get_hardware_telemetry


def test_latency_breakdown_creation():
    lb = LatencyBreakdown(
        t_gating_us=120.5,
        t_landmark_us=15400.0,
        t_sface_us=4200.0,
        t_fer_us=6300.0,
        t_fusion_us=45.0,
        t_gaze_us=30.0,
        t_gesture_us=25.0,
        t_mqtt_us=85.0,
        t_total_us=26205.5,
        frame_index=0,
        is_active=True,
        face_detected=True,
    )
    assert lb.t_total_us == pytest.approx(26205.5)
    assert lb.is_active is True
    assert lb.frame_index == 0


def test_vision_telemetry_recorder_statistics():
    recorder = VisionTelemetryRecorder()

    # Feed 100 simulated frames with known latencies
    for i in range(100):
        # Base latency around 20ms (20000 us), with top 2% spikes
        spike = 10000.0 if i >= 98 else 0.0
        recorder.record_step(
            LatencyBreakdown(
                t_gating_us=100.0,
                t_landmark_us=10000.0 + spike,
                t_sface_us=4000.0,
                t_fer_us=5000.0,
                t_fusion_us=50.0,
                t_gaze_us=20.0,
                t_gesture_us=20.0,
                t_mqtt_us=50.0,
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
    total_stats = summary["stages"]["total"]
    assert total_stats["median_p50_us"] == pytest.approx(19240.0, abs=10.0)
    assert total_stats["p99_us"] >= 29000.0  # Captured the 99th percentile spike
    assert total_stats["max_us"] == pytest.approx(29240.0, abs=10.0)
    assert total_stats["tail_jitter_us"] == pytest.approx(total_stats["p99_us"] - total_stats["median_p50_us"])

    # FPS checks
    assert "mean_fps" in summary
    assert "fps_1_percent_low" in summary
    assert summary["mean_fps"] > 0


def test_telemetry_export_json_and_csv(tmp_path):
    recorder = VisionTelemetryRecorder()
    for i in range(5):
        recorder.record_step(
            LatencyBreakdown(
                t_gating_us=100.0,
                t_landmark_us=5000.0,
                t_sface_us=2000.0,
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

    recorder.export_json(json_path)
    recorder.export_csv(csv_path)

    assert json_path.exists()
    assert csv_path.exists()

    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["total_frames"] == 5
    assert "stages" in data

    lines = csv_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 6  # Header + 5 frames
    assert "t_total_us" in lines[0]


def test_hardware_telemetry_graceful_fallback():
    hw = get_hardware_telemetry()
    assert isinstance(hw, dict)
    assert "cpu_percent_total" in hw
    assert "ram_rss_mb" in hw
    assert hw["ram_rss_mb"] > 0
    # Temp and throttle might be None or float on non-Pi dev machine, but must not crash
    assert "temp_c" in hw
    assert "throttled_hex" in hw
