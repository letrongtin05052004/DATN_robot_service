from __future__ import annotations

import csv
import json
from pathlib import Path
import cv2
import numpy as np
import pytest

from benchmarks.run_cv_replay_benchmark import execute_cv_replay_benchmark


def _create_synthetic_test_video(file_path: Path, num_frames: int = 15, width: int = 320, height: int = 240, fps: float = 20.0):
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(file_path), fourcc, fps, (width, height))
    for i in range(num_frames):
        frame = np.full((height, width, 3), 120, dtype=np.uint8)
        cv2.rectangle(frame, (50 + (i % 20) * 2, 40), (120 + (i % 20) * 2, 160), (255, 255, 255), -1)
        writer.write(frame)
    writer.release()


def _create_synthetic_metadata_jsonl(file_path: Path, num_frames: int = 60, fps: float = 20.0):
    """Generate realistic IMX500 metadata JSONL exercising idle -> dwell -> active -> hold -> hold expiry (revert to idle)."""
    records = []
    base_time = 1000.0
    dt = 1.0 / fps

    for i in range(num_frames):
        t = base_time + (i * dt)
        # Frames 0-3: Initial idle (0.2s)
        # Frames 4-20: Person present (17 frames = 0.85s >= 0.5s dwell -> target_engaged, is_active=True)
        # Frames 21-44: Person absent (24 frames = 1.2s hold duration -> holding_target, is_active=True)
        # Frames 45-59: Person absent (hold expired after 1.2s -> reverts to idle, is_active=False)
        if 4 <= i <= 20:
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
    num_frames = 60
    video_path = tmp_path / "determ_test.mp4"
    meta_path = tmp_path / "determ_test.jsonl"

    _create_synthetic_test_video(video_path, num_frames=num_frames, fps=20.0)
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
    assert s1["active_frames"] > 0
    assert s1["idle_frames"] > 0

    # 2. Per-frame active/idle sequence must be 100% identical between both runs across all columns
    csv1 = list(csv.DictReader(open(out_dir_1 / "per_frame.csv", encoding="utf-8")))
    csv2 = list(csv.DictReader(open(out_dir_2 / "per_frame.csv", encoding="utf-8")))

    assert len(csv1) == num_frames
    assert len(csv2) == num_frames

    for f_idx in range(num_frames):
        assert csv1[f_idx]["is_active"] == csv2[f_idx]["is_active"]
        assert csv1[f_idx]["face_detected"] == csv2[f_idx]["face_detected"]
        assert csv1[f_idx]["frame_index"] == csv2[f_idx]["frame_index"]

    # 3. Explicitly prove that hold state expired and reverted back to idle
    # Frame 15: target_engaged (is_active == True)
    # Frame 30: in 1.2s hold window (is_active == True)
    # Frame 50: hold expired after 1.2s (is_active == False)
    assert csv1[15]["is_active"] == "True"
    assert csv1[30]["is_active"] == "True"
    assert csv1[50]["is_active"] == "False"


def test_cv_replay_benchmark_loop_without_limits_raises(tmp_path):
    video_path = tmp_path / "loop_limit_test.mp4"
    _create_synthetic_test_video(video_path, num_frames=10)

    # loop=True without duration_s or max_frames must raise ValueError
    with pytest.raises(ValueError, match="specify --duration or --max-frames"):
        execute_cv_replay_benchmark(
            video_path=video_path,
            loop=True,
            duration_s=None,
            max_frames=None,
            out_dir=tmp_path / "out",
        )


def test_cv_replay_benchmark_loop_with_metadata_strictly_monotonic(tmp_path):
    num_frames = 20
    video_path = tmp_path / "loop_mono_test.mp4"
    meta_path = tmp_path / "loop_mono_test.jsonl"

    _create_synthetic_test_video(video_path, num_frames=num_frames, fps=20.0)
    _create_synthetic_metadata_jsonl(meta_path, num_frames=num_frames, fps=20.0)

    out_dir = tmp_path / "loop_out"
    summary = execute_cv_replay_benchmark(
        video_path=video_path,
        metadata_path=meta_path,
        loop=True,
        max_frames=40,  # Exactly 2 full loops
        out_dir=out_dir,
    )

    assert summary["total_frames"] == 40
    assert summary["benchmark_context"]["total_loops"] == 1  # 0-indexed loop count for 2nd pass
    assert (out_dir / "summary.json").exists()


def test_cv_replay_benchmark_skips_null_timestamp_frame(tmp_path):
    num_frames = 10
    video_path = tmp_path / "null_ts_test.mp4"
    meta_path = tmp_path / "null_ts_test.jsonl"

    _create_synthetic_test_video(video_path, num_frames=num_frames, fps=20.0)

    # Write metadata where frame 3 has timestamp = None (sensor timestamp drop)
    with open(meta_path, "w", encoding="utf-8") as f:
        for idx in range(num_frames):
            ts = None if idx == 3 else round(idx * 0.05, 6)
            f.write(json.dumps({
                "frame_index": idx,
                "timestamp": ts,
                "npu_active": False,
                "raw_has_tensor": False,
                "post_process_results": [],
            }) + "\n")

    out_dir = tmp_path / "null_ts_out"
    summary = execute_cv_replay_benchmark(
        video_path=video_path,
        metadata_path=meta_path,
        out_dir=out_dir,
    )

    # Exactly 9 frames processed (frame 3 was skipped)
    assert summary["total_frames"] == 9
    assert summary["benchmark_context"]["skipped_null_timestamp_frames"] == 1
