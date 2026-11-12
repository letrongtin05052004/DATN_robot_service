"""FrameSource abstraction for ADAM robot computer vision pipeline.

Provides a unified interface for live camera acquisition (Sony IMX500 / Picamera2 / OpenCV)
and deterministic video playback (ReplayFrameSource) for microsecond benchmark reproducibility.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
import json
import math
from pathlib import Path
import time
from typing import Optional, Sequence

import cv2
import numpy as np


class FrameSource(ABC):
    """Abstract base class for all frame acquisition sources."""

    def __init__(self, width: int = 640, height: int = 480):
        self.width = int(width)
        self.height = int(height)
        self.npu_active = False

    @abstractmethod
    def read_with_metadata(self) -> tuple[bool, Optional[np.ndarray], dict]:
        """Read next frame along with sensor/NPU metadata."""
        pass

    def read(self) -> tuple[bool, Optional[np.ndarray]]:
        """Convenience method returning (ok, frame) only."""
        ok, frame, _ = self.read_with_metadata()
        return ok, frame

    @abstractmethod
    def release(self) -> None:
        """Release underlying hardware and video decoder resources."""
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.release()


class ReplayFrameSource(FrameSource):
    """Deterministic frame source reading from a video file and optional metadata file."""

    def __init__(
        self,
        video_path: str | Path,
        metadata_path: Optional[str | Path] = None,
        realtime_mode: bool = False,
        loop: bool = False,
        target_fps: Optional[float] = None,
    ):
        self.video_path = Path(video_path)
        if not self.video_path.exists():
            raise FileNotFoundError(f"Video file not found: {self.video_path}")

        self.cap = cv2.VideoCapture(str(self.video_path))
        if not self.cap.isOpened():
            raise RuntimeError(f"Could not open video file: {self.video_path}")

        v_width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        v_height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        super().__init__(width=v_width or 640, height=v_height or 480)

        self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        detected_fps = float(self.cap.get(cv2.CAP_PROP_FPS))
        if target_fps is not None and target_fps > 0:
            self.fps = float(target_fps)
        elif detected_fps > 0 and math.isfinite(detected_fps):
            self.fps = detected_fps
        else:
            self.fps = 30.0

        self.frame_interval = 1.0 / max(1.0, self.fps)
        self.realtime_mode = bool(realtime_mode)
        self.loop = bool(loop)
        self.loop_count = 0
        self.current_frame_index = 0
        self._last_read_mono: Optional[float] = None

        # Load metadata if provided
        self.metadata_records: list[dict] = []
        if metadata_path is not None:
            m_path = Path(metadata_path)
            if m_path.exists():
                self._load_metadata(m_path)
                if self.total_frames > 0 and len(self.metadata_records) != self.total_frames:
                    if self.loop:
                        raise ValueError(
                            f"When loop=True, metadata record count ({len(self.metadata_records)}) "
                            f"must match video frame count ({self.total_frames}) exactly."
                        )
                    print(
                        f"[Vision Replay Warning] Metadata record count ({len(self.metadata_records)}) "
                        f"differs from video frame count ({self.total_frames})."
                    )

        # If metadata has detections or specified npu_active, mark npu_active
        if self.metadata_records:
            has_npu = any(
                r.get("npu_active", False)
                or (isinstance(r.get("post_process_results"), list) and len(r.get("post_process_results", [])) > 0)
                or r.get("cnn_kpi_ms") is not None
                for r in self.metadata_records
            )
            self.npu_active = has_npu
        else:
            self.npu_active = False

    def _load_metadata(self, path: Path) -> None:
        raw_text = path.read_text(encoding="utf-8").strip()
        if not raw_text:
            return
        if raw_text.startswith("["):
            try:
                data = json.loads(raw_text)
                if isinstance(data, list):
                    self.metadata_records = [d for d in data if isinstance(d, dict)]
            except Exception:
                pass
        else:
            records = []
            for line in raw_text.splitlines():
                line = line.strip()
                if line:
                    try:
                        record = json.loads(line)
                        if isinstance(record, dict):
                            records.append(record)
                    except Exception:
                        continue
            self.metadata_records = records

    def read_with_metadata(self) -> tuple[bool, Optional[np.ndarray], dict]:
        if self.cap is None or not self.cap.isOpened():
            return False, None, {"npu_active": self.npu_active, "post_process_results": [], "frame_index": -1}

        # Real-time throttling if requested
        if self.realtime_mode:
            now = time.monotonic()
            if self._last_read_mono is not None:
                elapsed = now - self._last_read_mono
                time_to_wait = self.frame_interval - elapsed
                if time_to_wait > 0.001:
                    time.sleep(time_to_wait)
            self._last_read_mono = time.monotonic()

        ok, frame = self.cap.read()
        if not ok or frame is None:
            if self.loop and self.total_frames > 0:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                self.current_frame_index = 0
                self.loop_count += 1
                ok, frame = self.cap.read()
                if not ok or frame is None:
                    return False, None, {"npu_active": self.npu_active, "post_process_results": [], "frame_index": -1, "loop_count": self.loop_count}
            else:
                return False, None, {"npu_active": self.npu_active, "post_process_results": [], "frame_index": -1, "loop_count": self.loop_count}

        frame_idx = self.current_frame_index
        self.current_frame_index += 1

        # Match with metadata record
        meta_dict: dict = {}
        if self.metadata_records and frame_idx < len(self.metadata_records):
            meta_dict = dict(self.metadata_records[frame_idx])
        elif self.metadata_records and self.loop:
            wrapped_idx = frame_idx % len(self.metadata_records)
            meta_dict = dict(self.metadata_records[wrapped_idx])

        # Ensure required keys exist
        meta_dict.setdefault("npu_active", self.npu_active)
        meta_dict.setdefault("post_process_results", [])
        meta_dict.setdefault("cnn_kpi_ms", None)
        # raw_has_tensor: take exact value from recorded metadata if present, else default False (do not assume True)
        if "raw_has_tensor" not in meta_dict:
            meta_dict["raw_has_tensor"] = False
        meta_dict["frame_index"] = frame_idx
        meta_dict["loop_count"] = self.loop_count

        return True, frame, meta_dict

    def release(self) -> None:
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None


def __getattr__(name: str):
    if name == "LiveCameraSource":
        import emotion_detection
        return emotion_detection.PiCameraStream
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")

