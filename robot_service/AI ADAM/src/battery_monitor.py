"""MQTT Battery Monitor for AI ADAM Backend.

Subscribes to `robot/system/battery` (ignoring retained messages) and
`robot/system/battery/online` (LWT `"0"`), maintains the latest validated
snapshot, runs a 1 Hz rebroadcast + 5 s staleness watchdog, and forwards
canonical `type: "battery"` (`v: 1`) payloads to `RobotWebSocketServer`.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Callable, Optional


BATTERY_TOPIC = "robot/system/battery"
BATTERY_ONLINE_TOPIC = "robot/system/battery/online"
VALID_PERCENT_STATES = frozenset({"unknown", "settling", "live", "held", "charging"})
VALID_CHARGING_SOURCES = frozenset({"none", "heuristic", "chg_det", "current"})
VALID_CHARGING_BASES = frozenset({"step", "slope", "full"})


def make_battery_payload(
    *,
    status: str = "unknown",
    percent: Optional[int] = None,
    percent_state: str = "unknown",
    voltage_v: Optional[float] = None,
    warning: int = 0,
    charging: Optional[bool] = None,
    charging_source: str = "none",
    charging_basis: Optional[str] = None,
    seq: int = 0,
    boot: str = "",
    age_ms: Optional[int] = None,
) -> dict[str, Any]:
    return {
        "type": "battery",
        "v": 1,
        "seq": int(seq),
        "boot": str(boot),
        "status": status if status in ("ok", "stale", "unknown") else "unknown",
        "percent": percent,
        "percent_state": percent_state if percent_state in VALID_PERCENT_STATES else "unknown",
        "voltage_v": voltage_v,
        "warning": int(warning) if warning in (0, 1, 2) else 0,
        "charging": charging if isinstance(charging, bool) else None,
        "charging_source": charging_source if charging_source in VALID_CHARGING_SOURCES else "none",
        "charging_basis": charging_basis if charging_basis in VALID_CHARGING_BASES else None,
        "age_ms": age_ms,
    }


def normalize_battery_payload(raw: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Validate and normalize an incoming v1 battery payload; never coerce None to 0."""
    if not isinstance(raw, dict):
        return None
    if raw.get("v") != 1:
        return None

    status = str(raw.get("status", "unknown")).strip().lower()
    if status not in ("ok", "stale", "unknown"):
        return None

    seq_raw = raw.get("seq", 0)
    try:
        seq = int(seq_raw)
    except (TypeError, ValueError):
        return None
    boot = str(raw.get("boot", "") or "").strip()

    if status != "ok":
        return make_battery_payload(status=status, seq=seq, boot=boot)

    raw_pct = raw.get("percent")
    percent: Optional[int] = None
    if raw_pct is not None and not isinstance(raw_pct, bool):
        try:
            p_float = float(raw_pct)
            if p_float == p_float:  # not NaN
                percent = max(0, min(100, int(round(p_float))))
        except (TypeError, ValueError):
            percent = None

    raw_v = raw.get("voltage_v")
    voltage_v: Optional[float] = None
    if raw_v is not None and not isinstance(raw_v, bool):
        try:
            v_float = float(raw_v)
            if v_float == v_float and v_float >= 0.0:
                voltage_v = round(v_float, 3)
        except (TypeError, ValueError):
            voltage_v = None

    raw_warn = raw.get("warning", 0)
    warning = int(raw_warn) if isinstance(raw_warn, int) and not isinstance(raw_warn, bool) and raw_warn in (0, 1, 2) else 0

    raw_charging = raw.get("charging")
    charging = raw_charging if isinstance(raw_charging, bool) else None

    p_state = str(raw.get("percent_state", "unknown")).strip().lower()
    if p_state not in VALID_PERCENT_STATES:
        p_state = "unknown"

    c_source = str(raw.get("charging_source", "none")).strip().lower()
    if c_source not in VALID_CHARGING_SOURCES:
        c_source = "none"

    c_basis_raw = raw.get("charging_basis")
    c_basis = str(c_basis_raw).strip().lower() if isinstance(c_basis_raw, str) else None
    if c_basis not in VALID_CHARGING_BASES:
        c_basis = None

    return make_battery_payload(
        status="ok",
        percent=percent,
        percent_state=p_state,
        voltage_v=voltage_v,
        warning=warning,
        charging=charging,
        charging_source=c_source,
        charging_basis=c_basis,
        seq=seq,
        boot=boot,
        age_ms=0,
    )


