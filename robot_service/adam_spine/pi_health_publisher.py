#!/usr/bin/env python3
"""Lightweight Raspberry Pi 5 health publisher -> MQTT `robot/system/pi_health`.

Reads CPU utilization from /proc/stat and SoC temperature from
/sys/class/thermal/thermal_zone0/temp, then publishes JSON every 2 seconds to
the local Mosquitto broker (127.0.0.1:1883).

Uses `paho.mqtt.client` when available, with a zero-dependency `mosquitto_pub`
CLI fallback so it works out of the box on any Raspberry Pi OS installation.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
from typing import Any, Callable

THERMAL_PATH = Path("/sys/class/thermal/thermal_zone0/temp")
PROC_STAT_PATH = Path("/proc/stat")
PROC_MEMINFO_PATH = Path("/proc/meminfo")
PROC_UPTIME_PATH = Path("/proc/uptime")
HWMON_ROOT = "/sys/class/hwmon"
_UNDERVOLTAGE_NOW_MASK = 0x1
_UNDERVOLTAGE_OCCURRED_MASK = 0x10000


def read_cpu_times(path: Path = PROC_STAT_PATH) -> tuple[int, int] | None:
    """Return (idle_jiffies, total_jiffies) from /proc/stat."""
    try:
        first = path.read_text(encoding="utf-8").splitlines()[0].split()
        if len(first) < 5 or first[0] != "cpu":
            return None
        vals = [int(v) for v in first[1:]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        return idle, sum(vals)
    except Exception:
        return None


def compute_cpu_pct(prev: tuple[int, int] | None, curr: tuple[int, int] | None) -> float | None:
    if prev is None or curr is None:
        return None
    d_idle = curr[0] - prev[0]
    d_total = curr[1] - prev[1]
    if d_total <= 0:
        return 0.0
    busy = max(0.0, min(100.0, 100.0 * (1.0 - d_idle / d_total)))
    return round(busy, 1)


def read_soc_temp_c(path: Path = THERMAL_PATH) -> float | None:
    """Return SoC temperature in degrees Celsius."""
    try:
        raw = float(path.read_text(encoding="utf-8").strip())
        # Linux thermal_zone reports millidegrees C (e.g. 52400 -> 52.4 C)
        return round(raw / 1000.0 if raw > 200.0 else raw, 1)
    except Exception:
        return None


def read_mem_pct(path: Path = PROC_MEMINFO_PATH) -> float | None:
    try:
        info: dict[str, int] = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2:
                info[parts[0].rstrip(":")] = int(parts[1])
        total = info.get("MemTotal", 0)
        avail = info.get("MemAvailable", info.get("MemFree", 0))
        if total <= 0:
            return None
        return round(max(0.0, min(100.0, 100.0 * (1.0 - avail / total))), 1)
    except Exception:
        return None


def read_uptime_s(path: Path = PROC_UPTIME_PATH) -> int | None:
    try:
        return int(float(path.read_text(encoding="utf-8").split()[0]))
    except Exception:
        return None


def parse_throttled_hex(raw: str) -> dict[str, Any]:
    """Parse `vcgencmd get_throttled` output (e.g. 'throttled=0x50005') into power flags."""
    empty: dict[str, Any] = {
        "throttled_hex": None,
        "undervoltage_now": None,
        "undervoltage_occurred": None,
    }
    if not isinstance(raw, str):
        return empty
    text = raw.strip()
    if "=" in text:
        text = text.split("=", 1)[1].strip()
    if not text.lower().startswith("0x"):
        return empty
    try:
        bits = int(text, 16)
    except ValueError:
        return empty
    return {
        "throttled_hex": hex(bits),
        "undervoltage_now": bool(bits & _UNDERVOLTAGE_NOW_MASK),
        "undervoltage_occurred": bool(bits & _UNDERVOLTAGE_OCCURRED_MASK),
    }


def read_power_throttled(
    hwmon_root: str = HWMON_ROOT,
    vcgencmd_runner: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Read Pi 5 undervoltage state: prefer rpi_volt hwmon, fallback to vcgencmd (0.5s timeout)."""
    root = Path(hwmon_root)
    if root.is_dir():
        try:
            for entry in sorted(root.iterdir()):
                name_file = entry / "name"
                alarm_file = entry / "in0_lcrit_alarm"
                if not name_file.is_file() or not alarm_file.is_file():
                    continue
                if name_file.read_text(encoding="utf-8").strip() != "rpi_volt":
                    continue
                raw_val = alarm_file.read_text(encoding="utf-8").strip()
                val = int(raw_val)
                return {
                    "throttled_hex": None,
                    "undervoltage_now": bool(val != 0),
                    "undervoltage_occurred": None,
                }
        except Exception:
            pass

    runner = vcgencmd_runner or subprocess.run
    try:
        res = runner(
            ["vcgencmd", "get_throttled"],
            capture_output=True,
            text=True,
            timeout=0.5,
            check=False,
        )
        if getattr(res, "returncode", 1) == 0:
            return parse_throttled_hex(str(getattr(res, "stdout", "")))
    except Exception:
        pass

    return {
        "throttled_hex": None,
        "undervoltage_now": None,
        "undervoltage_occurred": None,
    }


