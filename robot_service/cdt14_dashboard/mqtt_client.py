"""Phase 2 Read-Only MQTT Telemetry Client (targeted topics, real vision/battery schemas)."""

from __future__ import annotations

import json
import secrets
import threading
import time
from typing import Any, Callable

from .state import StateStore

SUBSCRIBED_TOPICS = (
    ("robot/system/#", 0),
    ("robot/vision/#", 0),
    ("robot/audio/status", 0),
    ("robot/audio/ack", 0),
    ("robot/audio/control/state", 0),
)


def handle_mqtt_message(
    topic: str,
    payload_bytes: bytes,
    state: StateStore,
    on_log: Callable[[str, str, str], None] | None = None,
) -> None:
    """Pure parser for robot telemetry MQTT messages -> atomic StateStore updates."""
    # Never decode heavy audio WAV payloads
    if topic == "robot/audio/input" or topic == "robot/audio/output":
        return

    text = payload_bytes.decode("utf-8", errors="replace").strip()

    if topic == "robot/system/battery/online":
        offline = text in ("0", "false", "offline")
        state.set_battery_lwt_offline(offline)
        if offline and on_log:
            on_log("ESP32", "WARN", "MQTT LWT: robot/system/battery/online = 0")
        return

    try:
        data: Any = json.loads(text)
    except Exception:
        return
    if not isinstance(data, dict):
        return

    if topic == "robot/system/battery":
        state.mark_rx("battery")
        state.set_battery_lwt_offline(False)
        bat_upd: dict[str, Any] = {
            "v": round(float(data["voltage_v"]), 2) if data.get("voltage_v") is not None else None,
            "pct": int(round(float(data["percent"]))) if data.get("percent") is not None else None,
            "charging": bool(data["charging"]) if data.get("charging") is not None else None,
            "percent_state": str(data.get("percent_state") or ("ok" if data.get("percent") is not None else "unknown")),
        }
        state.update_section("battery", bat_upd)

    elif topic == "robot/system/pi_health":
        pi_upd: dict[str, Any] = {}
        if data.get("cpu_pct") is not None:
            pi_upd["cpu_pct"] = int(round(float(data["cpu_pct"])))
        if data.get("temp_c") is not None:
            pi_upd["temp_c"] = round(float(data["temp_c"]), 1)
        if pi_upd:
            state.mark_rx("pi5")
            state.update_section("health", pi_upd, subsection="pi5")

    elif topic == "robot/vision/detections":
        # R6: Match real Computer_vision_1/emotion_detection.py payload (no fabricated bbox)
        state.mark_rx("vision")
        faces: list[dict[str, Any]] = []
        if data.get("face_detected"):
            face_item: dict[str, Any] = {
                "identity": str(data.get("name") or ""),
                "id_score": float(data.get("identity_score") or 0.0),
                "emotion": str(data.get("emotion") or "neutral"),
                "emo_score": float(data.get("emotion_confidence") or 0.0),
                "gaze": str(data.get("gaze") or ""),
            }
            if isinstance(data.get("bbox"), list) and len(data["bbox"]) == 4:
                face_item["bbox"] = data["bbox"]
            elif data.get("face_x") is not None and data.get("face_y") is not None:
                # Real emotion_detection publishes normalized center (face_x, face_y)
                face_item["point"] = [float(data["face_x"]), float(data["face_y"])]
            faces.append(face_item)
        vis_upd: dict[str, Any] = {"faces": faces}
        if data.get("captured_at_ms") is not None:
            vis_upd["frame_ts"] = str(data["captured_at_ms"])
        if data.get("fps") is not None:
            vis_upd["fps"] = round(float(data["fps"]), 1)
        state.update_section("vision", vis_upd)

    elif topic == "robot/vision/person_boxes":
        # R6: Real emotion_detection.py publishes target_box, confidence, is_active, captured_at_ms
        state.mark_rx("vision")
        persons: list[dict[str, Any]] = []
        tbox = data.get("target_box")
        if isinstance(tbox, list) and len(tbox) == 4 and data.get("is_active", True):
            persons.append({
                "id": "target",
                "bbox": [float(v) for v in tbox],
                "score": float(data.get("confidence") or 0.0),
            })
        elif isinstance(data.get("persons"), list):
            persons = data["persons"]
        vis_upd = {"persons": persons}
        if data.get("captured_at_ms") is not None:
            vis_upd["frame_ts"] = str(data["captured_at_ms"])
        if data.get("fps") is not None:
            vis_upd["fps"] = round(float(data["fps"]), 1)
        state.update_section("vision", vis_upd)

    elif topic == "robot/audio/control/state":
        state.mark_rx("audio")
        aud_upd = {
            k: data[k]
            for k in ("mic", "speaker", "volume", "vad_threshold_dbfs", "vad_state", "mic_level", "spk_level")
            if k in data
        }
        if aud_upd:
            state.update_section("audio", aud_upd)

    elif topic in ("robot/audio/status", "robot/audio/ack"):
        state.mark_rx("audio")
        if topic == "robot/audio/ack" and on_log:
            on_log("AUDIO", "INFO", f"audio/ack: {data.get('status')} id={data.get('message_id', '-')}")


