"""High-resolution Microsecond Telemetry and Hardware Instrumentation for ADAM Robot.

Provides zero-overhead time profiling (perf_counter_ns), per-stage breakdown,
statistical percentiles (P50, P90, P95, P99), Jitter analysis, and Raspberry Pi 5
hardware telemetry (CPU per-core, process RSS, SoC temperature, and throttling flags).
"""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import subprocess
import threading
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
    """Microsecond latency breakdown for a single vision processing step.

    Stages that did not run (e.g. idle frame, or FER skipped) are None,
    preventing 0.0 values from skewing percentiles and median calculations.
    """

    t_gating_us: Optional[float] = None
    t_landmark_us: Optional[float] = None
    t_identity_us: Optional[float] = None
    t_fer_us: Optional[float] = None
    t_fusion_us: Optional[float] = None
    t_gaze_us: Optional[float] = None
    t_gesture_us: Optional[float] = None
    t_mqtt_us: Optional[float] = None
    t_unaccounted_us: Optional[float] = None
    t_total_us: float = 0.0
    frame_index: int = 0
    is_active: bool = False
    face_detected: bool = False
    timestamp_ns: int = 0
    frame_duration_s: float = 0.0

    @property
    def t_sface_us(self) -> Optional[float]:
        """Backwards compatibility alias for t_identity_us."""
        return self.t_identity_us


def _compute_distribution_stats(values: Sequence[float]) -> dict:
    """Compute count, mean, median, percentiles and jitter metrics for non-None values."""
    valid_vals = [v for v in values if v is not None and not np.isnan(v)]
    if not valid_vals:
        return {
            "samples_ran": 0,
            "count": 0,
            "mean_us": None,
            "median_p50_us": None,
            "p90_us": None,
            "p95_us": None,
            "p99_us": None,
            "min_us": None,
            "max_us": None,
            "std_jitter_us": None,
            "tail_jitter_us": None,
        }

    arr = np.asarray(valid_vals, dtype=np.float64)
    p50 = float(np.percentile(arr, 50))
    p90 = float(np.percentile(arr, 90))
    p95 = float(np.percentile(arr, 95))
    p99 = float(np.percentile(arr, 99))
    mean = float(np.mean(arr))
    std = float(np.std(arr))
    min_val = float(np.min(arr))
    max_val = float(np.max(arr))

    return {
        "samples_ran": int(len(arr)),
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


def get_hardware_telemetry(prime_only: bool = False) -> dict:
    """Query Pi 5 / Linux hardware metrics (CPU, RSS, Temp, Throttle status)."""
    # System & Process CPU
    cpu_percent = 0.0
    cpu_process = 0.0
    cpu_per_core: list[float] = []

    if _HAS_PSUTIL and psutil is not None:
        try:
            cpu_percent = float(psutil.cpu_percent(interval=None))
            proc = psutil.Process()
            cpu_process = float(proc.cpu_percent(interval=None))
            cpu_per_core = [float(v) for v in psutil.cpu_percent(interval=None, percpu=True)]
            rss_mb = round(proc.memory_info().rss / (1024.0 * 1024.0), 2)
        except Exception:
            rss_mb = _read_proc_rss_mb()
    else:
        rss_mb = _read_proc_rss_mb()

    if prime_only:
        return {}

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
                timeout=0.1,
            )
            if res.returncode == 0 and "temp=" in res.stdout:
                val = res.stdout.strip().replace("temp=", "").replace("'C", "")
                temp_c = round(float(val), 1)
        except Exception:
            temp_c = None

    # Throttling status (Raspberry Pi sysfs or vcgencmd)
    # Masking: bits 0-3 represent CURRENT active throttling (under-voltage, ARM freq capped, throttled, temp limit)
    throttled_hex: Optional[str] = None
    throttled_active_flags: dict[str, bool] = {}

    pi_throttle_sysfs = Path("/sys/devices/platform/soc/soc:firmware/get_throttled")
    raw_throttle_int: Optional[int] = None
    if pi_throttle_sysfs.exists():
        try:
            raw_throttle_int = int(pi_throttle_sysfs.read_text().strip(), 16)
        except Exception:
            pass

    if raw_throttle_int is None:
        try:
            res = subprocess.run(
                ["vcgencmd", "get_throttled"],
                capture_output=True,
                text=True,
                timeout=0.1,
            )
            if res.returncode == 0 and "throttled=" in res.stdout:
                val_str = res.stdout.strip().replace("throttled=", "")
                raw_throttle_int = int(val_str, 16)
        except Exception:
            pass

    if raw_throttle_int is not None:
        throttled_hex = hex(raw_throttle_int)
        throttled_active_flags = {
            "under_voltage_now": bool(raw_throttle_int & 0x1),
            "freq_capped_now": bool(raw_throttle_int & 0x2),
            "throttled_now": bool(raw_throttle_int & 0x4),
            "temp_limit_now": bool(raw_throttle_int & 0x8),
            "under_voltage_occurred": bool(raw_throttle_int & 0x10000),
            "freq_capped_occurred": bool(raw_throttle_int & 0x20000),
            "throttled_occurred": bool(raw_throttle_int & 0x40000),
            "temp_limit_occurred": bool(raw_throttle_int & 0x80000),
        }

    return {
        "timestamp": time.time(),
        "cpu_percent_total": cpu_percent,
        "cpu_percent_process": cpu_process,
        "cpu_percent_per_core": cpu_per_core,
        "ram_rss_mb": rss_mb,
        "temp_c": temp_c,
        "throttled_hex": throttled_hex,
        "throttled_flags": throttled_active_flags,
    }