def build_payload(
    cpu_pct: float | None,
    temp_c: float | None,
    mem_pct: float | None,
    uptime_s: int | None,
    power: dict[str, Any] | None = None,
) -> dict:
    payload: dict = {"ts_ms": int(time.time() * 1000)}
    if cpu_pct is not None:
        payload["cpu_pct"] = cpu_pct
    if temp_c is not None:
        payload["temp_c"] = temp_c
    if mem_pct is not None:
        payload["mem_pct"] = mem_pct
    if uptime_s is not None:
        payload["uptime_s"] = uptime_s
    if isinstance(power, dict):
        for key in ("throttled_hex", "undervoltage_now", "undervoltage_occurred"):
            if power.get(key) is not None:
                payload[key] = power[key]
    return payload


def _make_publisher(host: str, port: int, topic: str) -> tuple[Callable[[str], bool], Callable[[], None]]:
    """Return (publish_fn, close_fn) using paho-mqtt if installed, else mosquitto_pub."""
    try:
        import paho.mqtt.client as mqtt  # type: ignore

        if hasattr(mqtt, "CallbackAPIVersion"):
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="adam_pi5_health")
        else:
            client = mqtt.Client(client_id="adam_pi5_health")
        client.connect_async(host, port, keepalive=30)
        client.loop_start()

        def _pub(msg: str) -> bool:
            info = client.publish(topic, msg, qos=0, retain=False)
            return info.rc == 0

        def _close() -> None:
            try:
                client.loop_stop()
                client.disconnect()
            except Exception:
                pass

        return _pub, _close
    except Exception:
        pass

    mosq_bin = shutil.which("mosquitto_pub")
    if not mosq_bin:
        raise RuntimeError("Neither paho-mqtt nor mosquitto_pub is available on this machine.")

    def _pub_cli(msg: str) -> bool:
        res = subprocess.run(
            [mosq_bin, "-h", host, "-p", str(port), "-t", topic, "-m", msg],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
            check=False,
        )
        return res.returncode == 0

    return _pub_cli, (lambda: None)


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish Raspberry Pi 5 CPU & SoC temp to MQTT.")
    parser.add_argument("--host", default="127.0.0.1", help="MQTT broker host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=1883, help="MQTT broker port (default: 1883)")
    parser.add_argument("--topic", default="robot/system/pi_health", help="MQTT topic")
    parser.add_argument("--interval", type=float, default=2.0, help="Publish interval in seconds (default: 2.0)")
    args = parser.parse_args()

    running = True

    def _stop(_sig: int, _frame: object) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    publish, close = _make_publisher(args.host, args.port, args.topic)
    print(f"[pi_health] Publishing to mqtt://{args.host}:{args.port}/{args.topic} every {args.interval:.1f}s", flush=True)

    prev_cpu = read_cpu_times()
    time.sleep(0.25)

    try:
        while running:
            curr_cpu = read_cpu_times()
            cpu_pct = compute_cpu_pct(prev_cpu, curr_cpu)
            prev_cpu = curr_cpu
            payload = build_payload(
                cpu_pct=cpu_pct,
                temp_c=read_soc_temp_c(),
                mem_pct=read_mem_pct(),
                uptime_s=read_uptime_s(),
                power=read_power_throttled(),
            )
            publish(json.dumps(payload, separators=(",", ":")))
            # Sleep in short slices so SIGTERM exits promptly
            deadline = time.monotonic() + max(0.5, args.interval)
            while running and time.monotonic() < deadline:
                time.sleep(min(0.25, max(0.0, deadline - time.monotonic())))
    finally:
        close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
