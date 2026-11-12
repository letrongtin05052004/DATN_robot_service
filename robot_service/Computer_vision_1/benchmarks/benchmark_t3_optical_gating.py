"""Tier-3 Optical Timing & IMX500 Hardware Motion Gating State-Machine Verification.

1. Optical photon-to-MQTT timing model:
   Breaks down the analytical budget between sensor readout, pipeline computation, and MQTT dispatch.
   Physical optical measurements require hardware setup (photodiode / chrony / PTP sync).
2. Verifies IMX500 Gating State Machine logic:
   Validates suppression when robot motion is signaled, and computes the state machine resume latency.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time
from typing import Optional

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from imx500_gating import IMX500GatingController


def format_photon_to_mqtt_timing_budget(
    sensor_readout_ms: float = 33.3,
    pipeline_compute_ms: float = 25.0,
    mqtt_network_ms: float = 2.0,
    measured: bool = False,
) -> dict:
    """Format the photon-to-MQTT timing budget. Explicitly flags whether values are measured or analytical."""
    total_ms = sensor_readout_ms + pipeline_compute_ms + mqtt_network_ms
    return {
        "measured": measured,
        "source": "physical_photodiode_measurement" if measured else "analytical_budget_estimate",
        "note": "Physical verification requires optical LED/screen sensor setup with microsecond PTP sync.",
        "sensor_readout_ms": round(float(sensor_readout_ms), 2),
        "pipeline_compute_ms": round(float(pipeline_compute_ms), 2),
        "mqtt_network_ms": round(float(mqtt_network_ms), 2),
        "total_photon_to_mqtt_ms": round(float(total_ms), 2),
    }


def verify_imx500_gating_state_machine(
    frame_size: tuple[int, int] = (640, 480),
    min_confidence: float = 0.55,
    min_box_ratio: float = 0.06,
    min_dwell_seconds: float = 0.5,
    hold_seconds: float = 1.2,
    max_search_seconds: float = 2.5,
) -> dict:
    """Verify IMX500 temporal gating state-machine suppression during motion and dwell-based recovery."""
    gating = IMX500GatingController(
        frame_size=frame_size,
        min_confidence=min_confidence,
        min_box_ratio=min_box_ratio,
        min_dwell_seconds=min_dwell_seconds,
        hold_seconds=hold_seconds,
        npu_active=True,
    )

    valid_person_metadata = {
        "npu_active": True,
        "post_process_results": [
            {
                "category": "person",
                "confidence": 0.88,
                "box": [150, 100, 200, 250],
            }
        ],
    }

    # Step 1: Engage target first by advancing in small continuous steps (<= hold_seconds)
    step_dt = 0.05  # 20 Hz frame cadence
    t = 0.0
    d_engaged = gating.evaluate(valid_person_metadata, now=t)
    while not d_engaged.is_active and t <= (min_dwell_seconds + 1.0):
        t += step_dt
        d_engaged = gating.evaluate(valid_person_metadata, now=t)

    if not d_engaged.is_active:
        raise RuntimeError(f"Gating failed to engage target after dwell time: {d_engaged.reason}")

    # Step 2: Trigger robot motion
    t += 0.1
    gating.set_robot_moving(True, now=t)
    d_suppressed = gating.evaluate(valid_person_metadata, now=t)
    suppression_verified = (
        d_suppressed.is_active is False
        and d_suppressed.reason == "suppressed_by_robot_movement"
    )

    # Step 3: Robot stops, measure resume latency until target is engaged again
    t_stop = t + 0.5
    gating.set_robot_moving(False, now=t_stop)

    resume_latency: Optional[float] = None
    curr_t = t_stop
    search_steps = int(max_search_seconds / step_dt)
    for _ in range(search_steps):
        curr_t += step_dt
        dec = gating.evaluate(valid_person_metadata, now=curr_t)
        if dec.is_active:
            resume_latency = round(curr_t - t_stop, 3)
            break

    return {
        "suppression_verified": suppression_verified,
        "suppression_reason": d_suppressed.reason,
        "stop_signal_timestamp": t_stop,
        "resume_latency_s": resume_latency,
        "resume_status": "resumed" if resume_latency is not None else "resume_failed",
        "min_dwell_threshold_s": min_dwell_seconds,
        "hold_seconds": hold_seconds,
        "max_search_seconds": max_search_seconds,
    }


def main():
    parser = argparse.ArgumentParser(description="ADAM Tier-3 Optical & IMX500 Gating Verification")
    parser.add_argument("--out", type=str, default="benchmark_t3_report.json", help="Report output path")
    args = parser.parse_args()

    print("===========================================================")
    print(" ADAM ROBOT TIER-3 BENCHMARK: OPTICAL & GATING VERIFICATION")
    print("===========================================================")

    gating_report = verify_imx500_gating_state_machine()
    print(f"IMX500 Motion Suppression Verified: {gating_report['suppression_verified']}")
    print(f"Motion Suppression Reason: {gating_report['suppression_reason']}")
    print(f"Target Resume Latency: {gating_report['resume_latency_s']}s (Status: {gating_report['resume_status']})")

    optical_budget = format_photon_to_mqtt_timing_budget(measured=False)
    print(f"\nOptical Timing Budget (Analytical):")
    print(f"  - Sensor Readout: {optical_budget['sensor_readout_ms']} ms")
    print(f"  - Vision Pipeline: {optical_budget['pipeline_compute_ms']} ms")
    print(f"  - MQTT Network Dispatch: {optical_budget['mqtt_network_ms']} ms")
    print(f"  - Total Photon-to-MQTT: {optical_budget['total_photon_to_mqtt_ms']} ms")
    print(f"  - Measured Flag: {optical_budget['measured']} ({optical_budget['note']})")

    combined = {
        "hardware_gating_state_machine": gating_report,
        "optical_timing_budget": optical_budget,
    }
    Path(args.out).write_text(json.dumps(combined, indent=2), encoding="utf-8")
    print(f"\nReport written to: {args.out}\n")


if __name__ == "__main__":
    main()
