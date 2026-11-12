from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import cv2
import pytest

from frame_source import FrameSource, ReplayFrameSource


def _create_synthetic_video(file_path: Path, num_frames: int = 10, width: int = 640, height: int = 480, fps: float = 30.0):
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(file_path), fourcc, fps, (width, height))
    for i in range(num_frames):
        # Draw a synthetic frame with changing brightness and a moving white rectangle
        frame = np.full((height, width, 3), fill_value=(i * 10) % 255, dtype=np.uint8)
        cv2.rectangle(frame, (i * 20, 100), (i * 20 + 80, 200), (255, 255, 255), -1)
        writer.write(frame)
    writer.release()


def test_frame_source_cannot_be_instantiated_directly():
    with pytest.raises(TypeError):
        FrameSource()  # Abstract class


def test_replay_frame_source_reads_synthetic_video(tmp_path):
    video_path = tmp_path / "test_synth.mp4"
    _create_synthetic_video(video_path, num_frames=5, width=320, height=240, fps=25.0)

    source = ReplayFrameSource(video_path=video_path, realtime_mode=False, loop=False)
    assert source.total_frames == 5
    assert source.width == 320
    assert source.height == 240
    assert not source.npu_active

    read_count = 0
    while True:
        ok, frame, metadata = source.read_with_metadata()
        if not ok:
            break
        read_count += 1
        assert frame is not None
        assert frame.shape == (240, 320, 3)
        assert metadata["frame_index"] == read_count - 1
        assert "post_process_results" in metadata

    assert read_count == 5
    source.release()


def test_replay_frame_source_with_metadata_jsonl(tmp_path):
    video_path = tmp_path / "test_meta.mp4"
    _create_synthetic_video(video_path, num_frames=3, width=320, height=240)

    meta_path = tmp_path / "test_meta.jsonl"
    meta_records = [
        {"post_process_results": [{"category": "person", "confidence": 0.88, "box": [10, 10, 50, 100]}], "cnn_kpi_ms": 12.5},
        {"post_process_results": [{"category": "person", "confidence": 0.92, "box": [15, 12, 52, 102]}], "cnn_kpi_ms": 11.8},
        {"post_process_results": [], "cnn_kpi_ms": 10.0},
    ]
    with open(meta_path, "w", encoding="utf-8") as f:
        for r in meta_records:
            f.write(json.dumps(r) + "\n")

    with ReplayFrameSource(video_path=video_path, metadata_path=meta_path, realtime_mode=False, loop=False) as src:
        assert src.npu_active is True
        ok1, f1, m1 = src.read_with_metadata()
        assert ok1 and len(m1["post_process_results"]) == 1
        assert m1["post_process_results"][0]["confidence"] == pytest.approx(0.88)
        assert m1["cnn_kpi_ms"] == pytest.approx(12.5)

        ok2, f2, m2 = src.read_with_metadata()
        assert ok2 and len(m2["post_process_results"]) == 1
        assert m2["post_process_results"][0]["confidence"] == pytest.approx(0.92)

        ok3, f3, m3 = src.read_with_metadata()
        assert ok3 and len(m3["post_process_results"]) == 0

        # EOF
        ok4, f4, m4 = src.read_with_metadata()
        assert not ok4
        assert f4 is None


def test_replay_frame_source_loop_mode(tmp_path):
    video_path = tmp_path / "test_loop.mp4"
    _create_synthetic_video(video_path, num_frames=3, width=160, height=120)

    with ReplayFrameSource(video_path=video_path, realtime_mode=False, loop=True) as src:
        frames_read = 0
        for _ in range(7):  # Reads beyond 3 frames, should loop seamlessly
            ok, frame, meta = src.read_with_metadata()
            assert ok
            assert frame is not None
            frames_read += 1
        assert frames_read == 7
