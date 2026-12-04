"""Pure IO-free Tier-1 Self-Healing primitives for Pi 5 (`adam_spine`).

Phase P0 scope:
- EstopOriginTracker: metadata-only origin tracking (`human_dash`, `human_tablet`,
  `human_legacy`) with strict <= 1.0 s relabel window and orphan rejection.
- PowerMonitor: debounces Pi undervoltage (>= 1.0 s) and battery low (>= 3.0 s
  or warning == 2 when not charging) for shadow telemetry & P1+ classification.
- HEAL / HEAL_ACK CSV-prefixed TCP line formatters and P0 payload builder.

Phase P1 scope:
- Task 1a: FaultClassifier (all 11 ESP32 codes + modifiers), BreakerBank (sliding
  window, backward-clock safe, no auto half-open), BreakerStore (atomic JSON + .corrupt).
- Task 1b: SettleVerifier (Probation >= 5s motion & >= 0.30m or >= 30 deg),
  CmdIdCache (64-entry ring buffer), LidarRecoveryLadder + USB by-path distinct guard.
- Task 1c: PiHealFSM (8-precondition try_clear, epoch mint/compare, RECOVER_*,
  ACK_AND_RESUME, RESET_ESTOP split, PI_STANDALONE_RELEASE, LEASE_MIRROR persist).
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import time
import uuid
from typing import Any, Callable

SYSTEM_BOOT_ID_PATH = "/proc/sys/kernel/random/boot_id"
ALLOWED_ESTOP_ORIGINS: frozenset[str] = frozenset({"human_dash", "human_tablet", "human_legacy"})

ESP_FAULT_KEYS: dict[int, str] = {
    0: "esp:NONE",
    1: "esp:WATCHDOG",
    2: "esp:DEADLINE",
    3: "esp:STALL1",
    4: "esp:STALL2",
    5: "esp:POLARITY",
    6: "esp:DIVERGENCE",
    7: "esp:TIMING",
    8: "esp:CONFIG",
    9: "esp:TIMER",
    10: "esp:BOTH_PULSES_LOST",
    11: "esp:VEL_REVERSAL",
}

ESP_FAULT_CLASS_MAP: dict[int, str] = {
    0: "NONE",
    1: "SOFT",       # D2_WATCHDOG
    2: "SOFT",       # D2_DEADLINE
    3: "AMBIGUOUS",  # D2_STALL1
    4: "AMBIGUOUS",  # D2_STALL2
    5: "HARD",       # D2_POLARITY
    6: "AMBIGUOUS",  # D2_DIVERGENCE
    7: "SOFT",       # D2_TIMING
    8: "SW_DEFECT",  # D2_CONFIG
    9: "HARD",       # D2_TIMER
    10: "HARD",      # D2_BOTH_PULSES_LOST
    11: "AMBIGUOUS", # D2_VEL_REVERSAL
}

_BACKOFF_SCHEDULE_S: tuple[float, ...] = (2.0, 5.0, 15.0)


def read_system_boot_id(path: str = SYSTEM_BOOT_ID_PATH) -> str:
    """Return 8 hex chars of Linux kernel boot_id (persists across process restarts, changes on Pi reboot)."""
    try:
        raw = Path(path).read_text(encoding="utf-8").strip().replace("-", "")
        if len(raw) >= 8:
            int(raw[:8], 16)
            return raw[:8].lower()
    except Exception:
        pass
    return uuid.uuid4().hex[:8]


class EstopOriginTracker:
    """Tracks manual E-STOP origin metadata without ever latching on orphan origin lines."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        relabel_window_s: float = 1.0,
    ) -> None:
        self._clock = clock
        self._relabel_window_s = float(relabel_window_s)
        self._latched: bool = False
        self._origin: str | None = None
        self._latched_at: float | None = None

    @property
    def latched(self) -> bool:
        return self._latched

    @property
    def origin(self) -> str | None:
        return self._origin

    def on_estop(self, origin: str = "human_legacy", now: float | None = None) -> str:
        clean = origin if origin in ALLOWED_ESTOP_ORIGINS else "human_legacy"
        self._latched = True
        self._origin = clean
        self._latched_at = self._clock() if now is None else float(now)
        return clean

    def on_estop_origin(self, origin: str, now: float | None = None) -> bool:
        """Relabel an active E-STOP latch iff it occurred <= relabel_window_s ago.

        Never latches or clears manual_estop on its own.
        """
        if not self._latched or self._latched_at is None:
            return False
        if origin not in ALLOWED_ESTOP_ORIGINS:
            return False
        cur = self._clock() if now is None else float(now)
        elapsed = cur - self._latched_at
        if elapsed < 0.0 or elapsed > self._relabel_window_s:
            return False
        self._origin = origin
        return True

    def on_reset_estop(self) -> None:
        self._latched = False
        self._origin = None
        self._latched_at = None


