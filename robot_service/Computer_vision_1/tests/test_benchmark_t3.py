from __future__ import annotations

import json
from pathlib import Path
import pytest

from benchmarks.benchmark_t3_optical_gating import (
    simulate_photon_to_mqtt_timing,
    verify_imx500_motion_gating_and_resume_latency,
)


def test_simulate_photon_to_mqtt_timing():
    # Simulate a flash at t=100.0, camera frame arrives at t=100.033 (33ms sensor readout),
    # pipeline finishes at t=100.055, MQTT receives at t=100.057
    result = simulate_photon_to_mqtt_timing(
        flash_epoch_s=100.0,
        frame_captured_s=100.033,
        pipeline_finish_s=100.055,
        mqtt_received_s=100.057,
    )
    assert result["total_photon_to_mqtt_ms"] == pytest.approx(57.0, abs=0.1)
    assert result["sensor_readout_ms"] == pytest.approx(33.0, abs=0.1)
    assert result["pipeline_compute_ms"] == pytest.approx(22.0, abs=0.1)
    assert result["mqtt_network_ms"] == pytest.approx(2.0, abs=0.1)


def test_verify_imx500_motion_gating_and_resume_latency():
    report = verify_imx500_motion_gating_and_resume_latency(
        min_dwell_seconds=0.5,
        min_confidence=0.55,
        min_box_ratio=0.06,
    )

    assert report["suppression_verified"] is True
    assert report["resume_latency_s"] >= 0.5  # Respects dwell threshold
    assert "suppression_reason" in report
    assert report["suppression_reason"] == "suppressed_by_robot_movement"
