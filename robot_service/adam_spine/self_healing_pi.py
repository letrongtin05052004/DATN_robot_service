"""Pure IO-free Tier-1 Self-Healing primitives for Pi 5 (`adam_spine`).

Phase P0 scope:
- EstopOriginTracker: metadata-only origin tracking (`human_dash`, `human_tablet`,
  `human_legacy`) with strict <= 1.0 s relabel window and orphan rejection.
- PowerMonitor: debounces Pi undervoltage (>= 1.0 s) and battery low (>= 3.0 s
  or warning == 2 when not charging) for shadow telemetry & P1+ classification.
- HEAL / HEAL_ACK CSV-prefixed TCP line formatters and P0 payload builder.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import time
import uuid
from typing import Any, Callable

SYSTEM_BOOT_ID_PATH = "/proc/sys/kernel/random/boot_id"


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

ALLOWED_ESTOP_ORIGINS: frozenset[str] = frozenset({"human_dash", "human_tablet", "human_legacy"})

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
) -> dict[str, Any]:
    """Build P0 read-only HEAL snapshot payload matching Design Doc §4.3."""
    interlocks: list[str] = []
    if manual_estop:
        interlocks.append("manual_estop")
    if lidar_down:
        interlocks.append("lidar_down")
    if power.get("undervoltage_hard"):
        interlocks.append("undervoltage")

    return {
        "v": 1,
        "mode": "p0_shadow",
        "boot_id": str(boot_id)[:8],
        "seq": int(seq),
        "ts_wall": round(float(ts_wall), 3),
        "ts_mono": round(float(ts_mono), 3),
        "heal_state": "NORMAL",
        "recovery_epoch": f"{str(boot_id)[:8]}-0000",
        "estop_origin": estop_origin,
        "manual_estop": bool(manual_estop),
        "interlocks": interlocks,
        "esp": {
            "state": str(esp_state),
            "fault": int(esp_fault),
            "class": ESP_FAULT_CLASS_MAP.get(int(esp_fault), "HARD"),
        },
        "breakers": {"global": {"st": "CLOSED", "n": 0}},
        "probation": None,
        "power": dict(power),
        "lidar": {"state": "STALE" if lidar_down else "OK", "restarts": 0},
        "link": {
            "laptop": "OK" if laptop_link_ok else "LOST",
            "lost_s": round(max(0.0, float(laptop_lost_s)), 2),
        },
        "final": "ACTIVE" if final_active else "IDLE",
    }


def format_heal_tcp_line(payload: dict[str, Any]) -> str:
    """Format compact single-line CSV-prefixed HEAL TCP frame."""
    return "HEAL," + json.dumps(payload, separators=(",", ":"), ensure_ascii=True) + "\n"


def format_heal_ack_tcp_line(cmd_id: str, ok: bool, code: str, epoch: str) -> str:
    """Format single-line CSV-prefixed HEAL_ACK TCP frame."""
    return f"HEAL_ACK,{cmd_id},{1 if ok else 0},{code},{epoch}\n"