class BatteryMonitor:
    """Subscribes to Pi 5 battery MQTT topic, tracks staleness, and feeds ws_server."""

    def __init__(
        self,
        *,
        ws_server: Any = None,
        on_battery: Optional[Callable[[dict[str, Any]], None]] = None,
        broker_host: str = "127.0.0.1",
        broker_port: int = 1883,
        topic: str = BATTERY_TOPIC,
        online_topic: str = BATTERY_ONLINE_TOPIC,
        stale_timeout_s: float = 5.0,
        rebroadcast_interval_s: float = 1.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ws_server = ws_server
        self._on_battery = on_battery
        self.broker_host = str(broker_host)
        self.broker_port = int(broker_port)
        self.topic = str(topic)
        self.online_topic = str(online_topic)
        self.stale_timeout_s = float(stale_timeout_s)
        self.rebroadcast_interval_s = float(rebroadcast_interval_s)
        self._clock = clock

        self._lock = threading.Lock()
        self._latest: dict[str, Any] = make_battery_payload(status="unknown")
        self._last_rx_mono: Optional[float] = None
        self._last_boot: str = ""
        self._last_seq: Optional[int] = None
        self._is_stale: bool = False
        self._has_ever_received: bool = False

        self._client: Any = None
        self._stop_event = threading.Event()
        self._watchdog_thread: Optional[threading.Thread] = None
        self._started = False

    def _emit(self, payload: dict[str, Any]) -> None:
        snap = dict(payload)
        if self.ws_server is not None and hasattr(self.ws_server, "send_battery"):
            try:
                self.ws_server.send_battery(snap)
            except Exception as exc:
                print(f"[BatteryMonitor] Warning sending battery to WS: {exc}")
        if self._on_battery is not None:
            try:
                self._on_battery(snap)
            except Exception as exc:
                print(f"[BatteryMonitor] Warning in on_battery callback: {exc}")

    def get_snapshot(self) -> dict[str, Any]:
        now = self._clock()
        with self._lock:
            snap = dict(self._latest)
            if self._last_rx_mono is not None and snap.get("status") == "ok":
                age_s = max(0.0, now - self._last_rx_mono)
                if age_s > self.stale_timeout_s:
                    return make_battery_payload(
                        status="stale",
                        seq=snap.get("seq", 0),
                        boot=snap.get("boot", ""),
                        age_ms=int(age_s * 1000.0),
                    )
                snap["age_ms"] = int(age_s * 1000.0)
            return snap

    def handle_mqtt_message(self, topic: str, payload_bytes: bytes, retain: bool = False) -> bool:
        """Process an incoming MQTT message (also directly callable from unit tests)."""
        if retain is True:
            return False

        if topic == self.online_topic:
            text = payload_bytes.decode("utf-8", errors="ignore").strip()
            if text == "0":
                self.mark_stale(reason="lwt_offline")
                return True
            return False

        if topic != self.topic:
            return False

        try:
            raw = json.loads(payload_bytes.decode("utf-8", errors="strict"))
        except Exception:
            return False

        normalized = normalize_battery_payload(raw)
        if normalized is None:
            return False

        now = self._clock()
        with self._lock:
            boot = normalized["boot"]
            seq = normalized["seq"]
            if self._last_boot and boot and boot != self._last_boot:
                # ESP32 rebooted: reset sequence tracking
                self._last_seq = None
            elif self._last_seq is not None and seq < self._last_seq:
                # Sequence wrapped/restarted
                self._last_seq = None

            self._last_boot = boot or self._last_boot
            self._last_seq = seq
            self._last_rx_mono = now
            self._has_ever_received = True
            self._is_stale = (normalized["status"] != "ok")
            normalized["age_ms"] = 0
            self._latest = dict(normalized)
            to_emit = dict(normalized)

        self._emit(to_emit)
        return True

    def mark_stale(self, reason: str = "timeout") -> None:
        now = self._clock()
        with self._lock:
            age_ms = (
                int(max(0.0, now - self._last_rx_mono) * 1000.0)
                if self._last_rx_mono is not None
                else None
            )
            stale_payload = make_battery_payload(
                status="stale",
                seq=self._latest.get("seq", 0),
                boot=self._last_boot,
                age_ms=age_ms,
            )
            self._latest = stale_payload
            self._is_stale = True
            to_emit = dict(stale_payload)
        self._emit(to_emit)

    def tick_watchdog(self) -> None:
        """Single watchdog step: rebroadcast fresh snapshot or transition to stale."""
        now = self._clock()
        to_emit: Optional[dict[str, Any]] = None
        with self._lock:
            if not self._has_ever_received or self._last_rx_mono is None:
                return
            age_s = max(0.0, now - self._last_rx_mono)
            if age_s > self.stale_timeout_s:
                if not self._is_stale:
                    self._is_stale = True
                    stale_payload = make_battery_payload(
                        status="stale",
                        seq=self._latest.get("seq", 0),
                        boot=self._last_boot,
                        age_ms=int(age_s * 1000.0),
                    )
                    self._latest = stale_payload
                    to_emit = dict(stale_payload)
            elif self._latest.get("status") == "ok":
                rebroadcast = dict(self._latest)
                rebroadcast["age_ms"] = int(age_s * 1000.0)
                self._latest = rebroadcast
                to_emit = dict(rebroadcast)

        if to_emit is not None:
            self._emit(to_emit)

    def _watchdog_loop(self) -> None:
        while not self._stop_event.wait(self.rebroadcast_interval_s):
            self.tick_watchdog()

    def start(self) -> None:
        with self._lock:
            if self._started:
                return
            self._started = True
            self._stop_event.clear()

        # Seed ws_server with initial unknown snapshot
        if self.ws_server is not None and hasattr(self.ws_server, "send_battery"):
            self.ws_server.send_battery(self.get_snapshot())

        try:
            import paho.mqtt.client as mqtt  # type: ignore

            try:
                client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
            except AttributeError:
                client = mqtt.Client()

            def _on_connect(client_obj, userdata, flags, rc=0, properties=None):
                failed = getattr(rc, "is_failure", False) or (isinstance(rc, int) and rc != 0)
                if failed:
                    return
                client_obj.subscribe(self.topic, qos=0)
                client_obj.subscribe(self.online_topic, qos=1)

            def _on_message(client_obj, userdata, msg):
                self.handle_mqtt_message(
                    msg.topic,
                    msg.payload,
                    retain=bool(getattr(msg, "retain", False)),
                )

            client.on_connect = _on_connect
            client.on_message = _on_message
            self._client = client
            client.connect_async(self.broker_host, self.broker_port, keepalive=60)
            client.loop_start()
        except Exception as exc:
            print(f"[BatteryMonitor] Warning starting MQTT subscriber: {exc}")

        self._watchdog_thread = threading.Thread(
            target=self._watchdog_loop,
            name="BatteryWatchdogThread",
            daemon=True,
        )
        self._watchdog_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        with self._lock:
            client = self._client
            self._client = None
            self._started = False
        if client is not None:
            try:
                client.loop_stop()
                client.disconnect()
            except Exception:
                pass
        if self._watchdog_thread is not None:
            self._watchdog_thread.join(timeout=1.5)
            self._watchdog_thread = None


class LowBatteryAnnouncer:
    """State machine phát cảnh báo giọng nói khi pin <= 20%, chống nhiễu sụt áp & chống spam."""

    def __init__(
        self,
        *,
        threshold_percent: int = 20,
        reset_percent: int = 25,
        confirm_samples: int = 3,
        cooldown_s: float = 180.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.threshold_percent = int(threshold_percent)
        self.reset_percent = max(self.threshold_percent + 1, int(reset_percent))
        self.confirm_samples = max(1, int(confirm_samples))
        self.cooldown_s = max(1.0, float(cooldown_s))
        self._clock = clock
        self._lock = threading.Lock()
        self._low_streak: int = 0
        self._last_announced_mono: Optional[float] = None

    @staticmethod
    def format_message(percent: int) -> str:
        pct = max(0, min(100, int(percent)))
        return (
            f"Dạ, pin của Adam đang yếu, chỉ còn {pct} phần trăm. "
            "Anh chị vui lòng cắm sạc giúp em nhé ạ!"
        )

    def should_announce(self, payload: dict[str, Any], *, busy: bool = False) -> Optional[int]:
        """Trả về phần trăm pin cần phát báo nếu đủ điều kiện, ngược lại trả None."""
        if not isinstance(payload, dict):
            return None
        if payload.get("status") != "ok":
            return None
        percent = payload.get("percent")
        if not isinstance(percent, int) or isinstance(percent, bool):
            return None
        p_state = str(payload.get("percent_state") or "unknown").lower()
        charging = payload.get("charging") is True

        now = self._clock()
        with self._lock:
            if charging or percent >= self.reset_percent:
                self._low_streak = 0
                self._last_announced_mono = None
                return None

            if p_state not in ("live", "held"):
                return None

            if percent <= self.threshold_percent:
                self._low_streak += 1
            else:
                self._low_streak = 0
                return None

            if self._low_streak < self.confirm_samples:
                return None
            if busy:
                return None
            if (
                self._last_announced_mono is not None
                and (now - self._last_announced_mono) < self.cooldown_s
            ):
                return None

            self._last_announced_mono = now
            return percent
