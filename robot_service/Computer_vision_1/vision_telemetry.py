"""High-resolution Microsecond Telemetry and Hardware Instrumentation for ADAM Robot.

Provides zero-overhead time profiling (perf_counter_ns), per-stage breakdown,
statistical percentiles (P50, P90, P95, P99), Jitter analysis, and Raspberry Pi 5
hardware telemetry (CPU per-core, RAM RSS, SoC temperature, and throttling flags).
"""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import subprocess
import time
from typing import Optional, Sequence

import numpy as np

try:
    import psutil
    _HAS_PSUTIL = True
except ImportError:
    psutil = None
    _HAS_PSUTIL = False


@dataclass(frozen=True)
class LatencyBreakdown:
    """Microsecond latency breakdown for a single vision processing step."""

    t_gating_us: float = 0.0
    t_landmark_us: float = 0.0
    t_sface_us: float = 0.0
    t_fer_us: float = 0.0
    t_fusion_us: float = 0.0
    t_gaze_us: float = 0.0
    t_gesture_us: float = 0.0
    t_mqtt_us: float = 0.0
    t_total_us: float = 0.0
    frame_index: int = 0
    is_active: bool = False
    face_detected: bool = False
    timestamp_ns: int = 0
    frame_duration_s: float = 0.0


def _compute_distribution_stats(values: Sequence[float]) -> dict[str, float]:
    """Compute mean, median, percentiles and jitter metrics for an array of numbers."""
    if not len(values):
        return {
            "count": 0,
            "mean_us": 0.0,
            "median_p50_us": 0.0,
            "p90_us": 0.0,
            "p95_us": 0.0,
            "p99_us": 0.0,
            "min_us": 0.0,
            "max_us": 0.0,
            "std_jitter_us": 0.0,
            "tail_jitter_us": 0.0,
        }

    arr = np.asarray(values, dtype=np.float64)
    p50 = float(np.percentile(arr, 50))
    p90 = float(np.percentile(arr, 90))
    p95 = float(np.percentile(arr, 95))
    p99 = float(np.percentile(arr, 99))
    mean = float(np.mean(arr))
    std = float(np.std(arr))
    min_val = float(np.min(arr))
    max_val = float(np.max(arr))

    return {
        "count": int(len(arr)),
        "mean_us": round(mean, 2),
        "median_p50_us": round(p50, 2),
        "p90_us": round(p90, 2),
        "p95_us": round(p95, 2),
        "p99_us": round(p99, 2),
        "min_us": round(min_val, 2),
        "max_us": round(max_val, 2),
        "std_jitter_us": round(std, 2),
        "tail_jitter_us": round(max(0.0, p99 - p50), 2),
    }


def _read_proc_rss_mb() -> float:
    """Read VmRSS in MB from /proc/self/status on Linux."""
    try:
        status_file = Path("/proc/self/status")
        if status_file.exists():
            for line in status_file.read_text().splitlines():
                if line.startswith("VmRSS:"):
                    parts = line.split()
                    if len(parts) >= 2:
                        return round(float(parts[1]) / 1024.0, 2)
    except Exception:
        pass
    return 0.0


def get_hardware_telemetry() -> dict:
    """Query Pi 5 / Linux hardware metrics (CPU, RSS, Temp, Throttle status)."""
    # CPU and RSS
    if _HAS_PSUTIL and psutil is not None:
        try:
            cpu_percent = psutil.cpu_percent(interval=None)
            cpu_per_core = psutil.cpu_percent(interval=None, percpu=True)
            rss_mb = round(psutil.Process().memory_info().rss / (1024.0 * 1024.0), 2)
        except Exception:
            cpu_percent = 0.0
            cpu_per_core = []
            rss_mb = _read_proc_rss_mb()
    else:
        cpu_percent = 0.0
        cpu_per_core = []
        rss_mb = _read_proc_rss_mb()

    # Temperature (Linux sysfs or vcgencmd)
    temp_c: Optional[float] = None
    thermal_zone = Path("/sys/class/thermal/thermal_zone0/temp")
    if thermal_zone.exists():
        try:
            raw_temp = float(thermal_zone.read_text().strip())
            temp_c = round(raw_temp / 1000.0, 1)
        except Exception:
            pass

    if temp_c is None:
        try:
            res = subprocess.run(
                ["vcgencmd", "measure_temp"],
                capture_output=True,
                text=True,
                timeout=0.2,
            )
            if res.returncode == 0 and "temp=" in res.stdout:
                # e.g. temp=48.2'C
                val = res.stdout.strip().replace("temp=", "").replace("'C", "")
                temp_c = round(float(val), 1)
        except Exception:
            temp_c = None

    # Throttling status (Raspberry Pi vcgencmd)
    throttled_hex: Optional[str] = None
    try:
        res = subprocess.run(
            ["vcgencmd", "get_throttled"],
            capture_output=True,
            text=True,
            timeout=0.2,
        )
        if res.returncode == 0 and "throttled=" in res.stdout:
            throttled_hex = res.stdout.strip().replace("throttled=", "")
    except Exception:
        throttled_hex = None

    return {
        "timestamp": time.time(),
        "cpu_percent_total": cpu_percent,
        "cpu_percent_per_core": cpu_per_core,
        "ram_rss_mb": rss_mb,
        "temp_c": temp_c,
        "throttled_hex": throttled_hex,
    }


