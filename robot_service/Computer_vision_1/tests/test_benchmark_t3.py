from __future__ import annotations

import pytest

from benchmarks.benchmark_t3_optical_gating import (
    format_photon_to_mqtt_timing_budget,
    verify_imx500_gating_state_machine,
)


def test_format_photon_to_mqtt_timing_budget_analytical():
    budget = format_photon_to_mqtt_timing_budget(
        sensor_readout_ms=33.3,
        pipeline_compute_ms=25.0,
        mqtt_network_ms=2.0,
        measured=False,
    )
    assert budget["measured"] is False
    assert budget["source"] == "analytical_budget_estimate"
    assert budget["total_photon_to_mqtt_ms"] == pytest.approx(60.3, abs=0.01)
    assert "note" in budget


def test_format_photon_to_mqtt_timing_budget_measured():
    budget = format_photon_to_mqtt_timing_budget(
        sensor_readout_ms=30.0,
        pipeline_compute_ms=20.0,
        mqtt_network_ms=1.5,
        measured=True,
    )
    assert budget["measured"] is True
    assert budget["source"] == "physical_photodiode_measurement"
    assert budget["total_photon_to_mqtt_ms"] == pytest.approx(51.5, abs=0.01)


def test_verify_imx500_gating_state_machine_success():
    report = verify_imx500_gating_state_machine(
        min_dwell_seconds=0.5,
        min_confidence=0.55,
        min_box_ratio=0.06,
    )

    assert report["suppression_verified"] is True
    assert report["suppression_reason"] == "suppressed_by_robot_movement"
    assert report["resume_status"] == "resumed"
    assert report["resume_latency_s"] is not None
    assert report["resume_latency_s"] >= 0.5


def test_verify_imx500_gating_state_machine_resume_failed_timeout():
    # If dwell requirement is 3.0s but search timeout is 1.0s, search loop will not engage in time -> returns None
    report = verify_imx500_gating_state_machine(
        min_dwell_seconds=3.0,
        max_search_seconds=1.0,
    )

    assert report["suppression_verified"] is True
    assert report["resume_status"] == "resume_failed"
    assert report["resume_latency_s"] is None
