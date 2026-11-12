"""Tool to record a standard reference video clip from Pi 5 Camera / IMX500.

Usage:
    python record_reference_video.py --output reference_interaction.mp4 --duration 60 --fps 30
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import cv2
import numpy as np

import emotion_detection as runtime


def record_reference_video(
    output_path: str | Path,
    duration_s: float = 60.0,
    fps: float = 30.0,
    width: int = 640,
    height: int = 480,
    record_metadata: bool = True,
    camera_stream=None,
):
    out_p = Path(output_path)
    meta_p = out_p.with_suffix(".jsonl") if record_metadata else None

    if camera_stream is not None:
        camera = camera_stream
    else:
        print(f"Initializing camera stream ({width}x{height} @ {fps} FPS)...")
        camera = runtime.PiCameraStream(width=width, height=height)

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(out_p), fourcc, fps, (width, height))

    meta_file = open(meta_p, "w", encoding="utf-8") if meta_p else None

    print(f"Recording reference video to {out_p} for {duration_s} seconds...")
    print("Please perform interactions: Neutral -> Smile -> Blink -> Gaze shift -> Leave frame.")

    start_time = time.monotonic()
    frame_count = 0
    null_timestamp_count = 0
    time_source: Optional[str] = None
    base_sensor_ts: Optional[float] = None
    try:
        while True:
            elapsed = time.monotonic() - start_time
            if elapsed >= duration_s:
                break

            ok, frame, metadata = camera.read_with_metadata()
            t_captured = time.time()
            if not ok or frame is None:
                continue

            writer.write(frame)
            frame_count += 1

            if meta_file is not None and isinstance(metadata, dict):
                # Lock onto a single uniform clock source for the entire recording session
                raw_sensor_ts = metadata.get("SensorTimestamp")
                if time_source is None:
                    if raw_sensor_ts is not None and isinstance(raw_sensor_ts, (int, float)):
                        time_source = "sensor"
                        base_sensor_ts = float(raw_sensor_ts)
                    else:
                        time_source = "wall"

                if time_source == "sensor":
                    if raw_sensor_ts is not None and isinstance(raw_sensor_ts, (int, float)) and base_sensor_ts is not None:
                        frame_ts = round((float(raw_sensor_ts) - base_sensor_ts) / 1e9, 6)
                    else:
                        frame_ts = None  # Strictly do not fall back to epoch; prevents mixing time bases
                        null_timestamp_count += 1
                else:
                    frame_ts = round(t_captured, 6)

                meta_record = {
                    "frame_index": frame_count - 1,
                    "timestamp": frame_ts,
                    "npu_active": metadata.get("npu_active", False),
                    "raw_has_tensor": metadata.get("raw_has_tensor", False),
                    "post_process_results": metadata.get("post_process_results", []),
                    "cnn_kpi_ms": metadata.get("cnn_kpi_ms"),
                }
                meta_file.write(json.dumps(meta_record) + "\n")

            if (frame_count % 30) == 0:
                print(f"Recorded {frame_count} frames ({elapsed:.1f}s / {duration_s}s)...")
    finally:
        camera.release()
        writer.release()
        if meta_file is not None:
            meta_file.close()

    print(f"Done! Recorded {frame_count} frames saved to {out_p}")
    if null_timestamp_count > 0:
        print(f"[WARN] Recorded {null_timestamp_count}/{frame_count} frames without sensor timestamp.")
    if meta_p and meta_p.exists():
        print(f"Metadata saved to {meta_p}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Record reference benchmark video from camera")
    parser.add_argument("--output", type=str, default="reference_interaction.mp4", help="Output video path")
    parser.add_argument("--duration", type=float, default=60.0, help="Recording duration in seconds")
    parser.add_argument("--fps", type=float, default=30.0, help="Target FPS")
    args = parser.parse_args()

    record_reference_video(output_path=args.output, duration_s=args.duration, fps=args.fps)