class HardwareSamplerThread(threading.Thread):
    """Background asynchronous hardware sampler to avoid blocking the vision pipeline."""

    def __init__(self, interval_s: float = 1.0):
        super().__init__(daemon=True)
        self.interval_s = float(interval_s)
        self.running = threading.Event()
        self.samples: list[dict] = []
        self._lock = threading.Lock()

    def run(self):
        # Prime psutil once so the initial 0.0 is discarded
        get_hardware_telemetry(prime_only=True)
        self.running.set()
        while self.running.is_set():
            time.sleep(self.interval_s)
            if not self.running.is_set():
                break
            sample = get_hardware_telemetry()
            with self._lock:
                self.samples.append(sample)

    def stop(self) -> list[dict]:
        self.running.clear()
        with self._lock:
            return list(self.samples)


class VisionTelemetryRecorder:
    """Thread-safe, lightweight metrics recorder for microsecond pipeline profiling."""

    STAGE_NAMES = (
        "gating",
        "landmark",
        "identity",
        "fer",
        "fusion",
        "gaze",
        "gesture",
        "mqtt",
        "unaccounted",
    )

    def __init__(self):
        self.records: list[LatencyBreakdown] = []
        self.hardware_samples: list[dict] = []
        self._lock = threading.Lock()

    def record_step(self, breakdown: LatencyBreakdown) -> None:
        """Append a completed step timing record in a thread-safe manner."""
        with self._lock:
            self.records.append(breakdown)

    def record_hardware(self) -> dict:
        """Sample hardware resource usage synchronously (for unit tests / manual checks)."""
        sample = get_hardware_telemetry()
        with self._lock:
            self.hardware_samples.append(sample)
        return sample

    def attach_hardware_samples(self, samples: Sequence[dict]) -> None:
        """Attach samples collected from background HardwareSamplerThread."""
        with self._lock:
            self.hardware_samples.extend(samples)

    def get_summary(self) -> dict:
        """Compute aggregate benchmark metrics, separating active and idle frames."""
        with self._lock:
            records_snapshot = list(self.records)
            hw_snapshot = list(self.hardware_samples)

        total_frames = len(records_snapshot)
        active_records = [r for r in records_snapshot if r.is_active]
        idle_records = [r for r in records_snapshot if not r.is_active]

        active_frames = len(active_records)
        idle_frames = len(idle_records)
        face_count = sum(1 for r in records_snapshot if r.face_detected)

        stage_data: dict[str, list[float]] = {name: [] for name in self.STAGE_NAMES}

        frame_durations: list[float] = []
        total_active_us: list[float] = []
        total_idle_us: list[float] = []

        for r in records_snapshot:
            if r.t_gating_us is not None:
                stage_data["gating"].append(r.t_gating_us)
            if r.t_landmark_us is not None:
                stage_data["landmark"].append(r.t_landmark_us)
            if r.t_identity_us is not None:
                stage_data["identity"].append(r.t_identity_us)
            if r.t_fer_us is not None:
                stage_data["fer"].append(r.t_fer_us)
            if r.t_fusion_us is not None:
                stage_data["fusion"].append(r.t_fusion_us)
            if r.t_gaze_us is not None:
                stage_data["gaze"].append(r.t_gaze_us)
            if r.t_gesture_us is not None:
                stage_data["gesture"].append(r.t_gesture_us)
            if r.t_mqtt_us is not None:
                stage_data["mqtt"].append(r.t_mqtt_us)
            if r.t_unaccounted_us is not None:
                stage_data["unaccounted"].append(r.t_unaccounted_us)

            if r.is_active:
                total_active_us.append(r.t_total_us)
            else:
                total_idle_us.append(r.t_total_us)

            if r.frame_duration_s > 0:
                frame_durations.append(r.frame_duration_s)

        stages_summary = {
            name: _compute_distribution_stats(vals)
            for name, vals in stage_data.items()
        }
        stages_summary["total_active"] = _compute_distribution_stats(total_active_us)
        stages_summary["total_idle"] = _compute_distribution_stats(total_idle_us)
        # Compatibility field 'total' maps to total_active if available, else total_idle
        stages_summary["total"] = (
            stages_summary["total_active"] if total_active_us else stages_summary["total_idle"]
        )

        # FPS metrics
        if frame_durations:
            mean_duration = float(np.mean(frame_durations))
            mean_fps = round(1.0 / max(1e-6, mean_duration), 2)
            p99_duration = float(np.percentile(frame_durations, 99))
            fps_1_low = round(1.0 / max(1e-6, p99_duration), 2)

            if len(frame_durations) >= 1000:
                p999_duration = float(np.percentile(frame_durations, 99.9))
                fps_01_low = round(1.0 / max(1e-6, p999_duration), 2)
            else:
                fps_01_low = None
        else:
            mean_fps = 0.0
            fps_1_low = 0.0
            fps_01_low = None

        # Hardware summary
        hw_summary: dict = {}
        if hw_snapshot:
            cpus = [s["cpu_percent_total"] for s in hw_snapshot if s.get("cpu_percent_total") is not None]
            proc_cpus = [s["cpu_percent_process"] for s in hw_snapshot if s.get("cpu_percent_process") is not None]
            rams = [s["ram_rss_mb"] for s in hw_snapshot if s.get("ram_rss_mb") is not None]
            temps = [s["temp_c"] for s in hw_snapshot if s.get("temp_c") is not None]
            # Throttling events: check CURRENT active throttling (bits 0-3)
            throttled_now_events = sum(
                1 for s in hw_snapshot
                if s.get("throttled_flags", {}).get("throttled_now", False)
                or s.get("throttled_flags", {}).get("under_voltage_now", False)
                or s.get("throttled_flags", {}).get("freq_capped_now", False)
                or s.get("throttled_flags", {}).get("temp_limit_now", False)
            )
            hw_summary = {
                "samples_count": len(hw_snapshot),
                "cpu_system_mean_pct": round(float(np.mean(cpus)), 1) if cpus else 0.0,
                "cpu_system_max_pct": round(float(np.max(cpus)), 1) if cpus else 0.0,
                "cpu_process_mean_pct": round(float(np.mean(proc_cpus)), 1) if proc_cpus else 0.0,
                "cpu_process_max_pct": round(float(np.max(proc_cpus)), 1) if proc_cpus else 0.0,
                "ram_rss_mb_max": round(float(np.max(rams)), 1) if rams else 0.0,
                "temp_c_mean": round(float(np.mean(temps)), 1) if temps else None,
                "temp_c_max": round(float(np.max(temps)), 1) if temps else None,
                "active_throttling_events": throttled_now_events,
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

    def export_json(self, path: Path | str, extra_metadata: Optional[dict] = None) -> None:
        """Export benchmark summary as formatted JSON, merging optional extra metadata."""
        summary = self.get_summary()
        if extra_metadata:
            summary["benchmark_context"] = extra_metadata
        Path(path).write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    def export_csv(self, path: Path | str) -> None:
        """Export per-frame latency breakdown records to CSV."""
        with self._lock:
            records_snapshot = list(self.records)
        if not records_snapshot:
            return
        keys = list(asdict(records_snapshot[0]).keys())
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            for r in records_snapshot:
                writer.writerow(asdict(r))
