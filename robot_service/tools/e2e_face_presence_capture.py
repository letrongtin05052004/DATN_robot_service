"""Bounded read-only face/status observer; never stores full incoming payloads."""

import argparse
import json
import math
from pathlib import Path
import sys
import threading
import time
from urllib.request import urlopen

import paho.mqtt.client as mqtt


VISION_FIELDS = {"face_detected", "face_count", "captured_at_ms", "gaze_updated"}
STATUS_FIELDS = {
    "face_detected", "conversation_active", "is_robot_speaking", "is_processing",
    "current_audio_message_id",
    "speaking", "thinking", "audio_queue_count",
}


def whitelist(payload, fields, received_at):
    result = {"received_at": received_at}
    if not isinstance(payload, dict):
        return result
    for key in fields:
        value = payload.get(key)
        if key not in payload:
            continue
        if isinstance(value, bool) or value is None:
            result[key] = value
        elif isinstance(value, (int, float)) and math.isfinite(value):
            result[key] = value
        elif key == "current_audio_message_id" and isinstance(value, str):
            result[key] = value[:256]
    return result


def self_check():
    payload = {
        "face_detected": True, "face_count": 1, "captured_at_ms": 123,
        "gaze_updated": True, "conversation_active": True,
        "is_robot_speaking": False, "is_processing": False,
        "speaking": False, "thinking": False, "audio_queue_count": 0,
        "current_audio_message_id": "segment_1", "name": "PRIVATE",
        "emotion": "PRIVATE", "landmarks": ["PRIVATE"], "image": "PRIVATE",
        "fullpayload": {"secret": "PRIVATE"},
    }
    vision = whitelist(payload, VISION_FIELDS, 1.0)
    status = whitelist(payload, STATUS_FIELDS, 1.0)
    assert set(vision) == VISION_FIELDS | {"received_at"}
    assert set(status) == STATUS_FIELDS | {"received_at"}
    assert "PRIVATE" not in json.dumps([vision, status])
    assert whitelist({"face_count": {"name": "PRIVATE"}}, VISION_FIELDS, 1) == {"received_at": 1}
    assert whitelist({"face_count": float("nan")}, VISION_FIELDS, 1) == {"received_at": 1}
    print("self-check OK")


def capture(args):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    connected = threading.Event()
    errors = []
    stopping = threading.Event()
    args.outdir.mkdir(parents=True, exist_ok=True)
    # Exclusive files preserve earlier evidence; choose a new outdir for each run.
    with (args.outdir / "vision.jsonl").open("x", encoding="utf-8") as vision_file, \
         (args.outdir / "status.jsonl").open("x", encoding="utf-8") as status_file:
        def on_connect(client, userdata, flags, reason_code, properties):
            if reason_code != 0:
                errors.append("MQTT connection refused")
            else:
                rc, _ = client.subscribe("robot/vision/detections", qos=0)
                if rc != mqtt.MQTT_ERR_SUCCESS:
                    errors.append("MQTT subscribe failed")
                else:
                    connected.set()

        def on_disconnect(client, userdata, flags, reason_code, properties):
            if not stopping.is_set():
                errors.append("MQTT disconnected during capture")

        def on_message(client, userdata, message):
            try:
                if len(message.payload) > 1024 * 1024:
                    errors.append("Vision payload exceeds 1 MiB")
                    return
                record = whitelist(json.loads(message.payload), VISION_FIELDS, time.time())
                vision_file.write(json.dumps(record, allow_nan=False) + "\n")
                vision_file.flush()
            except (ValueError, UnicodeError, OSError):
                errors.append("Vision decode/write failed")

        client.on_connect = on_connect
        client.on_disconnect = on_disconnect
        client.on_message = on_message
        client.connect_timeout = 5
        try:
            client.connect(args.broker, 1883, keepalive=30)
            client.loop_start()
            if not connected.wait(timeout=5) or errors:
                raise RuntimeError(errors[0] if errors else "MQTT connection timeout")
            deadline = time.monotonic() + args.seconds
            while time.monotonic() < deadline:
                if errors:
                    raise RuntimeError(errors[0])
                tick = time.monotonic()
                with urlopen("http://127.0.0.1:8008/status", timeout=min(1, deadline - tick)) as response:
                    body = response.read(1024 * 1024 + 1)
                if len(body) > 1024 * 1024:
                    raise RuntimeError("Status exceeds 1 MiB")
                record = whitelist(json.loads(body), STATUS_FIELDS, time.time())
                status_file.write(json.dumps(record, allow_nan=False) + "\n")
                status_file.flush()
                time.sleep(max(0, min(tick + 1, deadline) - time.monotonic()))
            if errors:
                raise RuntimeError(errors[0])
        finally:
            stopping.set()
            client.disconnect()
            client.loop_stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--outdir", type=Path)
    parser.add_argument("--broker", default="192.168.1.121")
    parser.add_argument("--self-check", action="store_true")
    args = parser.parse_args()
    if args.self_check:
        self_check()
        return 0
    if not math.isfinite(args.seconds) or not 1 <= args.seconds <= 3600:
        parser.error("--seconds must be finite and between 1 and 3600")
    if args.outdir is None:
        parser.error("--outdir required for capture")
    try:
        capture(args)
    except KeyboardInterrupt:
        print("Capture interrupted", file=sys.stderr)
        return 130
    except Exception as exc:
        # Do not echo payloads, URLs or connection credentials from exception text.
        print(f"Capture failed ({type(exc).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