class PowerMonitor:
    """Debounces Pi 5 undervoltage and 6S battery low-voltage conditions."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        undervoltage_debounce_s: float = 1.0,
        batt_low_v: float = 20.0,
        batt_low_debounce_s: float = 3.0,
    ) -> None:
        self._clock = clock
        self._uv_debounce_s = float(undervoltage_debounce_s)
        self._batt_low_v = float(batt_low_v)
        self._batt_low_debounce_s = float(batt_low_debounce_s)

        self._uv_since: float | None = None
        self._uv_last_seen: float | None = None
        self._batt_low_since: float | None = None

    def update(
        self,
        undervoltage_now: bool | None,
        throttled_hex: str | None,
        batt_v: float | None,
        batt_warn: int | None,
        charging: bool = False,
    ) -> dict[str, Any]:
        now = self._clock()

        uv_now = bool(undervoltage_now) if undervoltage_now is not None else False
        if uv_now:
            if self._uv_since is None:
                self._uv_since = now
            self._uv_last_seen = now
            uv_s = max(0.0, now - self._uv_since)
            uv_recent_s: float | None = 0.0
        else:
            self._uv_since = None
            uv_s = 0.0
            uv_recent_s = (
                round(max(0.0, now - self._uv_last_seen), 3)
                if self._uv_last_seen is not None
                else None
            )
        uv_hard = uv_now and (uv_s >= self._uv_debounce_s)

        v_finite = (
            float(batt_v)
            if (batt_v is not None and math.isfinite(float(batt_v)))
            else None
        )
        warn_val = int(batt_warn) if batt_warn is not None else None
        batt_low_hard = False
        if not charging:
            if warn_val is not None and warn_val >= 2:
                batt_low_hard = True
            if v_finite is not None and v_finite <= self._batt_low_v:
                if self._batt_low_since is None:
                    self._batt_low_since = now
                if (now - self._batt_low_since) >= self._batt_low_debounce_s:
                    batt_low_hard = True
            else:
                self._batt_low_since = None
        else:
            self._batt_low_since = None

        return {
            "undervoltage_now": uv_now,
            "undervoltage_s": round(uv_s, 3),
            "undervoltage_hard": uv_hard,
            "undervoltage_recent_s": uv_recent_s,
            "throttled_hex": throttled_hex,
            "batt_v": round(v_finite, 2) if v_finite is not None else None,
            "batt_warn": warn_val,
            "batt_low_hard": batt_low_hard,
        }


# ---- Task 1a: FaultClassifier, BreakerBank, BreakerStore ----


class FaultClassifier:
    """Classifies ESP32 faults and contextual modifiers per Design Doc §5.2."""

    def classify_esp_fault(
        self,
        fault: int,
        *,
        undervoltage_recent_s: float | None = None,
        lidar_front_m: float | None = None,
    ) -> tuple[str, str, str | None]:
        code = int(fault)
        key = ESP_FAULT_KEYS.get(code, f"esp:UNKNOWN_{code}")
        fclass = ESP_FAULT_CLASS_MAP.get(code, "HARD")
        note: str | None = None

        if code in (1, 7) and undervoltage_recent_s is not None and undervoltage_recent_s <= 10.0:
            return key, "HARD", "undervoltage_coincident"

        if code in (3, 4) and lidar_front_m is not None and lidar_front_m < 0.25:
            note = "collision_suspected"

        return key, fclass, note


def _budget_for(key: str, fault_class: str) -> tuple[int, float]:
    if key == "global":
        return 6, 1800.0
    if key == "serial:esp":
        return 5, 600.0
    if key == "lidar:stale":
        return 3, 600.0
    if fault_class == "SOFT":
        return 3, 600.0
    if fault_class == "AMBIGUOUS":
        return 1, 1800.0
    return 0, 1800.0


class BreakerBank:
    """Sliding-window persistent circuit breakers (no auto half-open; backward-clock safe)."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
        boot_id: str = "00000000",
    ) -> None:
        self._clock = clock
        self._wall_clock = wall_clock
        self._boot_id = str(boot_id)[:8]
        self._entries: dict[str, dict[str, Any]] = {
            "global": {"st": "CLOSED", "events": [], "win_s": 1800.0, "limit": 6, "why": ""},
        }
        self._last_attempt_mono: dict[str, float] = {}

    def _ensure(self, key: str, fault_class: str = "SOFT") -> dict[str, Any]:
        if key not in self._entries:
            limit, win_s = _budget_for(key, fault_class)
            self._entries[key] = {
                "st": "CLOSED",
                "events": [],
                "win_s": win_s,
                "limit": limit,
                "why": "",
            }
        return self._entries[key]

    def _prune(self, entry: dict[str, Any], now_wall: float) -> None:
        win_s = float(entry["win_s"])
        kept: list[dict[str, Any]] = []
        for ev in entry["events"]:
            ev_ts = float(ev.get("ts", 0.0))
            # Backward-clock guard (Pi has no RTC): never expire early if clock jumped backwards
            if now_wall < ev_ts:
                kept.append(ev)
            elif (now_wall - ev_ts) <= win_s:
                kept.append(ev)
        entry["events"] = kept

    def state(self, key: str) -> str:
        entry = self._entries.get(key)
        return str(entry["st"]) if entry is not None else "CLOSED"

    def any_open(self) -> bool:
        return any(e["st"] == "OPEN" for e in self._entries.values())

    def open_keys(self) -> list[str]:
        return [k for k, e in self._entries.items() if e["st"] == "OPEN"]

    def record_fault(self, key: str, fault_class: str, why: str = "") -> str:
        now_wall = float(self._wall_clock())
        entry = self._ensure(key, fault_class)
        self._prune(entry, now_wall)

        if fault_class in ("HARD", "SW_DEFECT"):
            entry["events"].append({"ts": now_wall, "boot_id": self._boot_id})
            entry["st"] = "OPEN"
            entry["why"] = why or fault_class.lower()
            return "OPEN"

        entry["events"].append({"ts": now_wall, "boot_id": self._boot_id})
        if entry["st"] == "HALF_OPEN":
            entry["st"] = "OPEN"
            entry["why"] = why or "recur_in_half_open"
        elif len(entry["events"]) > int(entry["limit"]):
            entry["st"] = "OPEN"
            entry["why"] = why or "budget_exceeded"

        g = self._entries["global"]
        self._prune(g, now_wall)
        g["events"].append({"ts": now_wall, "boot_id": self._boot_id, "key": key})
        if len(g["events"]) > int(g["limit"]):
            g["st"] = "OPEN"
            g["why"] = "global_budget_exceeded"

        return str(entry["st"])

    def record_attempt(self, key: str) -> None:
        self._last_attempt_mono[key] = float(self._clock())

    def backoff_remaining_s(self, key: str) -> float:
        entry = self._entries.get(key)
        if entry is None or entry["st"] != "CLOSED":
            return 0.0
        last = self._last_attempt_mono.get(key)
        if last is None:
            return 0.0
        n = max(0, len(entry["events"]) - 1)
        delay = _BACKOFF_SCHEDULE_S[min(n, len(_BACKOFF_SCHEDULE_S) - 1)]
        elapsed = max(0.0, float(self._clock()) - last)
        return max(0.0, delay - elapsed)

    def ack_and_resume(self, key: str, *, hard_active: bool) -> tuple[bool, str]:
        """Human ACK: transitions OPEN -> HALF_OPEN (never directly to CLOSED)."""
        if hard_active:
            return False, "HARD_CONDITION_ACTIVE"
        changed = False
        if key == "*":
            for e in self._entries.values():
                if e["st"] == "OPEN":
                    e["st"] = "HALF_OPEN"
                    e["why"] = "human_ack"
                    changed = True
        else:
            e = self._entries.get(key)
            if e is not None and e["st"] == "OPEN":
                e["st"] = "HALF_OPEN"
                e["why"] = "human_ack"
                changed = True
            g = self._entries.get("global")
            if g is not None and g["st"] == "OPEN":
                g["st"] = "HALF_OPEN"
                g["why"] = "human_ack"
                changed = True
        return (True, "OK") if changed else (True, "NO_OPEN_BREAKER")

    def mark_probation_pass(self, key: str) -> None:
        e = self._entries.get(key)
        if e is not None and e["st"] == "HALF_OPEN":
            e["st"] = "CLOSED"
            e["why"] = ""
        g = self._entries.get("global")
        if g is not None and g["st"] == "HALF_OPEN" and not self.any_open():
            g["st"] = "CLOSED"
            g["why"] = ""

    def mark_probation_fail(self, key: str, fault_class: str) -> str:
        e = self._ensure(key, fault_class)
        if fault_class == "AMBIGUOUS" or e["st"] == "HALF_OPEN":
            e["st"] = "OPEN"
            e["why"] = "recur_in_probation"
            return "OPEN"
        return self.record_fault(key, fault_class, why="recur_in_probation")

    def force_global_half_open(self, why: str = "corrupt_store") -> None:
        self._entries["global"]["st"] = "HALF_OPEN"
        self._entries["global"]["why"] = why

    def snapshot(self) -> dict[str, dict[str, Any]]:
        now_wall = float(self._wall_clock())
        out: dict[str, dict[str, Any]] = {}
        for k, e in self._entries.items():
            self._prune(e, now_wall)
            out[k] = {
                "st": e["st"],
                "n": len(e["events"]),
                "win_s": int(e["win_s"]),
                "why": e["why"],
            }
        return out

    def to_persist_dict(self) -> dict[str, Any]:
        return {k: dict(v) for k, v in self._entries.items()}

    def load_persist_dict(self, data: dict[str, Any]) -> None:
        if not isinstance(data, dict):
            return
        for k, v in data.items():
            if isinstance(v, dict) and "st" in v and "events" in v:
                self._entries[k] = {
                    "st": str(v.get("st", "CLOSED")),
                    "events": list(v.get("events", [])),
                    "win_s": float(v.get("win_s", 600.0)),
                    "limit": int(v.get("limit", 3)),
                    "why": str(v.get("why", "")),
                }


