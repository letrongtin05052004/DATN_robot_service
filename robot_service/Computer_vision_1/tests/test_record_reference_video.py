from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import pytest

from benchmarks.record_reference_video import record_reference_video


class _FakeCameraStream:
    """Mock camera simulating a hardware sensor with intermittent metadata."""

    def __init__(self, frames_metadata: list[dict]):
        self.frames_metadata = frames_metadata
        self.idx = 0
        self.width = 320
        self.height = 240

    def read_with_metadata(self):
        if self.idx >= len(self.frames_metadata):
            return False, None, {}
        meta = self.frames_metadata[self.idx]
        self.idx += 1
        frame = np.full((self.height, self.width, 3), 100, dtype=np.uint8)
        return True, frame, meta

    def release(self):
        pass


def test_record_reference_video_sensor_clock_locks_and_never_falls_back_to_epoch(tmp_path):
    # Frame 0: has SensorTimestamp
    # Frame 1: missing SensorTimestamp (e.g. exception in get_metadata)
    # Frame 2: has SensorTimestamp
    fake_meta = [
        {"SensorTimestamp": 100_000_000_000, "npu_active": True, "raw_has_tensor": True},
        {"npu_active": True, "raw_has_tensor": False},  # Missing SensorTimestamp
        {"SensorTimestamp": 100_033_333_333, "npu_active": True, "raw_has_tensor": True},
    ]

    fake_cam = _FakeCameraStream(fake_meta)
    out_video = tmp_path / "test_rec.mp4"

    record_reference_video(
        output_path=out_video,
        duration_s=1.0,
        fps=20.0,
        width=320,
        height=240,
        record_metadata=True,
        camera_stream=fake_cam,
    )

    meta_file = out_video.with_suffix(".jsonl")
    assert meta_file.exists()

    records = [json.loads(line) for line in meta_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(records) == 3

    # Frame 0: relative to base_sensor_ts (100s - 100s = 0.0)
    assert records[0]["timestamp"] == 0.0

    # Frame 1: SensorTimestamp missing -> must be None, NOT epoch ~1.7e9!
    assert records[1]["timestamp"] is None

    # Frame 2: relative to base_sensor_ts (100.033333 - 100.0 = 0.033333)
    assert records[2]["timestamp"] == pytest.approx(0.033333, abs=0.001)

    # Strictly assert NO timestamp ever jumps to epoch time (>= 1e6)
    for rec in records:
        if rec["timestamp"] is not None:
            assert rec["timestamp"] < 1000.0, f"Timestamp {rec['timestamp']} fell back to epoch time!"
