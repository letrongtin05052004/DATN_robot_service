"""Thread-safe StateStore with per-source STALE tracking and Spec §5.3 telemetry frames."""

from __future__ import annotations

from datetime import datetime
import math
import threading
import time
from typing import Any, Callable
from zoneinfo import ZoneInfo

from .config import DEFAULT_STALE_THRESHOLDS_S, DEFAULT_WARN_THRESHOLDS_S

TZ_VN = ZoneInfo("Asia/Ho_Chi_Minh")


def _finite(v: Any, default: float = 0.0) -> float:
    try:
        fv = float(v)
        return fv if math.isfinite(fv) else default
    except Exception:
        return default


def _sanitize(obj: Any) -> Any:
    """Recursively replace NaN/Inf floats with 0.0 so JSON serialization never fails."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else 0.0
    if isinstance(obj, dict):
        return {k: _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize(v) for v in obj]
    return obj


class StateStore:
    """Holds latest robot telemetry snapshot and evaluates per-source STALE status."""

    def __init__(
        self,
        stale_thresholds_s: dict[str, float] | None = None,
        warn_thresholds_s: dict[str, float] | None = None,
        clock: Callable[[], float] = time.monotonic,
        empty_defaults: bool = False,
    ) -> None:
        self.stale_thresholds_s = dict(stale_thresholds_s or DEFAULT_STALE_THRESHOLDS_S)
        self.warn_thresholds_s = dict(warn_thresholds_s or DEFAULT_WARN_THRESHOLDS_S)
        self._clock = clock
        self._lock = threading.RLock()
        self._last_rx: dict[str, float] = {}
        self._battery_lwt_offline: bool = False
        self._heal_lwt_offline: bool = False
        self._heal_last_boot_id: str | None = None
        self._heal_last_seq: int = -1
        self.heal: dict[str, Any] = {
            "mode": "unknown",
            "heal_state": "UNKNOWN",
            "recovery_epoch": "",
            "estop_origin": None,
            "manual_estop": False,
            "interlocks": [],
            "flags": {},
            "store_error": None,
            "breakers": {},
            "probation": None,
            "ts_wall": None,
        }

        if empty_defaults:
            # R3: In live read-only mode, never fabricate fake sensor/cost numbers
            self.pose: dict[str, Any] = {"x": None, "y": None, "yaw": None, "frame": "map", "cov_xy": None, "src": "unknown"}
            self.vel: dict[str, Any] = {"v_cmd": None, "w_cmd": None, "v_meas": None, "w_meas": None, "v_l_mmps": None, "v_r_mmps": None}
            self.scan: dict[str, Any] = {"angle_min": -3.1416, "inc": 0.0349, "r_cm": [0] * 180, "front_min_m": None}
            self.collision: dict[str, Any] = {"state": "unknown"}
            self.battery: dict[str, Any] = {"v": None, "pct": None, "charging": None, "percent_state": "unknown", "warning": 0, "charging_source": "none", "charging_basis": None}
            self.nav: dict[str, Any] = {"state": "UNKNOWN", "stack_state": "stopped", "stack_error": "", "goal": None, "remaining_m": None, "traveled_m": None, "elapsed_s": None, "recoveries": 0, "path": []}
            self.health: dict[str, dict[str, Any]] = {
                "esp32": {"t_rate_hz": None, "odom_hz": None, "esp_state": "unknown", "esp_fault": None, "t_seq_drops": None, "tx_dropped": None, "imu_yaw_deg": None, "imu_valid": None},
                "pi5": {"cpu_pct": None, "temp_c": None},
                "ros": {"tf_age_ms": None, "ctrl_hz": None, "nav2_active": None},
                "mqtt": {"connected": False, "msg_s": 0},
                "ai": {"qwen_p50_ms": None, "deepseek_p50_ms": None},
                "tablet": {"clients": None},
            }
            self.vision: dict[str, Any] = {"persons": [], "faces": [], "fps": None, "frame_ts": "", "face_orient_enabled": False}
            self.audio: dict[str, Any] = {"mic": None, "speaker": None, "volume": None, "vad_threshold_dbfs": None, "vad_state": "unknown", "mic_level": None, "spk_level": None, "mic_dbfs": None, "floor_dbfs": None}
            self.cost: dict[str, Any] = {"today_usd": None, "cap_usd": None, "pct": None, "locked": None, "mode": "unknown"}
        else:
            self.pose = {"x": 0.80, "y": 2.50, "yaw": 0.0, "frame": "map", "cov_xy": 0.028, "src": "amcl"}
            self.vel = {"v_cmd": 0.0, "w_cmd": 0.0, "v_meas": 0.0, "w_meas": 0.0, "v_l_mmps": 0, "v_r_mmps": 0}
            self.scan = {"angle_min": -3.1416, "inc": 0.0349, "r_cm": [300] * 180, "front_min_m": 2.5}
            self.collision = {"state": "none"}
            self.battery = {"v": 23.25, "pct": 78, "charging": True, "percent_state": "charging", "warning": 0, "charging_source": "heuristic", "charging_basis": "step"}
            self.nav = {"state": "IDLE", "stack_state": "stopped", "stack_error": "", "goal": None, "remaining_m": 0.0, "traveled_m": 0.0, "elapsed_s": 0.0, "recoveries": 0, "path": []}
            self.health = {
                "esp32": {"t_rate_hz": 50.0, "odom_hz": 50.0, "esp_state": "OK", "esp_fault": 0, "t_seq_drops": 0, "tx_dropped": 0, "imu_yaw_deg": 0.0, "imu_valid": True},
                "pi5": {"cpu_pct": 40, "temp_c": 60.5},
                "ros": {"tf_age_ms": 35, "ctrl_hz": 20.0, "nav2_active": True},
                "mqtt": {"connected": True, "msg_s": 88},
                "ai": {"qwen_p50_ms": 890, "deepseek_p50_ms": 1310},
                "tablet": {"clients": 1},
            }
            self.vision = {"persons": [], "faces": [], "fps": 14.8, "frame_ts": "", "face_orient_enabled": False}
            self.audio = {"mic": True, "speaker": True, "volume": 70, "vad_threshold_dbfs": -38, "vad_state": "listening", "mic_level": 0.08, "spk_level": 0.0}
            self.cost = {"today_usd": 0.0421, "cap_usd": 0.045, "pct": 0.94, "locked": False, "mode": "local_first"}
        self._last_sent_path_key: tuple | None = None

    def update_section(self, section: str, values: dict[str, Any], subsection: str | None = None) -> None:
        """Thread-safe atomic update of a state section."""
        with self._lock:
            target = getattr(self, section)
            if subsection is not None:
                target = target[subsection]
            target.update(values)

    def mark_rx(self, source: str) -> None:
        with self._lock:
            self._last_rx[source] = self._clock()

    def mark_rx_at(self, source: str, mono_ts: float) -> None:
        """Record an explicit monotonic timestamp (e.g. derived from ROS header.stamp)."""
        with self._lock:
            self._last_rx[source] = float(mono_ts)

    def set_battery_lwt_offline(self, offline: bool) -> None:
        with self._lock:
            self._battery_lwt_offline = bool(offline)

    def set_heal_lwt_offline(self, offline: bool) -> None:
        with self._lock:
            self._heal_lwt_offline = bool(offline)

    def update_heal_snapshot(self, data: dict[str, Any], *, retained: bool = False) -> bool:
        """Update heal state using monotonic RX freshness + increasing seq (never Pi wall clock)."""
        boot_id = str(data.get("boot_id", ""))
        try:
            seq = int(data.get("seq", -1))
        except Exception:
            seq = -1
        with self._lock:
            if retained:
                # Initial retained message is display-only and stays STALE until a live packet arrives
                if self._last_rx.get("heal") is None:
                    self.heal.update({k: data[k] for k in self.heal if k in data})
                return False
            if boot_id and boot_id != self._heal_last_boot_id:
                self._heal_last_boot_id = boot_id
                self._heal_last_seq = -1
            if seq <= self._heal_last_seq:
                return False
            self._heal_last_seq = seq
            self.heal.update({k: data[k] for k in self.heal if k in data})
            self._last_rx["heal"] = self._clock()
            return True

    def source_age_s(self, source: str) -> float | None:
        with self._lock:
            ts = self._last_rx.get(source)
        if ts is None:
            return None
        return max(0.0, self._clock() - ts)

    def source_age_ms(self, source: str) -> int | None:
        age = self.source_age_s(source)
        return None if age is None else int(round(age * 1000))

    def source_status(self, source: str) -> str:
        if source == "battery" and self._battery_lwt_offline:
            return "stale"
        if source == "heal" and self._heal_lwt_offline:
            return "stale"
        # Spec §4.7: AMCL is event-driven — only STALE when > 5s WHILE moving
        if source == "amcl":
            moving = abs(_finite(self.vel.get("v_meas", 0.0))) > 0.02 or abs(_finite(self.vel.get("w_meas", 0.0))) > 0.05
            if not moving:
                return "ok" if self.source_age_s("amcl") is not None else "warn"
        age = self.source_age_s(source)
        if age is None:
            return "stale"
        if age > self.stale_thresholds_s.get(source, 5.0):
            return "stale"
        if age > self.warn_thresholds_s.get(source, 2.0):
            return "warn"
        return "ok"

    def is_stale(self, source: str) -> bool:
        return self.source_status(source) == "stale"

    def build_telemetry_frame(self, seq: int, state_meta: dict[str, Any]) -> dict[str, Any]:
        """Build Spec §5.3 telemetry frame (sanitized, compact <= 3 KB)."""
        with self._lock:
            pose_age = self.source_age_ms("tf")
            scan_age = self.source_age_ms("scan")
            bat_age = self.source_age_ms("battery")
            vis_age = self.source_age_ms("vision")
            aud_age = self.source_age_ms("audio")

            bat_status = self.source_status("battery")
            esp_status = self.source_status("esp32")
            pi5_status = self.source_status("pi5")
            ros_status = "stale" if (self.is_stale("tf") or self.is_stale("scan")) else "ok"
            ai_status = self.source_status("ai")

            path = self.nav.get("path") or []
            if len(path) > 120:
                step = max(1, len(path) // 120)
                sampled = list(path[::step][:120])
                if sampled[-1] != path[-1]:
                    sampled.append(path[-1])
                path = sampled
            path_key = tuple((round(p[0], 2), round(p[1], 2)) for p in path)
            nav_out = {
                "state": self.nav["state"],
                "goal": self.nav["goal"],
                "remaining_m": round(_finite(self.nav["remaining_m"]), 3),
                "traveled_m": round(_finite(self.nav["traveled_m"]), 3),
                "elapsed_s": round(_finite(self.nav["elapsed_s"]), 1),
                "recoveries": int(self.nav["recoveries"]),
            }
            if path or path_key != self._last_sent_path_key:
                nav_out["path"] = [[round(_finite(p[0]), 2), round(_finite(p[1]), 2)] for p in path]
                self._last_sent_path_key = path_key

            r_cm = [int(max(0, min(800, round(_finite(v))))) for v in self.scan.get("r_cm", [])[:180]]
            if len(r_cm) < 180:
                r_cm.extend([0] * (180 - len(r_cm)))

            def _opt_round(val: Any, nd: int) -> float | None:
                if val is None:
                    return None
                return round(_finite(val), nd)

            def _opt_int(val: Any) -> int | None:
                if val is None:
                    return None
                return int(round(_finite(val)))

            frame = {
                "t": "telemetry",
                "seq": int(seq),
                "ts": datetime.now(TZ_VN).isoformat(timespec="milliseconds"),
                "state": state_meta,
                "pose": {
                    "x": _opt_round(self.pose["x"], 3),
                    "y": _opt_round(self.pose["y"], 3),
                    "yaw": _opt_round(self.pose["yaw"], 4),
                    "frame": self.pose.get("frame", "map"),
                    "cov_xy": _opt_round(self.pose.get("cov_xy"), 4),
                    "src": self.pose.get("src", "unknown"),
                    "age_ms": pose_age,
                },
                "vel": {
                    "v_cmd": _opt_round(self.vel["v_cmd"], 3),
                    "w_cmd": _opt_round(self.vel["w_cmd"], 3),
                    "v_meas": _opt_round(self.vel["v_meas"], 3),
                    "w_meas": _opt_round(self.vel["w_meas"], 3),
                    "v_l_mmps": _opt_int(self.vel["v_l_mmps"]),
                    "v_r_mmps": _opt_int(self.vel["v_r_mmps"]),
                },
                "scan": {
                    "angle_min": -3.1416,
                    "inc": 0.0349,
                    "r_cm": r_cm,
                    "front_min_m": _opt_round(self.scan.get("front_min_m"), 2),
                    "age_ms": scan_age,
                },
                "collision": {
                    "state": self.collision.get("state", "unknown"),
                    "age_ms": scan_age,
                },
                "battery": {
                    "v": _opt_round(self.battery["v"], 2),
                    "pct": _opt_int(self.battery["pct"]),
                    "charging": self.battery["charging"],
                    "percent_state": self.battery.get("percent_state", "unknown"),
                    "status": "unknown" if self.battery["pct"] is None and bat_status == "ok" else bat_status,
                    "age_ms": bat_age,
                },
                "nav": nav_out,
                "health": {
                    "esp32": {**self.health["esp32"], "status": esp_status},
                    "pi5": {**self.health["pi5"], "status": pi5_status},
                    "ros": {
                        **self.health["ros"],
                        "tf_age_ms": pose_age,
                        "status": ros_status,
                    },
                    "mqtt": {**self.health["mqtt"], "status": "ok" if self.health["mqtt"].get("connected") else "stale"},
                    "ai": {**self.health["ai"], "status": ai_status},
                    "tablet": {**self.health["tablet"], "status": "ok" if (self.health["tablet"].get("clients") or 0) > 0 else "stale"},
                },
                "vision": {
                    "persons": self.vision.get("persons", []),
                    "faces": self.vision.get("faces", []),
                    "fps": _opt_round(self.vision.get("fps"), 1),
                    "frame_ts": self.vision.get("frame_ts", ""),
                    "face_orient_enabled": bool(self.vision.get("face_orient_enabled", False)),
                    "age_ms": vis_age,
                },
                "audio": {
                    **self.audio,
                    "age_ms": aud_age,
                },
                "cost": dict(self.cost),
                "heal": {
                    **self.heal,
                    "status": self.source_status("heal"),
                    "age_ms": self.source_age_ms("heal"),
                },
            }
            return _sanitize(frame)