class BreakerStore:
    """Atomic JSON persistence for Pi 5 breaker state & epoch counter."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def save(self, data: dict[str, Any]) -> tuple[bool, str | None]:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(self.path.suffix + ".tmp")
            payload = json.dumps(data, separators=(",", ":"), sort_keys=True)
            with open(tmp, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
            try:
                dir_fd = os.open(str(self.path.parent), os.O_RDONLY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
            except OSError:
                pass
            return True, None
        except Exception as exc:
            return False, f"{type(exc).__name__}: {exc}"

    def load(self) -> tuple[dict[str, Any] | None, bool, str | None]:
        if not self.path.exists():
            return None, False, None
        try:
            raw = self.path.read_text(encoding="utf-8")
            obj = json.loads(raw)
            if not isinstance(obj, dict):
                raise ValueError("root is not dict")
            return obj, False, None
        except Exception as exc:
            try:
                corrupt_path = self.path.with_suffix(self.path.suffix + ".corrupt")
                os.replace(self.path, corrupt_path)
            except OSError:
                pass
            return None, True, f"{type(exc).__name__}: {exc}"


# ---- Task 1b: SettleVerifier, CmdIdCache, LidarRecoveryLadder ----


class SettleVerifier:
    """Verifies true fault recovery via Probation (>= 5s commanded motion & >= 0.30m or >= 30 deg)."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        min_motion_s: float = 5.0,
        min_dist_m: float = 0.30,
        min_yaw_rad: float = math.radians(30.0),
    ) -> None:
        self._clock = clock
        self._min_motion_s = float(min_motion_s)
        self._min_dist_m = float(min_dist_m)
        self._min_yaw_rad = float(min_yaw_rad)

        self.active: bool = False
        self.key: str | None = None
        self.fault_class: str | None = None
        self.motion_s: float = 0.0
        self.dist_m: float = 0.0
        self.yaw_rad: float = 0.0
        self._last_t: float | None = None

    def start(self, key: str, fault_class: str) -> None:
        self.active = True
        self.key = key
        self.fault_class = fault_class
        self.motion_s = 0.0
        self.dist_m = 0.0
        self.yaw_rad = 0.0
        self._last_t = float(self._clock())

    def cancel(self) -> None:
        self.active = False
        self.key = None
        self.fault_class = None
        self._last_t = None

    def update(self, *, moving_cmd: bool, d_dist_m: float, d_yaw_rad: float) -> str:
        if not self.active:
            return "IDLE"
        now = float(self._clock())
        dt = max(0.0, now - self._last_t) if self._last_t is not None else 0.0
        self._last_t = now
        if moving_cmd:
            self.motion_s += dt
            self.dist_m += abs(float(d_dist_m))
            self.yaw_rad += abs(float(d_yaw_rad))
        if self.motion_s >= self._min_motion_s and (
            self.dist_m >= self._min_dist_m or self.yaw_rad >= self._min_yaw_rad
        ):
            self.active = False
            return "PASSED"
        return "PENDING"

    def snapshot(self) -> dict[str, Any] | None:
        if not self.active:
            return None
        return {
            "key": self.key,
            "t_s": round(self.motion_s, 2),
            "dist_m": round(self.dist_m, 3),
            "yaw_deg": round(math.degrees(self.yaw_rad), 1),
        }


class CmdIdCache:
    """Bounded ring cache (64 entries) preventing duplicate epoch minting on retried commands."""

    def __init__(self, maxlen: int = 64) -> None:
        self._maxlen = max(1, int(maxlen))
        self._items: OrderedDict[str, tuple[bool, str, str]] = OrderedDict()

    def get(self, cmd_id: str) -> tuple[bool, str, str] | None:
        return self._items.get(cmd_id)

    def put(self, cmd_id: str, ack: tuple[bool, str, str]) -> None:
        if cmd_id in self._items:
            self._items.move_to_end(cmd_id)
        self._items[cmd_id] = ack
        while len(self._items) > self._maxlen:
            self._items.popitem(last=False)