class VisionTelemetryRecorder:
    """Thread-safe, lightweight metrics recorder for microsecond pipeline profiling."""

    STAGE_NAMES = (
        "gating",
        "landmark",
        "sface",
        "fer",
        "fusion",
        "gaze",
        "gesture",
        "mqtt",
        "total",
    )

    def __init__(self):
        self.records: list[LatencyBreakdown] = []
        self.hardware_samples: list[dict] = []
        self._last_frame_timestamp_ns: Optional[int] = None

    def record_step(self, breakdown: LatencyBreakdown) -> None:
        """Append a completed step timing record."""
        self.records.append(breakdown)

    def record_hardware(self) -> dict:
        """Sample hardware resource usage and store it."""
        sample = get_hardware_telemetry()
        self.hardware_samples.append(sample)
        return sample

    def get_summary(self) -> dict:
        """Compute aggregate benchmark metrics and percentiles."""
        total_frames = len(self.records)
        active_frames = sum(1 for r in self.records if r.is_active)
        idle_frames = total_frames - active_frames
        face_count = sum(1 for r in self.records if r.face_detected)

        stage_data: dict[str, list[float]] = {name: [] for name in self.STAGE_NAMES}

        frame_durations: list[float] = []
        for r in self.records:
            stage_data["gating"].append(r.t_gating_us)
            stage_data["landmark"].append(r.t_landmark_us)
            stage_data["sface"].append(r.t_sface_us)
            stage_data["fer"].append(r.t_fer_us)
            stage_data["fusion"].append(r.t_fusion_us)
            stage_data["gaze"].append(r.t_gaze_us)
            stage_data["gesture"].append(r.t_gesture_us)
            stage_data["mqtt"].append(r.t_mqtt_us)
            stage_data["total"].append(r.t_total_us)

            if r.frame_duration_s > 0:
                frame_durations.append(r.frame_duration_s)

        stages_summary = {
            name: _compute_distribution_stats(vals)
            for name, vals in stage_data.items()
        }

        # FPS metrics
        if frame_durations:
            mean_duration = float(np.mean(frame_durations))
            mean_fps = round(1.0 / max(1e-6, mean_duration), 2)
            # 1% low FPS corresponds to 99th percentile frame time
            p99_duration = float(np.percentile(frame_durations, 99))
            fps_1_low = round(1.0 / max(1e-6, p99_duration), 2)
            # 0.1% low FPS corresponds to 99.9th percentile frame time
            p999_duration = float(np.percentile(frame_durations, 99.9))
            fps_01_low = round(1.0 / max(1e-6, p999_duration), 2)
        else:
            mean_fps = 0.0
            fps_1_low = 0.0
            fps_01_low = 0.0

        # Hardware summary
        hw_summary: dict = {}
        if self.hardware_samples:
            cpus = [s["cpu_percent_total"] for s in self.hardware_samples if s.get("cpu_percent_total") is not None]
            rams = [s["ram_rss_mb"] for s in self.hardware_samples if s.get("ram_rss_mb") is not None]
            temps = [s["temp_c"] for s in self.hardware_samples if s.get("temp_c") is not None]
            throttled_events = sum(
                1 for s in self.hardware_samples
                if s.get("throttled_hex") not in (None, "0x0", "0")
            )
            hw_summary = {
                "samples_count": len(self.hardware_samples),
                "cpu_mean_pct": round(float(np.mean(cpus)), 1) if cpus else 0.0,
                "cpu_max_pct": round(float(np.max(cpus)), 1) if cpus else 0.0,
                "ram_rss_mb_max": round(float(np.max(rams)), 1) if rams else 0.0,
                "temp_c_mean": round(float(np.mean(temps)), 1) if temps else None,
                "temp_c_max": round(float(np.max(temps)), 1) if temps else None,
                "throttled_events": throttled_events,
            }

        return {
            "total_frames": total_frames,
            "active_frames": active_frames,
            "idle_frames": idle_frames,
            "faces_detected": face_count,
            "mean_fps": mean_fps,
            "fps_1_percent_low": fps_1_low,
            "fps_0_1_percent_low": fps_01_low,
            "stages": stages_summary,
            "hardware": hw_summary,
        }

    def export_json(self, path: Path | str) -> None:
        """Export benchmark summary as formatted JSON."""
        summary = self.get_summary()
        Path(path).write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    def export_csv(self, path: Path | str) -> None:
        """Export per-frame latency breakdown records to CSV."""
        if not self.records:
            return
        keys = list(asdict(self.records[0]).keys())
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            for r in self.records:
                writer.writerow(asdict(r))
