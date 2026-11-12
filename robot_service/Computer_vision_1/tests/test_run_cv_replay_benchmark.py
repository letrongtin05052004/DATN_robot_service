from __future__ import annotations

import json
from pathlib import Path
import cv2
import numpy as np
import pytest

from benchmarks.run_cv_replay_benchmark import execute_cv_replay_benchmark


def _create_synthetic_test_video(file_path: Path, num_frames: int = 15, width: int = 320, height: int = 240):
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(file_path), fourcc, 30.0, (width, height))
    for i in range(num_frames):
        # Background
        frame = np.full((height, width, 3), 120, dtype=np.uint8)
        # Draw moving face-like rectangle
        cv2.rectangle(frame, (50 + i * 5, 40), (120 + i * 5, 160), (255, 255, 255), -1)
        writer.write(frame)
    writer.release()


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


def test_cv_replay_benchmark_determinism(tmp_path):
    video_path = tmp_path / "determ_test.mp4"
    _create_synthetic_test_video(video_path, num_frames=8)

    out_dir_1 = tmp_path / "run1"
    out_dir_2 = tmp_path / "run2"

    s1 = execute_cv_replay_benchmark(
        video_path=video_path,
        scenario="vision_only",
        max_frames=8,
        realtime_mode=False,
        loop=False,
        out_dir=out_dir_1,
    )

    s2 = execute_cv_replay_benchmark(
        video_path=video_path,
        scenario="vision_only",
        max_frames=8,
        realtime_mode=False,
        loop=False,
        out_dir=out_dir_2,
    )

    # Both runs on the exact same video must produce identical active/idle frame counts
    assert s1["active_frames"] == s2["active_frames"]
    assert s1["idle_frames"] == s2["idle_frames"]
    assert s1["faces_detected"] == s2["faces_detected"]