class MqttTelemetryClient:
    """Non-blocking paho-mqtt client (read-only in P2, publishes robot/audio/control in P4)."""

    def __init__(
        self,
        host: str,
        port: int,
        state: StateStore,
        on_log: Callable[[str, str, str], None] | None = None,
        *,
        read_only: bool = False,
    ) -> None:
        self.host = host
        self.port = port
        self.state = state
        self._on_log = on_log
        self.read_only = read_only
        self._client: Any = None
        self._msg_times: list[float] = []
        self._lock = threading.Lock()

    def publish_audio_control(self, cmd: str, value: Any, req_id: str = "") -> bool:
        """Publish Spec §6.2 command to robot/audio/control (QoS 1). Blocked in read_only mode."""
        if self.read_only or self._client is None:
            return False
        payload = json.dumps({"cmd": str(cmd), "value": value, "req_id": str(req_id)}, separators=(",", ":"))
        try:
            info = self._client.publish("robot/audio/control", payload, qos=1, retain=False)
            return getattr(info, "rc", 1) == 0
        except Exception:
            return False

    def start(self) -> None:
        try:
            import paho.mqtt.client as mqtt
        except Exception as exc:
            if self._on_log:
                self._on_log("SYS", "ERR", f"paho-mqtt unavailable: {exc}")
            return

        cid = f"cdt14_dashboard_ro_{secrets.token_hex(3)}"
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cid)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        self._client = client
        try:
            client.connect_async(self.host, self.port, keepalive=30)
            client.loop_start()
        except Exception as exc:
            if self._on_log:
                self._on_log("SYS", "WARN", f"MQTT connect failed ({self.host}:{self.port}): {exc}")

    def stop(self) -> None:
        if self._client is not None:
            try:
                self._client.loop_stop()
                self._client.disconnect()
            except Exception:
                pass
            self._client = None

    def _on_connect(self, client: Any, _userdata: Any, _flags: Any, reason_code: Any, _props: Any = None) -> None:
        ok = (reason_code == 0) or (getattr(reason_code, "value", 1) == 0)
        self.state.update_section("health", {"connected": ok}, subsection="mqtt")
        if ok:
            client.subscribe(list(SUBSCRIBED_TOPICS))
            if self._on_log:
                self._on_log("SYS", "INFO", f"MQTT connected to {self.host}:{self.port}")

    def _on_disconnect(self, _client: Any, _userdata: Any, _flags: Any, _reason: Any, _props: Any = None) -> None:
        self.state.update_section("health", {"connected": False}, subsection="mqtt")

    def _on_message(self, _client: Any, _userdata: Any, msg: Any) -> None:
        now = time.monotonic()
        with self._lock:
            self._msg_times.append(now)
            cutoff = now - 1.0
            while self._msg_times and self._msg_times[0] < cutoff:
                self._msg_times.pop(0)
            rate = len(self._msg_times)
        self.state.update_section("health", {"msg_s": rate}, subsection="mqtt")
        handle_mqtt_message(msg.topic, msg.payload, self.state, on_log=self._on_log)