def verify_distinct_usb_path(lidar_by_path: str, esp_by_path: str) -> bool:
    """Ensure LiDAR USB by-path is non-empty and strictly distinct from ESP32 USB path."""
    lp = str(lidar_by_path or "").strip()
    ep = str(esp_by_path or "").strip()
    if not lp:
        return False
    return lp != ep


class LidarRecoveryLadder:
    """Escalating LiDAR recovery ladder: STALE -> REOPENING (>3s) -> USB_RESET (>8s) -> HW_FAIL (>20s)."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        reopen_after_s: float = 3.0,
        usb_reset_after_s: float = 8.0,
        hw_fail_after_s: float = 20.0,
        fresh_hold_s: float = 3.0,
    ) -> None:
        self._clock = clock
        self._reopen_after_s = float(reopen_after_s)
        self._usb_reset_after_s = float(usb_reset_after_s)
        self._hw_fail_after_s = float(hw_fail_after_s)
        self._fresh_hold_s = float(fresh_hold_s)

        self.state: str = "OK"
        self.restarts: int = 0
        self._down_since: float | None = None
        self._did_reopen: bool = False
        self._did_usb_reset: bool = False
        self.recovery_hold_active: bool = False

    def step(self, *, lidar_down: bool, lidar_fresh_s: float) -> tuple[str, str | None]:
        now = float(self._clock())
        if not lidar_down:
            if self.recovery_hold_active and lidar_fresh_s < self._fresh_hold_s:
                return self.state, None
            self.state = "OK"
            self._down_since = None
            self._did_reopen = False
            self._did_usb_reset = False
            self.recovery_hold_active = False
            return "OK", None

        if self._down_since is None:
            self._down_since = now
            self.state = "STALE"
            return "STALE", None

        down_s = max(0.0, now - self._down_since)
        if down_s >= self._hw_fail_after_s:
            self.state = "HW_FAIL"
            return "HW_FAIL", None
        if down_s >= self._usb_reset_after_s and not self._did_usb_reset:
            self._did_usb_reset = True
            self.restarts += 1
            self.recovery_hold_active = True
            self.state = "USB_RESET"
            return "USB_RESET", "usb_reset"
        if down_s >= self._reopen_after_s and not self._did_reopen:
            self._did_reopen = True
            self.restarts += 1
            self.recovery_hold_active = True
            self.state = "REOPENING"
            return "REOPENING", "reopen"
        return self.state, None


# ---- Task 1c: PiHealFSM ----


@dataclass
class PiHealFlags:
    pi_enable: bool = False
    split_reset: bool = False
    block_raw_clear: bool = False
    autoclear_soft: bool = False
    standalone_release: bool = False
    allow_ambiguous: bool = False
    power_hard: bool = False
    lidar_recover: bool = False
    linkloss_hold: bool = False
    final_linkloss_abort: bool = False

    def to_dict(self) -> dict[str, bool]:
        return {
            "pi_enable": self.pi_enable,
            "split_reset": self.split_reset,
            "block_raw_clear": self.block_raw_clear,
            "autoclear_soft": self.autoclear_soft,
            "standalone_release": self.standalone_release,
            "allow_ambiguous": self.allow_ambiguous,
            "power_hard": self.power_hard,
            "lidar_recover": self.lidar_recover,
            "linkloss_hold": self.linkloss_hold,
            "final_linkloss_abort": self.final_linkloss_abort,
        }


class PiHealFSM:
    """Tier-1 Pi 5 Self-Healing state machine & sole CLEAR gate."""

    def __init__(
        self,
        *,
        boot_id: str,
        flags: PiHealFlags,
        store: BreakerStore | None = None,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        self.boot_id = str(boot_id)[:8]
        self.flags = flags
        self._store = store
        self._clock = clock
        self._wall_clock = wall_clock

        self.classifier = FaultClassifier()
        self.breakers = BreakerBank(clock=clock, wall_clock=wall_clock, boot_id=self.boot_id)
        self.probation = SettleVerifier(clock=clock)
        self.cmd_cache = CmdIdCache(maxlen=64)
        self.lidar_ladder = LidarRecoveryLadder(clock=clock)

        self.epoch_counter: int = 0
        self.recovery_epoch: str = f"{self.boot_id}-0000"
        self.heal_state: str = "NORMAL"
        self.recovering_interlock: bool = False
        self._recovering_last_extend: float | None = None
        self.store_error: str | None = None
        self._dirty: bool = False
        self._clean_shutdown_pending: bool = False

        self.active_fault_code: int = 0
        self.active_fault_key: str | None = None
        self.active_fault_class: str = "NONE"
        self.active_fault_note: str | None = None
        self._fault_since_mono: float | None = None
        self._cleared_for_epoch: str | None = None
        self._standalone_clear_mono: float | None = None

        self.lease_active: bool = False
        self.had_motion_ts: float = 0.0
        self.alive_ts: float = float(self._wall_clock())
        self._was_moving_cmd: bool = False
        self._last_motion_mark_mono: float = -1e9
        self._last_alive_mark_mono: float = float(self._clock())
        self.final_status_label: str = "IDLE"
        self._laptop_healthy_since: float | None = None
        self._laptop_ever_connected: bool = False
        self._offline_wav_sent_count: int = 0
        self._offline_wav_schedule_s: tuple[float, ...] = (30.0, 330.0, 1830.0)
        self.last_power: dict[str, Any] = {
            "undervoltage_now": False,
            "undervoltage_s": 0.0,
            "undervoltage_hard": False,
            "undervoltage_recent_s": None,
            "throttled_hex": None,
            "batt_v": None,
            "batt_warn": None,
            "batt_low_hard": False,
        }

        self._load_store_on_boot()

    def _load_store_on_boot(self) -> None:
        if self._store is None:
            return
        data, corrupt, err = self._store.load()
        if corrupt:
            self.breakers.force_global_half_open(why="corrupt_store")
            self.store_error = err or "corrupt_store"
            return
        if data is None:
            return
        self.epoch_counter = int(data.get("epoch_counter", 0))
        self.recovery_epoch = f"{self.boot_id}-{self.epoch_counter:04d}"
        self.breakers.load_persist_dict(data.get("breakers", {}))
        prev_boot = str(data.get("boot_id", ""))
        clean_shutdown = bool(data.get("clean_shutdown", True))
        prev_lease = bool(data.get("lease_active", False))
        prev_saved_ts = float(data.get("alive_ts") or data.get("saved_ts") or 0.0)
        prev_motion_ts = float(data.get("had_motion_ts", 0.0) or 0.0)
        had_recent_motion = (
            prev_motion_ts > 0.0
            and prev_saved_ts >= prev_motion_ts
            and (prev_saved_ts - prev_motion_ts) <= 60.0
        )
        if prev_boot and prev_boot != self.boot_id and not clean_shutdown and (prev_lease or had_recent_motion):
            self.breakers.record_fault("pi:unexpected_reboot", "HARD", why="unexpected_reboot_during_activity")
            self.heal_state = "HARD_STOP"

    def mark_dirty(self, *, clean_shutdown: bool = False) -> None:
        """Mark state dirty for lock-free background persistence (never fsync inside 50 Hz lock)."""
        self._dirty = True
        if clean_shutdown:
            self._clean_shutdown_pending = True

    def pop_persist_snapshot(self, *, force: bool = False, clean_shutdown: bool = False) -> dict[str, Any] | None:
        if self._store is None:
            return None
        if not force and not self._dirty and not clean_shutdown:
            return None
        is_clean = bool(clean_shutdown or self._clean_shutdown_pending)
        self._dirty = False
        self._clean_shutdown_pending = False
        wall_now = float(self._wall_clock())
        self.alive_ts = wall_now
        return {
            "boot_id": self.boot_id,
            "epoch_counter": self.epoch_counter,
            "clean_shutdown": is_clean,
            "lease_active": bool(self.lease_active),
            "had_motion_ts": float(self.had_motion_ts),
            "alive_ts": wall_now,
            "saved_ts": wall_now,
            "breakers": self.breakers.to_persist_dict(),
        }

    def apply_persist_result(self, ok: bool, err: str | None) -> None:
        self.store_error = None if ok else err

    def flush_store_unlocked(self, *, force: bool = False, clean_shutdown: bool = False) -> bool:
        """Convenience synchronous flush for callers running outside any real-time lock."""
        if self._store is None:
            return True
        snap = self.pop_persist_snapshot(force=force, clean_shutdown=clean_shutdown)
        if snap is None:
            return True
        ok, err = self._store.save(snap)
        self.apply_persist_result(ok, err)
        return ok

    def persist(self, *, clean_shutdown: bool = False) -> bool:
        """Mark dirty without blocking on disk fsync; callers flush outside lock."""
        self.mark_dirty(clean_shutdown=clean_shutdown)
        return self.store_error is None

    def on_human_reset(self) -> None:
        """Called on every human RESET_ESTOP so legacy reset path never leaves FSM stuck in HOLD."""
        if self.breakers.any_open():
            self.heal_state = "NEEDS_HUMAN"
            return
        self.recovering_interlock = False
        self._recovering_last_extend = None
        if self.active_fault_key and self.active_fault_code != 0:
            self.probation.start(self.active_fault_key, self.active_fault_class)
            self.heal_state = "PROBATION"
        else:
            self.heal_state = "NORMAL"
        self.mark_dirty()

    def mint_epoch(self) -> str:
        self.epoch_counter += 1
        self.recovery_epoch = f"{self.boot_id}-{self.epoch_counter:04d}"
        self.persist(clean_shutdown=False)
        return self.recovery_epoch

    def validate_epoch(self, epoch: str) -> tuple[bool, str]:
        parts = str(epoch).split("-", 1)
        if len(parts) != 2:
            return False, "BAD_EPOCH"
        b_id, ctr_s = parts[0], parts[1]
        if b_id != self.boot_id:
            return False, "STALE_BOOT_ID"
        try:
            ctr = int(ctr_s)
        except ValueError:
            return False, "BAD_EPOCH"
        if ctr < self.epoch_counter:
            return False, "STALE_EPOCH"
        return True, "OK"

    def set_lease_active(self, active: bool) -> None:
        val = bool(active)
        if val != self.lease_active:
            self.lease_active = val
            self.persist(clean_shutdown=False)

    def update_power(self, power_snap: dict[str, Any]) -> None:
        self.last_power = dict(power_snap)
        if self.flags.power_hard:
            if power_snap.get("undervoltage_hard"):
                self.breakers.record_fault("power:undervoltage", "HARD", why="undervoltage_1s")
                self.heal_state = "HARD_STOP"
                self.persist(clean_shutdown=False)
            if power_snap.get("batt_low_hard"):
                self.breakers.record_fault("batt:low", "HARD", why="battery_low")
                self.heal_state = "HARD_STOP"
                self.persist(clean_shutdown=False)

    def has_active_hard_condition(self, *, lidar_hw_fail: bool = False, serial_down: bool = False) -> bool:
        if lidar_hw_fail or serial_down:
            return True
        if self.flags.power_hard and (
            self.last_power.get("undervoltage_now") or self.last_power.get("batt_low_hard")
        ):
            return True
        return False

    def on_esp_fault(self, fault_code: int, *, lidar_front_m: float | None = None) -> None:
        code = int(fault_code)
        if code == 0:
            self.active_fault_code = 0
            return
        if code == self.active_fault_code and self._fault_since_mono is not None:
            return

        key, fclass, note = self.classifier.classify_esp_fault(
            code,
            undervoltage_recent_s=self.last_power.get("undervoltage_recent_s"),
            lidar_front_m=lidar_front_m,
        )
        self.active_fault_code = code
        self.active_fault_key = key
        self.active_fault_class = fclass
        self.active_fault_note = note
        self._fault_since_mono = float(self._clock())
        self._standalone_clear_mono = None

        if self.probation.active and self.probation.key == key:
            st = self.breakers.mark_probation_fail(key, fclass)
            self.probation.cancel()
        else:
            st = self.breakers.record_fault(key, fclass, why=note or "")

        self.mint_epoch()
        if st == "OPEN" or self.breakers.state("global") == "OPEN":
            self.heal_state = "HARD_STOP" if fclass == "HARD" else "NEEDS_HUMAN"
        else:
            self.heal_state = "HOLD"
        self.persist(clean_shutdown=False)

    def try_clear(
        self,
        *,
        origin: str,
        epoch: str,
        manual_estop: bool,
        serial_alive: bool,
        standstill_s: float,
        final_or_face_active: bool,
        expected_fault: int | None = None,
    ) -> tuple[bool, str]:
        """Sole CLEAR policy gate enforcing all 8 Design Doc §5.3 preconditions."""
        # 1. manual_estop strictly blocks every non-human clear
        if manual_estop:
            return False, "MANUAL_ESTOP_LATCHED"

        # Epoch validation for supervisor AUTO_CLEAR (Claude P1 #5)
        if origin == "auto":
            ok_ep, code_ep = self.validate_epoch(epoch)
            if not ok_ep:
                return False, code_ep

        # Idempotent ALREADY_CLEARED check for same epoch
        if origin != "human" and self._cleared_for_epoch == epoch and self.active_fault_code == 0:
            return True, "ALREADY_CLEARED"

        # No-fault guard for non-human paths so raw CLEAR never pollutes esp:WATCHDOG breaker (Claude P1 #6)
        if origin != "human" and self.active_fault_code == 0:
            return False, "NO_FAULT"

        if expected_fault is not None and self.active_fault_code != 0 and int(expected_fault) != self.active_fault_code:
            return False, "FAULT_MISMATCH"

        # Fail-closed on unwritable breaker store for auto paths
        if origin != "human" and self.store_error is not None:
            return False, "STORE_UNWRITABLE"

        key = self.active_fault_key or "esp:WATCHDOG"
        fclass = self.active_fault_class

        # 2. Breaker check (CLOSED or HALF_OPEN only)
        if self.breakers.state(key) == "OPEN" or self.breakers.state("global") == "OPEN":
            return False, "BREAKER_OPEN_NEED_ACK"

        # 3. Class & flag check
        if origin != "human":
            if fclass in ("HARD", "SW_DEFECT"):
                return False, f"CLASS_{fclass}_BLOCKED"
            if fclass == "AMBIGUOUS" and not self.flags.allow_ambiguous:
                return False, "AMBIGUOUS_DISABLED"

        # 4. Power check (enforced when power_hard flag enabled, or recent undervoltage within 60s)
        if self.flags.power_hard:
            uv_recent = self.last_power.get("undervoltage_recent_s")
            if self.last_power.get("undervoltage_now") or (uv_recent is not None and uv_recent < 60.0):
                return False, "POWER_UNDERVOLTAGE"
            if self.last_power.get("batt_low_hard"):
                return False, "BATTERY_LOW"

        # 5. Standstill >= 1.0 s
        if standstill_s < 1.0:
            return False, "NOT_STANDSTILL"

        # 6. FINAL & FACE_TURN cancelled
        if final_or_face_active:
            return False, "FINAL_OR_FACE_ACTIVE"

        # 7. Serial alive
        if not serial_alive:
            return False, "SERIAL_DOWN"

        # 8. Backoff when CLOSED (skip for human origin)
        if origin != "human" and self.breakers.backoff_remaining_s(key) > 0.0:
            return False, "BACKOFF_ACTIVE"

        self.breakers.record_attempt(key)
        self._cleared_for_epoch = epoch
        if origin == "human":
            # Human reset/clear exits HOLD directly into PROBATION (or NORMAL) — never stalls in CLEARING (Claude P1 #1)
            self.recovering_interlock = False
            self._recovering_last_extend = None
            if self.active_fault_key:
                self.probation.start(self.active_fault_key, self.active_fault_class)
                self.heal_state = "PROBATION"
            else:
                self.heal_state = "NORMAL"
        else:
            self.heal_state = "CLEARING"
            if self.flags.standalone_release and fclass == "SOFT":
                self._standalone_clear_mono = float(self._clock())
        self.persist(clean_shutdown=False)
        return True, "OK"

    def handle_recover_begin(self, cmd_id: str, epoch_arg: str, reason: str) -> tuple[bool, str, str]:
        cached = self.cmd_cache.get(cmd_id)
        if cached is not None:
            return cached
        if self.flags.standalone_release:
            ack = (False, "STANDALONE_MODE", self.recovery_epoch)
            self.cmd_cache.put(cmd_id, ack)
            return ack
        if epoch_arg == "new":
            ep = self.mint_epoch()
        else:
            ok, code = self.validate_epoch(epoch_arg)
            if not ok:
                ack = (False, code, self.recovery_epoch)
                self.cmd_cache.put(cmd_id, ack)
                return ack
            ep = epoch_arg
        self.recovering_interlock = True
        self._recovering_last_extend = float(self._clock())
        if self.heal_state != "HOLD_NO_SUPERVISOR":
            self.heal_state = "HOLD"
        ack = (True, "OK", ep)
        self.cmd_cache.put(cmd_id, ack)
        return ack

    def handle_recover_extend(self, cmd_id: str, epoch: str) -> tuple[bool, str, str]:
        cached = self.cmd_cache.get(cmd_id)
        if cached is not None:
            return cached
        if self.flags.standalone_release:
            ack = (False, "STANDALONE_MODE", self.recovery_epoch)
            self.cmd_cache.put(cmd_id, ack)
            return ack
        if epoch != self.recovery_epoch or not self.recovering_interlock:
            ack = (False, "EPOCH_MISMATCH", self.recovery_epoch)
            self.cmd_cache.put(cmd_id, ack)
            return ack
        self._recovering_last_extend = float(self._clock())
        ack = (True, "OK", epoch)
        self.cmd_cache.put(cmd_id, ack)
        return ack

    def handle_recover_end(
        self,
        cmd_id: str,
        epoch: str,
        outcome: str,
        *,
        now: float | None = None,
    ) -> tuple[bool, str, str]:
        cached = self.cmd_cache.get(cmd_id)
        if cached is not None:
            return cached
        if self.flags.standalone_release:
            ack = (False, "STANDALONE_MODE", self.recovery_epoch)
            self.cmd_cache.put(cmd_id, ack)
            return ack
        if epoch != self.recovery_epoch:
            ack = (False, "EPOCH_MISMATCH", self.recovery_epoch)
            self.cmd_cache.put(cmd_id, ack)
            return ack
        t_now = float(self._clock()) if now is None else float(now)
        if outcome == "ok":
            # HOLD_NO_SUPERVISOR requires continuous healthy link >= 2.0s before releasing (B5)
            if self.heal_state == "HOLD_NO_SUPERVISOR":
                healthy_s = (
                    max(0.0, t_now - self._laptop_healthy_since)
                    if self._laptop_healthy_since is not None
                    else 0.0
                )
                if healthy_s < 2.0:
                    # Transient condition: MUST NOT cache in cmd_cache so retries/re-checks succeed after 2s
                    return (False, "LINK_NOT_STABLE_2S", epoch)
            self.recovering_interlock = False
            self._recovering_last_extend = None
            if self.final_status_label == "ABORTED_LINK_LOSS":
                self.final_status_label = "IDLE"
            if self._cleared_for_epoch == epoch and self.active_fault_key:
                self.probation.start(self.active_fault_key, self.active_fault_class)
                self.heal_state = "PROBATION"
            else:
                self.heal_state = "NORMAL"
        else:
            self.recovering_interlock = False
            self._recovering_last_extend = None
            self.heal_state = "NEEDS_HUMAN"
        ack = (True, "OK", epoch)
        self.cmd_cache.put(cmd_id, ack)
        return ack

    def handle_ack_and_resume(
        self,
        cmd_id: str,
        key: str,
        *,
        manual_estop: bool,
        serial_alive: bool,
        standstill_s: float,
        final_or_face_active: bool,
        lidar_hw_fail: bool = False,
    ) -> tuple[bool, str, str, bool]:
        """Returns (ok, code, epoch, should_send_clear)."""
        cached = self.cmd_cache.get(cmd_id)
        if cached is not None:
            return cached[0], cached[1], cached[2], False
        if manual_estop:
            ack = (False, "MANUAL_ESTOP_LATCHED", self.recovery_epoch)
            self.cmd_cache.put(cmd_id, ack)
            return False, "MANUAL_ESTOP_LATCHED", self.recovery_epoch, False
        hard_active = self.has_active_hard_condition(lidar_hw_fail=lidar_hw_fail, serial_down=not serial_alive)
        ok_ack, code_ack = self.breakers.ack_and_resume(key, hard_active=hard_active)
        if not ok_ack:
            ack = (False, code_ack, self.recovery_epoch)
            self.cmd_cache.put(cmd_id, ack)
            return False, code_ack, self.recovery_epoch, False

        should_clear = False
        if self.active_fault_code != 0:
            ok_clr, code_clr = self.try_clear(
                origin="human",
                epoch=self.recovery_epoch,
                manual_estop=False,
                serial_alive=serial_alive,
                standstill_s=standstill_s,
                final_or_face_active=final_or_face_active,
            )
            if not ok_clr:
                ack = (False, code_clr, self.recovery_epoch)
                self.cmd_cache.put(cmd_id, ack)
                return False, code_clr, self.recovery_epoch, False
            should_clear = True
        self.heal_state = "PROBATION" if self.active_fault_key else "NORMAL"
        if self.active_fault_key:
            self.probation.start(self.active_fault_key, self.active_fault_class)
        self.persist(clean_shutdown=False)
        ack = (True, "OK", self.recovery_epoch)
        self.cmd_cache.put(cmd_id, ack)
        return True, "OK", self.recovery_epoch, should_clear

    def step_link_health(
        self,
        *,
        laptop_connected: bool,
        laptop_lost_s: float,
        final_or_face_active: bool,
        now: float | None = None,
    ) -> dict[str, bool]:
        """Phase P3 link-loss handling (B5): FINAL/FACE abort > 1.0s & HOLD_NO_SUPERVISOR > 3.0s."""
        t_now = float(self._clock()) if now is None else float(now)
        out = {"abort_final_and_face": False, "trigger_offline_wav": False}
        if laptop_connected:
            self._laptop_ever_connected = True
            self._offline_wav_sent_count = 0
            if self._laptop_healthy_since is None:
                self._laptop_healthy_since = t_now
            if final_or_face_active:
                self.final_status_label = "ACTIVE"
            elif self.final_status_label == "ACTIVE":
                self.final_status_label = "IDLE"
            return out

        self._laptop_healthy_since = None
        if self.flags.final_linkloss_abort and final_or_face_active and laptop_lost_s > 1.0:
            self.final_status_label = "ABORTED_LINK_LOSS"
            out["abort_final_and_face"] = True
        if self.flags.linkloss_hold and laptop_lost_s > 3.0:
            if self.heal_state not in ("HARD_STOP", "NEEDS_HUMAN"):
                self.heal_state = "HOLD_NO_SUPERVISOR"
        if (
            self._laptop_ever_connected
            and (self.flags.linkloss_hold or self.flags.final_linkloss_abort)
            and self._offline_wav_sent_count < len(self._offline_wav_schedule_s)
            and laptop_lost_s >= self._offline_wav_schedule_s[self._offline_wav_sent_count]
        ):
            self._offline_wav_sent_count += 1
            out["trigger_offline_wav"] = True
        return out

    def step_timers(self, *, moving_cmd: bool, d_dist_m: float, d_yaw_rad: float, standstill_s: float) -> None:
        now = float(self._clock())
        wall_now = float(self._wall_clock())
        if moving_cmd:
            self.had_motion_ts = wall_now
            if (not self._was_moving_cmd) or (now - self._last_motion_mark_mono) >= 10.0:
                self._last_motion_mark_mono = now
                self.mark_dirty()
        elif self._was_moving_cmd:
            self.had_motion_ts = wall_now
            self._last_motion_mark_mono = now
            self.mark_dirty()
        self._was_moving_cmd = bool(moving_cmd)

        # Periodic alive_ts heartbeat every 15s (flushed outside lock) so idle unplug never false-trips HARD
        if (now - self._last_alive_mark_mono) >= 15.0:
            self._last_alive_mark_mono = now
            self.alive_ts = wall_now
            self.mark_dirty()

        # 30s timeout on recovering interlock -> HOLD_NO_SUPERVISOR
        if self.recovering_interlock and self._recovering_last_extend is not None:
            if (now - self._recovering_last_extend) > 30.0:
                self.recovering_interlock = False
                self._recovering_last_extend = None
                self.heal_state = "HOLD_NO_SUPERVISOR"

        # Standalone P1 release (SOFT only, 2.0s standstill after CLEAR -> PROBATION)
        if (
            self.flags.standalone_release
            and self.heal_state == "CLEARING"
            and self._standalone_clear_mono is not None
            and standstill_s >= 2.0
            and (now - self._standalone_clear_mono) >= 2.0
            and self.active_fault_code == 0
        ):
            self._standalone_clear_mono = None
            if self.active_fault_key:
                self.probation.start(self.active_fault_key, self.active_fault_class)
                self.heal_state = "PROBATION"
            else:
                self.heal_state = "NORMAL"

        # Probation update
        if self.probation.active:
            res = self.probation.update(moving_cmd=moving_cmd, d_dist_m=d_dist_m, d_yaw_rad=d_yaw_rad)
            if res == "PASSED":
                if self.probation.key:
                    self.breakers.mark_probation_pass(self.probation.key)
                self.heal_state = "NORMAL"
                self.persist(clean_shutdown=False)

    def should_block_motion(self) -> tuple[bool, str | None]:
        if self.recovering_interlock:
            return True, "recovering"
        if self.heal_state == "HOLD_NO_SUPERVISOR":
            return True, "hold_no_supervisor"
        if self.breakers.any_open():
            return True, "breaker_open"
        if self.flags.power_hard and (
            self.last_power.get("undervoltage_hard") or self.last_power.get("batt_low_hard")
        ):
            return True, "undervoltage"
        if self.heal_state in ("HOLD", "CLEARING", "HARD_STOP", "NEEDS_HUMAN"):
            return True, self.heal_state.lower()
        return False, None


def build_p0_heal_payload(
    *,
    boot_id: str,
    seq: int,
    ts_wall: float,
    ts_mono: float,
    estop_origin: str | None,
    manual_estop: bool,
    esp_state: str,
    esp_fault: int,
    power: dict[str, Any],
    lidar_down: bool,
    laptop_link_ok: bool,
    laptop_lost_s: float,
    final_active: bool,
    fsm: PiHealFSM | None = None,
) -> dict[str, Any]:
    """Build HEAL snapshot payload matching Design Doc §4.3 (P0 shadow or P1 active)."""
    interlocks: list[str] = []
    if manual_estop:
        interlocks.append("manual_estop")
    if lidar_down:
        interlocks.append("lidar_down")
    if power.get("undervoltage_hard") and (fsm is None or fsm.flags.power_hard):
        interlocks.append("undervoltage")
    if fsm is not None:
        if fsm.recovering_interlock:
            interlocks.append("recovering")
        if fsm.breakers.any_open():
            interlocks.append("breaker_open")

    would_open_power = bool(power.get("undervoltage_hard") or power.get("batt_low_hard")) and (
        fsm is None or not fsm.flags.power_hard
    )
    power_out = dict(power)
    if would_open_power:
        power_out["would_open"] = True

    mode = "p0_shadow"
    if fsm is not None and any(
        [
            fsm.flags.split_reset,
            fsm.flags.block_raw_clear,
            fsm.flags.autoclear_soft,
            fsm.flags.standalone_release,
            fsm.flags.allow_ambiguous,
            fsm.flags.power_hard,
            fsm.flags.lidar_recover,
            fsm.flags.linkloss_hold,
            fsm.flags.final_linkloss_abort,
        ]
    ):
        mode = "p1_active"

    return {
        "v": 1,
        "mode": mode,
        "boot_id": str(boot_id)[:8],
        "seq": int(seq),
        "ts_wall": round(float(ts_wall), 3),
        "ts_mono": round(float(ts_mono), 3),
        "heal_state": fsm.heal_state if fsm is not None else "NORMAL",
        "recovery_epoch": fsm.recovery_epoch if fsm is not None else f"{str(boot_id)[:8]}-0000",
        "estop_origin": estop_origin,
        "manual_estop": bool(manual_estop),
        "interlocks": interlocks,
        "flags": fsm.flags.to_dict() if fsm is not None else {},
        "store_error": fsm.store_error if fsm is not None else None,
        "esp": {
            "state": str(esp_state),
            "fault": int(esp_fault),
            "class": ESP_FAULT_CLASS_MAP.get(int(esp_fault), "HARD"),
            "fault_age_s": (
                round(max(0.0, float(fsm._clock()) - fsm._fault_since_mono), 3)
                if (fsm is not None and int(esp_fault) != 0 and fsm._fault_since_mono is not None)
                else 0.0
            ),
        },
        "breakers": fsm.breakers.snapshot() if fsm is not None else {"global": {"st": "CLOSED", "n": 0}},
        "probation": fsm.probation.snapshot() if fsm is not None else None,
        "power": power_out,
        "lidar": {
            "state": fsm.lidar_ladder.state if fsm is not None else ("STALE" if lidar_down else "OK"),
            "restarts": fsm.lidar_ladder.restarts if fsm is not None else 0,
        },
        "link": {
            "laptop": "OK" if laptop_link_ok else "LOST",
            "lost_s": round(max(0.0, float(laptop_lost_s)), 2),
        },
        "final": (
            fsm.final_status_label
            if (fsm is not None and fsm.final_status_label == "ABORTED_LINK_LOSS")
            else ("ACTIVE" if final_active else "IDLE")
        ),
    }


def format_heal_tcp_line(payload: dict[str, Any]) -> str:
    """Format compact single-line CSV-prefixed HEAL TCP frame."""
    return "HEAL," + json.dumps(payload, separators=(",", ":"), ensure_ascii=True) + "\n"


def format_heal_ack_tcp_line(cmd_id: str, ok: bool, code: str, epoch: str) -> str:
    """Format single-line CSV-prefixed HEAL_ACK TCP frame."""
    return f"HEAL_ACK,{cmd_id},{1 if ok else 0},{code},{epoch}\n"
