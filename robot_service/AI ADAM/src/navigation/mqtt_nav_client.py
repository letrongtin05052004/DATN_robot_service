"""MQTT Navigation & Identity-Pin Client for `AI ADAM` Backend.

Publishes non-retained QoS 1 commands to:
- `robot/navigation/goal`
- `robot/navigation/cancel`
- `robot/vision/identity/pin`
and buffers incoming `robot/navigation/status` and `robot/vision/identity/pin_status`
events into thread-safe queues for deterministic single-thread coordinator consumption.
"""

from __future__ import annotations

import json
import queue
import threading
import time
from typing import Any, Callable, Optional
import uuid

import paho.mqtt.client as mqtt


class MqttNavClient:
    """Thread-safe MQTT bridge for navigation goals/cancels and owner face-pin leases."""

    def __init__(
        self,
        *,
        broker_host: str = "127.0.0.1",
        broker_port: int = 1883,
        goal_topic: str = "robot/navigation/goal",
        cancel_topic: str = "robot/navigation/cancel",
        status_topic: str = "robot/navigation/status",
        pin_topic: str = "robot/vision/identity/pin",
        pin_status_topic: str = "robot/vision/identity/pin_status",
        face_turn_topic: str = "robot/navigation/face_turn",
        face_turn_cancel_topic: str = "robot/navigation/face_turn_cancel",
        face_turn_status_topic: str = "robot/navigation/face_turn_status",
        motor_busy_topic: str = "robot/audio/motor_busy",
        control_mode_topic: str = "robot/system/control_mode",
        publish_override: Optional[Callable[[str, dict[str, Any]], bool]] = None,
    ) -> None:
        self.broker_host = str(broker_host)
        self.broker_port = int(broker_port)
        self.goal_topic = goal_topic
        self.cancel_topic = cancel_topic
        self.status_topic = status_topic
        self.pin_topic = pin_topic
        self.pin_status_topic = pin_status_topic
        self.face_turn_topic = face_turn_topic
        self.face_turn_cancel_topic = face_turn_cancel_topic
        self.face_turn_status_topic = face_turn_status_topic
        self.motor_busy_topic = motor_busy_topic
        self.control_mode_topic = control_mode_topic
        self._publish_override = publish_override

        self._status_queue: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=256)
        self._pin_status_queue: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=128)
        self._face_status_queue: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=128)
        self._control_mode: str = "AUTO"
        self._client: Optional[mqtt.Client] = None
        self._connected = threading.Event()
        self._started = False
        self._lock = threading.Lock()

    def get_control_mode(self) -> str:
        with self._lock:
            return self._control_mode

    def inject_control_mode(self, mode: str) -> None:
        norm = str(mode or "").strip().upper()
        if norm in ("MANUAL", "AUTO"):
            with self._lock:
                self._control_mode = norm

    def start(self) -> None:
        if self._publish_override is not None:
            self._connected.set()
            return
        with self._lock:
            if self._started:
                return
            try:
                client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
            except AttributeError:
                client = mqtt.Client()

            def _on_connect(client_obj, userdata, flags, rc=0, properties=None):
                failed = getattr(rc, "is_failure", False) or (
                    isinstance(rc, int) and rc != 0
                )
                if failed:
                    return
                self._connected.set()
                client_obj.subscribe(self.status_topic, qos=1)
                client_obj.subscribe(self.pin_status_topic, qos=1)
                client_obj.subscribe(self.face_turn_status_topic, qos=1)
                client_obj.subscribe(self.control_mode_topic, qos=1)

            def _on_disconnect(client_obj, userdata, *args):
                self._connected.clear()

            def _on_message(client_obj, userdata, msg):
                if msg.topic == self.control_mode_topic:
                    try:
                        data = json.loads(msg.payload.decode("utf-8", errors="strict"))
                    except Exception:
                        return
                    if isinstance(data, dict) and data.get("mode"):
                        self.inject_control_mode(str(data["mode"]))
                    return
                if getattr(msg, "retain", False) is True:
                    return
                try:
                    data = json.loads(msg.payload.decode("utf-8", errors="strict"))
                except Exception:
                    return
                if not isinstance(data, dict):
                    return
                if msg.topic == self.status_topic:
                    self.inject_nav_status(data)
                elif msg.topic == self.pin_status_topic:
                    self.inject_pin_status(data)
                elif msg.topic == self.face_turn_status_topic:
                    self.inject_face_turn_status(data)

            client.on_connect = _on_connect
            client.on_disconnect = _on_disconnect
            client.on_message = _on_message
            self._client = client
            self._started = True
            try:
                client.connect_async(self.broker_host, self.broker_port, 60)
                client.loop_start()
            except Exception as exc:
                print(f"[NavMQTT] Warning starting MQTT client: {exc}")

    def stop(self) -> None:
        with self._lock:
            client = self._client
            self._client = None
            self._started = False
            self._connected.clear()
        if client is not None:
            try:
                client.loop_stop()
                client.disconnect()
            except Exception:
                pass

    def _publish_json(self, topic: str, payload: dict[str, Any]) -> bool:
        if self._publish_override is not None:
            return bool(self._publish_override(topic, dict(payload)))
        client = self._client
        if client is None:
            return False
        try:
            info = client.publish(
                topic,
                json.dumps(payload, ensure_ascii=False),
                qos=1,
                retain=False,
            )
            return info.rc == mqtt.MQTT_ERR_SUCCESS
        except Exception as exc:
            print(f"[NavMQTT] Publish error on {topic}: {exc}")
            return False

    def inject_nav_status(self, payload: dict[str, Any]) -> None:
        """Enqueue a navigation status event (used by MQTT callback and unit tests)."""
        try:
            self._status_queue.put_nowait(dict(payload))
        except queue.Full:
            try:
                self._status_queue.get_nowait()
                self._status_queue.put_nowait(dict(payload))
            except queue.Empty:
                pass

    def inject_pin_status(self, payload: dict[str, Any]) -> None:
        try:
            self._pin_status_queue.put_nowait(dict(payload))
        except queue.Full:
            try:
                self._pin_status_queue.get_nowait()
                self._pin_status_queue.put_nowait(dict(payload))
            except queue.Empty:
                pass

    def inject_face_turn_status(self, payload: dict[str, Any]) -> None:
        try:
            self._face_status_queue.put_nowait(dict(payload))
        except queue.Full:
            try:
                self._face_status_queue.get_nowait()
                self._face_status_queue.put_nowait(dict(payload))
            except queue.Empty:
                pass

    def drain_face_turn_statuses(self) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        while True:
            try:
                events.append(self._face_status_queue.get_nowait())
            except queue.Empty:
                break
        return events

    def publish_face_turn(
        self,
        *,
        req_id: str,
        delta_yaw_rad: float,
        ts_ms: int,
        reason: str = "face_align",
    ) -> bool:
        payload = {
            "req_id": str(req_id),
            "delta_yaw_rad": round(float(delta_yaw_rad), 5),
            "ts_ms": int(ts_ms),
            "reason": str(reason),
        }
        return self._publish_json(self.face_turn_topic, payload)

    def publish_face_turn_cancel(self, *, reason: str = "cancel", ts_ms: Optional[int] = None) -> bool:
        payload = {
            "reason": str(reason),
            "ts_ms": int(time.time() * 1000) if ts_ms is None else int(ts_ms),
        }
        return self._publish_json(self.face_turn_cancel_topic, payload)

    def publish_motor_busy(self, *, busy: bool, tail_s: float = 0.30, ts_ms: Optional[int] = None) -> bool:
        payload = {
            "busy": bool(busy),
            "tail_s": round(float(tail_s), 3),
            "ts_ms": int(time.time() * 1000) if ts_ms is None else int(ts_ms),
        }
        return self._publish_json(self.motor_busy_topic, payload)

    def drain_nav_statuses(self) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        while True:
            try:
                events.append(self._status_queue.get_nowait())
            except queue.Empty:
                break
        return events

    def drain_pin_statuses(self) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        while True:
            try:
                events.append(self._pin_status_queue.get_nowait())
            except queue.Empty:
                break
        return events

    def send_goal(
        self,
        *,
        goal_id: str,
        session_id: str,
        destination_id: str,
        map_id: str,
        mode: str = "guide",
        orientation_policy: Optional[str] = None,
        ttl_ms: int = 5000,
    ) -> tuple[bool, str]:
        req_id = f"req_{uuid.uuid4().hex[:10]}"
        orient = orientation_policy or (
            "waypoint_default" if destination_id == "home" else "face_user_180"
        )
        payload = {
            "v": 1,
            "request_id": req_id,
            "goal_id": goal_id,
            "session_id": session_id,
            "destination_id": destination_id,
            "map_id": map_id,
            "mode": mode,
            "orientation_policy": orient,
            "ts_ms": int(time.time() * 1000),
            "ttl_ms": int(ttl_ms),
        }
        return self._publish_json(self.goal_topic, payload), req_id

    def send_cancel(
        self,
        *,
        goal_id: str,
        session_id: str = "",
        reason: str = "user_cancel",
    ) -> tuple[bool, str]:
        req_id = f"cancel_{uuid.uuid4().hex[:10]}"
        payload = {
            "v": 1,
            "request_id": req_id,
            "goal_id": goal_id,
            "session_id": session_id,
            "reason": reason,
            "ts_ms": int(time.time() * 1000),
        }
        return self._publish_json(self.cancel_topic, payload), req_id

    def send_identity_pin(
        self,
        *,
        action: str,
        face_id: str,
        vision_epoch: str,
        session_id: str = "",
        lease_s: float = 120.0,
        purge: bool = False,
    ) -> tuple[bool, str]:
        req_id = f"pin_{uuid.uuid4().hex[:10]}"
        payload = {
            "request_id": req_id,
            "action": action,
            "face_id": face_id,
            "vision_epoch": vision_epoch,
            "session_id": session_id,
            "lease_s": float(lease_s),
            "purge": bool(purge),
        }
        return self._publish_json(self.pin_topic, payload), req_id
