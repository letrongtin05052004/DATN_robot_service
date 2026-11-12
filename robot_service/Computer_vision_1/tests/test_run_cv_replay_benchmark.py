from __future__ import annotations

import csv
import json
from pathlib import Path
import cv2
import numpy as np
import pytest

from benchmarks.run_cv_replay_benchmark import execute_cv_replay_benchmark


def _create_synthetic_test_video(file_path: Path, num_frames: int = 15, width: int = 320, height: int = 240):
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(file_path), fourcc, 20.0, (width, height))
    for i in range(num_frames):
        frame = np.full((height, width, 3), 120, dtype=np.uint8)
        cv2.rectangle(frame, (50 + i * 2, 40), (120 + i * 2, 160), (255, 255, 255), -1)
        writer.write(frame)
    writer.release()


def _create_synthetic_metadata_jsonl(file_path: Path, num_frames: int = 25, fps: float = 20.0):
    """Generate realistic IMX500 metadata JSONL with person boxes to exercise dwell and hold states."""
    records = []
    base_time = 1000.0
    dt = 1.0 / fps

    for i in range(num_frames):
        t = base_time + (i * dt)
        # Frames 0-3: No person (idle)
        # Frames 4-16: Valid person box (triggers dwell -> engagement)
        # Frames 17-20: Person leaves (triggers hold)
        # Frames 21-24: Hold expires (reverts to idle)
        if 4 <= i <= 16:
            boxes = [
                {
                    "category": "person",
                    "confidence": 0.88,
                    "box": [50, 40, 100, 150],
                }
            ]
        else:
            boxes = []

        rec = {
            "frame_index": i,
            "timestamp": round(t, 4),
            "npu_active": True,
            "raw_has_tensor": True,
            "post_process_results": boxes,
        }
        records.append(rec)

    file_path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")


def test_execute_cv_replay_benchmark_runs_synthetic_video(tmp_path):
    video_path = tmp_path / "bench_test.mp4"
    _create_synthetic_test_video(video_path, num_frames=10)

    out_dir = tmp_path / "results"
    out_dir.mkdir(parents=True, exist_ok=True)

    summary = execute_cv_replay_benchmark(
        video_path=video_path,
        metadata_path=None,
        scenario="vision_only",
        duration_s=5.0,
        max_frames=10,
        realtime_mode=False,
        loop=False,
        out_dir=out_dir,
    )

    assert summary["total_frames"] == 10
    assert "mean_fps" in summary
    assert "stages" in summary
    assert "total" in summary["stages"]
    assert summary["stages"]["total"]["count"] == 10

    # Verify exported files exist
    assert (out_dir / "summary.json").exists()
    assert (out_dir / "per_frame.csv").exists()

    data = json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))
    assert data["total_frames"] == 10
    assert data["benchmark_context"]["loop_mode"] is False


def test_cv_replay_benchmark_determinism_with_metadata(tmp_path):
    num_frames = 25
    video_path = tmp_path / "determ_test.mp4"
    meta_path = tmp_path / "determ_test.jsonl"

    _create_synthetic_test_video(video_path, num_frames=num_frames)
    _create_synthetic_metadata_jsonl(meta_path, num_frames=num_frames, fps=20.0)

    out_dir_1 = tmp_path / "run1"
    out_dir_2 = tmp_path / "run2"

    s1 = execute_cv_replay_benchmark(
        video_path=video_path,
        metadata_path=meta_path,
        scenario="vision_only",
        max_frames=num_frames,
        realtime_mode=False,
        loop=False,
        out_dir=out_dir_1,
    )

    s2 = execute_cv_replay_benchmark(
        video_path=video_path,
        metadata_path=meta_path,
        scenario="vision_only",
        max_frames=num_frames,
        realtime_mode=False,
        loop=False,
        out_dir=out_dir_2,
    )

    # 1. Summary counts must match exactly
    assert s1["total_frames"] == num_frames
    assert s2["total_frames"] == num_frames
    assert s1["active_frames"] == s2["active_frames"]
    assert s1["idle_frames"] == s2["idle_frames"]
    # Must have exercised BOTH idle and active frames via dwell/hold
    assert s1["active_frames"] > 0
    assert s1["idle_frames"] > 0

    # 2. Per-frame active/idle sequence must be 100% identical between both runs
    csv1 = list(csv.DictReader(open(out_dir_1 / "per_frame.csv", encoding="utf-8")))
    csv2 = list(csv.DictReader(open(out_dir_2 / "per_frame.csv", encoding="utf-8")))

    assert len(csv1) == num_frames
    assert len(csv2) == num_frames

    for f_idx in range(num_frames):
        assert csv1[f_idx]["is_active"] == csv2[f_idx]["is_active"], (
            f"Non-deterministic is_active state at frame {f_idx}"
        )
