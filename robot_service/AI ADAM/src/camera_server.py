import threading
import time
import json
import inspect
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import sys
import base64
import uuid
import queue
from collections import OrderedDict
from typing import Any
import paho.mqtt.client as mqtt
from src import config
from src.user_affect import UserAffectStabilizer

# Cấu hình UTF-8 an toàn cho Windows console
if sys.platform.startswith('win'):
    try:
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        if hasattr(sys.stderr, 'reconfigure'):
            sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

def safe_print(msg: str):
    """In an toàn không bị lỗi charmap UnicodeEncodeError trên Windows."""
    try:
        print(msg)
    except Exception:
        try:
            print(msg.encode('ascii', errors='ignore').decode('ascii'))
        except Exception:
            pass


_SLOW_VISION_CALLBACK_MS = 100.0


def _trace_id(value: Any) -> str:
    """repr + cắt ngắn ID cho log: chống log injection, không lộ payload/text."""
    try:
        text = value if isinstance(value, str) else str(value)
    except Exception:
        text = "<unprintable>"
    return repr(text[:64])


# ID/status cho dòng log ACK legacy mà tools/e2e_la1_*.py parse bằng regex.
_ACK_LOG_ID_ALLOWED = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
)
_ACK_LOG_STATUSES = ("queued", "playing", "played", "skipped_muted", "failed", "cancelled")
_ASSISTANT_REF = None
_ASSISTANT_LOCK = threading.Lock()


def register_assistant(assistant) -> None:
    """Register live AdmissionAssistant instance for /internal/* control endpoints."""
    global _ASSISTANT_REF
    with _ASSISTANT_LOCK:
        _ASSISTANT_REF = assistant


def get_registered_assistant():
    with _ASSISTANT_LOCK:
        return _ASSISTANT_REF


def _ack_log_id(value) -> str:
    """ID an toàn cho log collector: chỉ [A-Za-z0-9_-]{1,128}.

    Sai/không phải str -> '<invalid-id>': chứa '>' '<' nên không khớp regex
    legacy của collector (id chỉ gồm chữ, số, gạch) và không thể chèn newline
    để giả dòng 'played'.
    """
    text = value if isinstance(value, str) else ""
    if 1 <= len(text) <= 128 and all(ch in _ACK_LOG_ID_ALLOWED for ch in text):
        return text
    return "<invalid-id>"


def _ack_log_status(value) -> str:
    """Status chỉ nhận 4 giá trị đã biết; khác -> 'unknown' (không chèn text lạ)."""
    text = value if isinstance(value, str) else ""
    return text if text in _ACK_LOG_STATUSES else "unknown"

# Trạng thái toàn cục của Avatar

STATE = {
    "smiling": False,
    "thinking": False,
    "speaking": False,
    "audio_version": 0,
    "audio_queue_count": 0,
    "camera_active": False,
    "error": "",
    "emotion": "neutral",
    "user_emotion": "neutral",
    "face_x": 0.0,
    "face_y": 0.0,
    "voice_query": "",
    "voice_query_envelope": None,
    "active_page": "settings",
    "conversation_active": False,
    "last_activity_ts": 0.0,
    "speaking_start_time": 0.0,
    "detected_name": "",
    "face_detected": False,
    "vision_epoch": "",
    "identity_status": "unavailable",
    "face_count": 0,
    "face_ids": [],
    "captured_at_ms": None,
    "last_packet_mono": 0.0,
    "navigation_active": False,
    "homing_active": False,
}


def set_conversation_active(active: bool, now: float | None = None) -> None:
    """Update STATE['conversation_active'] and stamp STATE['last_activity_ts']."""
    STATE["conversation_active"] = bool(active)
    STATE["last_activity_ts"] = float(time.time() if now is None else now)


def get_conversation_status() -> dict:
    """Read-only snapshot for GET /internal/ai/conversation."""
    return {
        "active": bool(STATE.get("conversation_active", False)),
        "last_activity_ts": float(STATE.get("last_activity_ts", 0.0) or 0.0),
    }

_NAV_UTTERANCE_QUEUE = []
_NAV_UTTERANCE_QUEUE_MAX = 16

_EMOTION_NET = None
_AFFECT_STABILIZER = UserAffectStabilizer(min_samples=3)
STATE_LOCK = threading.Lock()

AUDIO_DATA = b""
AUDIO_LOCK = threading.Lock()

AUDIO_QUEUE = []
AUDIO_QUEUE_LOCK = threading.Lock()

# Flag điều khiển các luồng chạy
_RUNNING = True
_CAMERA_THREAD = None
_SERVER_THREAD = None
_HTTP_SERVER = None
_CAP = None
_MQTT_CLIENT = None
_LAST_AUDIO_STATUS = None
_AUDIO_STATUS_LOCK = threading.Lock()
_LAST_CONVERSATION_STATE = None
_CONVERSATION_STATE_LOCK = threading.Lock()
_VISION_CALLBACKS = []
_VISION_CALLBACKS_LOCK = threading.Lock()

AUDIO_INPUT_QUEUE = []
AUDIO_INPUT_LOCK = threading.Lock()
AUDIO_INPUT_EVENT = threading.Event()
VOICE_QUERY_EVENT = threading.Event()


def register_vision_callback(callback):
    """Register a non-blocking consumer for normalized Pi vision payloads."""
    with _VISION_CALLBACKS_LOCK:
        if callback not in _VISION_CALLBACKS:
            _VISION_CALLBACKS.append(callback)


def unregister_vision_callback(callback):
    with _VISION_CALLBACKS_LOCK:
        if callback in _VISION_CALLBACKS:
            _VISION_CALLBACKS.remove(callback)


def _notify_vision_callbacks(payload):
    with _VISION_CALLBACKS_LOCK:
        callbacks = list(_VISION_CALLBACKS)
    for callback in callbacks:
        began_mono = time.monotonic()
        try:
            callback(dict(payload))
        except Exception as exc:
            safe_print(f"[Avatar MQTT] Vision callback error: {exc}")
        finally:
            elapsed_ms = (time.monotonic() - began_mono) * 1000.0
            if elapsed_ms >= _SLOW_VISION_CALLBACK_MS:
                safe_print(
                    f"[Avatar MQTT] Slow vision callback dur_ms={elapsed_ms:.2f} "
                    f"cb={_trace_id(getattr(callback, '__name__', callback))}"
                )

def push_audio_input(wav_bytes: bytes):
    if not wav_bytes:
        return
    with AUDIO_INPUT_LOCK:
        AUDIO_INPUT_QUEUE.append(wav_bytes)
        AUDIO_INPUT_EVENT.set()

def pop_audio_input():
    with AUDIO_INPUT_LOCK:
        if AUDIO_INPUT_QUEUE:
            item = AUDIO_INPUT_QUEUE.pop(0)
            if not AUDIO_INPUT_QUEUE:
                AUDIO_INPUT_EVENT.clear()
            return item
        AUDIO_INPUT_EVENT.clear()
    return None


def wait_audio_input(timeout: float = 0.05) -> bool:
    """Block until audio input is available or timeout expires."""
    return AUDIO_INPUT_EVENT.wait(timeout)


def wait_voice_query(timeout: float = 0.15) -> bool:
    """Block until a new voice query is published or timeout expires."""
    triggered = VOICE_QUERY_EVENT.wait(timeout)
    if triggered:
        VOICE_QUERY_EVENT.clear()
    return triggered


def flush_audio_input():
    with AUDIO_INPUT_LOCK:
        AUDIO_INPUT_QUEUE.clear()
        AUDIO_INPUT_EVENT.clear()


def has_pending_audio_input(min_bytes: int = 0) -> bool:
    with AUDIO_INPUT_LOCK:
        return any(len(packet) >= min_bytes for packet in AUDIO_INPUT_QUEUE)


def get_vision_snapshot() -> dict:
    """Return a consistent snapshot of the latest normalized vision identity state."""
    with STATE_LOCK:
        return {
            "face_detected": bool(STATE.get("face_detected", False)),
            "vision_epoch": str(STATE.get("vision_epoch", "")),
            "identity_status": str(STATE.get("identity_status", "unavailable")),
            "face_count": int(STATE.get("face_count", 0)),
            "face_ids": list(STATE.get("face_ids", [])),
            "captured_at_ms": STATE.get("captured_at_ms"),
            "last_packet_mono": float(STATE.get("last_packet_mono", 0.0)),
        }

def clear_audio_input_queue():
    with AUDIO_INPUT_LOCK:
        AUDIO_INPUT_QUEUE.clear()
        AUDIO_INPUT_EVENT.clear()


_AUDIO_PACKET_SEQ = 0
_AUDIO_PACKET_LOCK = threading.Lock()
_ACK_WAITERS = {}
_PLAYBACK_WAITERS = {}
_ACK_RESULTS = OrderedDict()
_ACK_RESULTS_MAX = 500
_ACK_LOCK = threading.Lock()
_LAST_PUBLISHED_MESSAGE_ID = None

def reserve_message_id(prefix: str = "adam_msg") -> str:
    """Sinh một message_id duy nhất cho một lượt phát audio.

    Dùng timestamp mili-giây + uuid4 hex để đảm bảo unique; subtitle và
    audio có thể chia sẻ cùng ID trước khi publish.
    """
    return f"{prefix}_{int(time.time()*1000)}_{uuid.uuid4().hex[:6]}"

_ACTIVE_PLAYING_SEGMENTS = set()
_ACTIVE_PLAYING_LOCK = threading.Lock()
_AUDIO_ACK_CALLBACKS = []
_AUDIO_ACK_CALLBACKS_LOCK = threading.Lock()

def register_audio_ack_callback(callback):
    """Đăng ký callback nhận thông báo audio ACK (message_id, status) thread-safe."""
    with _AUDIO_ACK_CALLBACKS_LOCK:
        if callback not in _AUDIO_ACK_CALLBACKS:
            _AUDIO_ACK_CALLBACKS.append(callback)

def unregister_audio_ack_callback(callback):
    """Hủy đăng ký callback audio ACK."""
    with _AUDIO_ACK_CALLBACKS_LOCK:
        if callback in _AUDIO_ACK_CALLBACKS:
            _AUDIO_ACK_CALLBACKS.remove(callback)

def _sanitize_duration_ms(duration_ms):
    """Chỉ chấp nhận duration_ms là số dương hữu hạn; ngược lại trả None."""
    if isinstance(duration_ms, bool):
        return None
    if not isinstance(duration_ms, (int, float)):
        return None
    try:
        if duration_ms <= 0:
            return None
    except TypeError:
        return None
    return duration_ms

def _callback_accepts_duration(cb) -> bool:
    """Xác định callback có nhận tham số duration_ms hay không.

    Dùng inspect.signature để chọn arity an toàn, tránh gọi callback hai lần
    khi bản thân callback raise TypeError nội bộ. Mặc định coi là 2 tham số
    nếu không thể introspect (ví dụ builtin/C callable).
    """
    try:
        sig = inspect.signature(cb)
    except (TypeError, ValueError):
        return False
    try:
        sig.bind(msg_id_placeholder := "", "", None)
    except TypeError:
        pass
    else:
        return True
    # Kiểm tra khả năng nhận 3 positional args, kể cả *args.
    try:
        sig.bind("", "", None)
    except TypeError:
        return False
    return True


def _notify_audio_ack_callbacks(msg_id: str, status: str, duration_ms=None):
    duration_ms = _sanitize_duration_ms(duration_ms)
    with _AUDIO_ACK_CALLBACKS_LOCK:
        callbacks = list(_AUDIO_ACK_CALLBACKS)
    for cb in callbacks:
        began_mono = time.monotonic()
        began_wall = time.time()
        try:
            if _callback_accepts_duration(cb):
                cb(msg_id, status, duration_ms)
            else:
                cb(msg_id, status)
        except Exception as exc:
            safe_print(f"[Avatar MQTT] Audio ACK callback error: {exc}")
        finally:
            elapsed_ms = (time.monotonic() - began_mono) * 1000.0
            safe_print(
                f"[Avatar MQTT] ACK callback begin_mono={began_mono:.3f} "
                f"begin_wall={began_wall:.3f} dur_ms={elapsed_ms:.2f} "
                f"id={_trace_id(_ack_log_id(msg_id))} status={_trace_id(_ack_log_status(status))}"
            )

def _on_audio_ack_status(msg_id, status, duration_ms=None):
    """Track active playing segments for mouth sync and notify callbacks."""
    duration_ms = _sanitize_duration_ms(duration_ms)
    with _ACTIVE_PLAYING_LOCK:
        if status == "playing":
            _ACTIVE_PLAYING_SEGMENTS.add(msg_id)
        elif status in {"played", "skipped_muted", "failed", "cancelled"}:
            _ACTIVE_PLAYING_SEGMENTS.discard(msg_id)
    _notify_audio_ack_callbacks(msg_id, status, duration_ms)

def is_any_segment_playing() -> bool:
    """Check if any audio segment is currently being played by Pi speaker."""
    with _ACTIVE_PLAYING_LOCK:
        return bool(_ACTIVE_PLAYING_SEGMENTS)

def clear_active_playing():
    """Force clear all active playing segments (for interrupt/disconnect cleanup)."""
    with _ACTIVE_PLAYING_LOCK:
        _ACTIVE_PLAYING_SEGMENTS.clear()

from collections import deque as _collections_deque

_CURRENT_TURN_SEGMENTS = []
_TURN_LOCK = threading.Lock()
_ACTIVE_TURN_GEN = 0
_ACTIVE_TURN_ID = ""
_BARGE_IN_CALLBACK = None
_FACE_ORIENT_TOGGLE_CALLBACK = None
_MOTOR_BUSY = False
_MOTOR_BUSY_UNTIL_MONO = 0.0
_MOTOR_BUSY_LOCK = threading.Lock()


def set_motor_busy(busy: bool, tail_s: float = 0.30, now_mono: float | None = None) -> None:
    """Mark motor rotation active; keeps motor_busy true for `tail_s` (default 300ms) after stop."""
    global _MOTOR_BUSY, _MOTOR_BUSY_UNTIL_MONO
    t_now = time.monotonic() if now_mono is None else float(now_mono)
    with _MOTOR_BUSY_LOCK:
        if busy:
            _MOTOR_BUSY = True
        else:
            if _MOTOR_BUSY:
                _MOTOR_BUSY_UNTIL_MONO = max(_MOTOR_BUSY_UNTIL_MONO, t_now + max(0.0, float(tail_s)))
            _MOTOR_BUSY = False


def is_motor_busy(now_mono: float | None = None) -> bool:
    """True while wheels are rotating for face-orient or within the post-stop acoustic tail."""
    t_now = time.monotonic() if now_mono is None else float(now_mono)
    with _MOTOR_BUSY_LOCK:
        return bool(_MOTOR_BUSY or (t_now < _MOTOR_BUSY_UNTIL_MONO))


def handle_vad_mqtt_payload(raw_payload, now_mono: float | None = None) -> bool:
    """Update STATE['vad_active'] and STATE['last_vad_mono'] from `robot/audio/vad` MQTT message."""
    t_now = time.monotonic() if now_mono is None else float(now_mono)
    try:
        if isinstance(raw_payload, (bytes, bytearray)):
            data = json.loads(raw_payload.decode("utf-8"))
        elif isinstance(raw_payload, str):
            data = json.loads(raw_payload)
        elif isinstance(raw_payload, dict):
            data = raw_payload
        else:
            return False
    except Exception:
        return False
    if not isinstance(data, dict) or "active" not in data:
        return False
    active = bool(data.get("active", False))
    with STATE_LOCK:
        STATE["vad_active"] = active
        STATE["last_vad_mono"] = t_now
    return True


def get_vad_state(now_mono: float | None = None, max_active_s: float = 8.0) -> tuple[bool, float]:
    """Read `(vad_active, last_vad_mono)`, auto-expiring stuck `vad_active=True` after `max_active_s`."""
    t_now = time.monotonic() if now_mono is None else float(now_mono)
    with STATE_LOCK:
        active = bool(STATE.get("vad_active", False))
        last_mono = float(STATE.get("last_vad_mono", 0.0) or 0.0)
        if active and (t_now - last_mono) >= float(max_active_s):
            STATE["vad_active"] = False
            active = False
        return active, last_mono
_ECHO_GUARD = None
_ECHO_RECOVERY_CALLBACK = None
_SEGMENT_TEXTS: dict[str, tuple[str, str]] = {}
_CANCELLED_TURN_IDS = _collections_deque(maxlen=128)
_LAST_AUDIO_WAS_BARGE_IN = False


def set_echo_guard(guard) -> None:
    """Register SelfEchoGuard instance for playing-ACK recording and STT filtering."""
    global _ECHO_GUARD
    _ECHO_GUARD = guard


def set_echo_recovery_callback(cb) -> None:
    """Register callback `(prompt: str) -> None` invoked when barge-in STT is classified as self-echo."""
    global _ECHO_RECOVERY_CALLBACK
    _ECHO_RECOVERY_CALLBACK = cb


def trigger_echo_recovery(prompt: str) -> bool:
    """Execute registered post-echo recovery behavior (e.g. speak recovery prompt)."""
    cb = _ECHO_RECOVERY_CALLBACK
    if callable(cb) and prompt:
        cb(prompt)
        return True
    return False


def mark_audio_input_barge_in(is_barge_in: bool) -> None:
    """Record whether the most recently received audio packet came from a barge-in envelope."""
    global _LAST_AUDIO_WAS_BARGE_IN
    with _TURN_LOCK:
        _LAST_AUDIO_WAS_BARGE_IN = bool(is_barge_in)


def consume_last_audio_was_barge_in() -> bool:
    """Read and reset whether the current audio packet originated from a barge-in envelope."""
    global _LAST_AUDIO_WAS_BARGE_IN
    with _TURN_LOCK:
        val = _LAST_AUDIO_WAS_BARGE_IN
        _LAST_AUDIO_WAS_BARGE_IN = False
        return val


def is_message_turn_cancelled(message_id: str) -> bool:
    """P1-5: True iff `message_id` belongs to a turn that was explicitly interrupted/cancelled."""
    if not message_id:
        return False
    with _TURN_LOCK:
        entry = _SEGMENT_TEXTS.get(str(message_id))
        if entry is not None and entry[1] and entry[1] in _CANCELLED_TURN_IDS:
            return True
        for seg in _CURRENT_TURN_SEGMENTS:
            if seg.get("message_id") == message_id and seg.get("cancel_requested"):
                return True
    return False


def record_segment_text(message_id: str, text: str, turn_id: str = "") -> None:
    """Associate a TTS segment's text with its message_id until Pi ACKs 'playing'."""
    if not message_id or not text:
        return
    with _TURN_LOCK:
        _SEGMENT_TEXTS[str(message_id)] = (str(text), str(turn_id or ""))
        if len(_SEGMENT_TEXTS) > 200:
            oldest = next(iter(_SEGMENT_TEXTS))
            _SEGMENT_TEXTS.pop(oldest, None)


def on_segment_playing_ack(message_id: str) -> None:
    """Notify SelfEchoGuard when Pi 5 confirms a segment actually started playing."""
    guard = _ECHO_GUARD
    if guard is None or not message_id:
        return
    with _TURN_LOCK:
        entry = _SEGMENT_TEXTS.get(str(message_id))
    if entry is not None:
        seg_text, seg_tid = entry
        guard.record_playing_segment(str(message_id), seg_text, turn_id=seg_tid)


def check_self_echo(stt_text: str) -> dict:
    """Evaluate STT text against SelfEchoGuard; returns {'action': 'accept'|'echo_recover', ...}."""
    guard = _ECHO_GUARD
    if guard is None:
        return {"action": "accept", "reason": "no_echo_guard", "recovery_prompt": ""}
    return guard.post_echo_action(stt_text)


def set_barge_in_callback(cb) -> None:
    """Register callback `(source: str, turn_id: str) -> bool` for MQTT barge-in events."""
    global _BARGE_IN_CALLBACK
    _BARGE_IN_CALLBACK = cb


def set_face_orient_toggle_callback(cb) -> None:
    """Register callback `(enabled: bool) -> bool` for hot-toggling FACE_TURN from dashboard."""
    global _FACE_ORIENT_TOGGLE_CALLBACK
    _FACE_ORIENT_TOGGLE_CALLBACK = cb


def get_active_turn_generation() -> int:
    with _TURN_LOCK:
        return _ACTIVE_TURN_GEN


def get_active_turn_id() -> str:
    with _TURN_LOCK:
        return _ACTIVE_TURN_ID


def is_turn_generation_current(turn_gen: int | None) -> bool:
    if turn_gen is None:
        return True
    with _TURN_LOCK:
        return int(turn_gen) == _ACTIVE_TURN_GEN


def invalidate_turn_generation(turn_id: str = "") -> bool:
    """Invalidate active turn generation. Stale `turn_id` mismatch returns False without invalidating."""
    global _ACTIVE_TURN_GEN
    tid = str(turn_id or "").strip()
    with _TURN_LOCK:
        if tid and _ACTIVE_TURN_ID and tid != _ACTIVE_TURN_ID:
            return False
        effective_tid = tid or _ACTIVE_TURN_ID
        if effective_tid and effective_tid not in _CANCELLED_TURN_IDS:
            _CANCELLED_TURN_IDS.append(effective_tid)
        _ACTIVE_TURN_GEN += 1
        return True


def handle_barge_in_signal(source: str = "voice_barge_in", turn_id: str = "") -> bool:
    """Invoke registered barge-in callback (or invalidate turn generation directly if unset)."""
    if source == "voice_barge_in" and is_motor_busy():
        return False
    cb = _BARGE_IN_CALLBACK
    if callable(cb):
        try:
            return bool(cb(source=source, turn_id=str(turn_id or "")))
        except TypeError:
            return bool(cb(source, str(turn_id or "")))
    return invalidate_turn_generation(turn_id)


def begin_turn(turn_id: str = "") -> int:
    """Bắt đầu một turn hội thoại / phát âm thanh mới, tăng turn generation và dọn segment cũ."""
    global _ACTIVE_TURN_GEN, _ACTIVE_TURN_ID
    clear_active_playing()
    with _TURN_LOCK:
        _ACTIVE_TURN_GEN += 1
        _ACTIVE_TURN_ID = str(turn_id or "").strip()
        _CURRENT_TURN_SEGMENTS.clear()
        return _ACTIVE_TURN_GEN

def get_turn_segments() -> list[dict]:
    """Lấy bản sao danh sách các segment trong turn hiện tại."""
    with _TURN_LOCK:
        return [dict(s) for s in _CURRENT_TURN_SEGMENTS]

def cancel_turn_audio(turn_id: str = "") -> list[str]:
    """Request Pi cancellation for this turn only; real terminal ACK remains authoritative."""
    with _TURN_LOCK:
        tid = str(turn_id or _ACTIVE_TURN_ID or "").strip()
        ids = [seg['message_id'] for seg in _CURRENT_TURN_SEGMENTS
               if seg.get('status') not in {'played', 'failed', 'cancelled'}]
        for seg in _CURRENT_TURN_SEGMENTS:
            if seg['message_id'] in ids:
                seg['cancel_requested'] = True
    if (ids or tid) and _MQTT_CLIENT is not None:
        payload = {'status': 'cancel', 'message_ids': ids}
        if tid:
            payload['turn_id'] = tid
        _MQTT_CLIENT.publish(config.MQTT_AUDIO_STATUS_TOPIC, json.dumps(payload), qos=1)
    return ids

def track_turn_segment(
    message_id: str,
    audio_bytes: bytes,
    raw_payload: bool = False,
    initial_status: str = "pending",
    max_retries: int = 2,
) -> None:
    """Ghi nhận một segment âm thanh vào turn hiện tại trước khi publish để theo dõi trạng thái terminal."""
    if not message_id or not audio_bytes:
        return
    with _TURN_LOCK:
        for seg in _CURRENT_TURN_SEGMENTS:
            if seg["message_id"] == message_id:
                return
        _CURRENT_TURN_SEGMENTS.append({
            "message_id": message_id,
            "audio_bytes": audio_bytes,
            "raw_payload": raw_payload,
            "status": initial_status,
            "retry_count": 0,
            "max_retries": max_retries,
        })

def wait_for_turn_audio_playback(timeout_per_segment: float = 20.0, max_retries: int = 2) -> bool:
    """
    Chờ TẤT CẢ các segment âm thanh trong turn hiện tại đạt trạng thái terminal.
    - Nếu không có segment nào trong turn: thông báo và trả True.
    - Mỗi segment chỉ chờ ACK terminal 'played' hoặc 'failed' từ Pi.
    - Không bao giờ publish lại cùng message_id đã được bàn giao cho Pi.
    - Trả False nếu bất kỳ segment nào 'failed' hoặc timeout.
    - Chỉ trả True khi toàn bộ segment đạt 'played'.
    """
    with _TURN_LOCK:
        segments = list(_CURRENT_TURN_SEGMENTS)

    if not segments:
        safe_print(f"[Avatar MQTT] Turn không có segment âm thanh nào cần chờ playback.")
        return True

    safe_print(f"[Avatar MQTT] Đang theo dõi playback terminal cho {len(segments)} segment trong turn...")
    all_played = True

    for idx, seg in enumerate(segments, start=1):
        msg_id = seg["message_id"]
        seg_ok = False

        with _ACK_LOCK:
            cached = _ACK_RESULTS.get(msg_id)
        if cached and cached.get("status") in {"played", "skipped_muted"}:
            seg["status"] = cached.get("status")
            continue
        if cached and cached.get("status") in {"failed", "cancelled"}:
            safe_print(f"[Avatar MQTT] [Segment {idx}/{len(segments)}] Pi báo {cached['status']} (msg_id={msg_id}): {cached.get('error')}")
            seg["status"] = cached["status"]
            all_played = False
            continue

        pb_event = threading.Event()
        with _ACK_LOCK:
            cached = _ACK_RESULTS.get(msg_id)
            if cached and cached.get("status") in {"played", "skipped_muted"}:
                seg["status"] = cached.get("status")
                seg_ok = True
            elif cached and cached.get("status") in {"failed", "cancelled"}:
                seg["status"] = cached["status"]
                all_played = False
                continue
            else:
                _PLAYBACK_WAITERS[msg_id] = pb_event

        if not seg_ok:
            try:
                pb_event.wait(timeout=timeout_per_segment)
            finally:
                with _ACK_LOCK:
                    _PLAYBACK_WAITERS.pop(msg_id, None)

            with _ACK_LOCK:
                cached = _ACK_RESULTS.get(msg_id)
            if cached and cached.get("status") in {"played", "skipped_muted"}:
                seg["status"] = cached.get("status")
                seg_ok = True
            elif cached and cached.get("status") in {"failed", "cancelled"}:
                safe_print(f"[Avatar MQTT] [Segment {idx}/{len(segments)}] Pi báo {cached['status']} (msg_id={msg_id}): {cached.get('error')}")
                seg["status"] = cached["status"]
            else:
                safe_print(
                    f"[Avatar MQTT] [Segment {idx}/{len(segments)}] Timeout chờ ACK terminal cho msg_id={msg_id} sau {timeout_per_segment}s."
                )
                if seg.get("status") != "failed":
                    seg["status"] = "timeout"

        if not seg_ok:
            all_played = False

    if all_played:
        safe_print(f"[Avatar MQTT] Toàn bộ {len(segments)} segment trong turn đã phát thành công (played).")
    else:
        safe_print(f"[Avatar MQTT] Cảnh báo: Có segment chưa hoàn tất playback trong turn.")

    return all_played

def get_last_published_message_id() -> str | None:
    global _LAST_PUBLISHED_MESSAGE_ID
    return _LAST_PUBLISHED_MESSAGE_ID

def wait_for_audio_playback(message_id: str | None = None, timeout: float = 20.0) -> bool:
    """Chờ Pi gửi ACK 'played' hoặc 'failed' cho message_id (hoặc tin nhắn publish gần nhất)."""
    target_id = message_id or _LAST_PUBLISHED_MESSAGE_ID
    if not target_id:
        return True

    with _ACK_LOCK:
        res = _ACK_RESULTS.get(target_id)
        if res:
            st = res.get("status")
            if st in {"played", "skipped_muted"}:
                return True
            elif st in {"failed", "cancelled"}:
                safe_print(f"[Avatar MQTT] Pi báo phát âm thanh thất bại (msg_id={target_id}): {res.get('error')}")
                return False
        pb_event = threading.Event()
        _PLAYBACK_WAITERS[target_id] = pb_event

    try:
        signaled = pb_event.wait(timeout=timeout)
        with _ACK_LOCK:
            res = _ACK_RESULTS.get(target_id)
            if res:
                st = res.get("status")
                if st == "played":
                    return True
                elif st in {"failed", "cancelled"}:
                    safe_print(f"[Avatar MQTT] Pi báo phát âm thanh thất bại (msg_id={target_id}): {res.get('error')}")
                    return False
        if not signaled:
            safe_print(f"[Avatar MQTT] Cảnh báo: Timeout {timeout}s chờ playback hoàn tất từ Pi (msg_id={target_id}).")
        return False
    finally:
        with _ACK_LOCK:
            _PLAYBACK_WAITERS.pop(target_id, None)

def publish_audio_to_pi(
    audio_bytes: bytes,
    timeout: float = 4.0,
    max_retries: int = 3,
    message_id: str | None = None,
    raw_payload: bool = False,
    turn_id: str | None = None,
    turn_gen: int | None = None,
) -> bool:
    """
    Gửi dữ liệu âm thanh giọng nói TTS xuống Pi 5 qua MQTT QoS 1.
    Chờ PUBACK của broker và ACK 'queued' cấp ứng dụng từ Pi 5.
    Nếu timeout chờ PUBACK hoặc ACK 'queued', retry với CÙNG message_id.
    """
    global _MQTT_CLIENT, _AUDIO_PACKET_SEQ, _LAST_PUBLISHED_MESSAGE_ID
    if not audio_bytes:
        return False
    if not is_turn_generation_current(turn_gen):
        return False

    with _AUDIO_PACKET_LOCK:
        _AUDIO_PACKET_SEQ += 1
        seq = _AUDIO_PACKET_SEQ

    if message_id:
        msg_id = message_id
    else:
        msg_id = f"adam_msg_{int(time.time()*1000)}_{seq}_{uuid.uuid4().hex[:6]}"
    _LAST_PUBLISHED_MESSAGE_ID = msg_id
    # P1-a: ONLY attach turn_id when explicitly passed (never inherit stale turn_id for speak_text/greetings).
    effective_turn_id = str(turn_id).strip() if turn_id is not None else ""

    # Đăng ký segment vào turn registry NGAY LẬP TỨC trước khi publish (tránh race condition và track cả khi publish thất bại)
    track_turn_segment(msg_id, audio_bytes, raw_payload, initial_status="pending")

    if raw_payload:
        payload = audio_bytes
    else:
        packet = {
            "message_id": msg_id,
            "format": "mp3",
            "audio_b64": base64.b64encode(audio_bytes).decode("ascii"),
            "timestamp": time.time(),
            "seq": seq,
        }
        if effective_turn_id:
            packet["turn_id"] = effective_turn_id
        payload = json.dumps(packet).encode("utf-8")

    ack_event = threading.Event()
    with _ACK_LOCK:
        _ACK_WAITERS[msg_id] = ack_event

    try:
        for attempt in range(max_retries):
            if not is_turn_generation_current(turn_gen):
                return False
            with _TURN_LOCK:
                if any(seg['message_id'] == msg_id and seg.get('cancel_requested')
                       for seg in _CURRENT_TURN_SEGMENTS):
                    return False
            if _MQTT_CLIENT is None:
                safe_print(f"[Avatar MQTT] [seq={seq}] [msg_id={msg_id}] MQTT client chưa sẵn sàng (None).")
                with _TURN_LOCK:
                    for seg in _CURRENT_TURN_SEGMENTS:
                        if seg["message_id"] == msg_id and seg["status"] != "played":
                            seg["status"] = "failed"
                            break
                return False

            with _ACK_LOCK:
                cached_ack = _ACK_RESULTS.get(msg_id)
                if cached_ack and cached_ack.get("status") in {"queued", "playing", "played"}:
                    with _TURN_LOCK:
                        for seg in _CURRENT_TURN_SEGMENTS:
                            if seg["message_id"] == msg_id:
                                seg["status"] = cached_ack.get("status")
                                break
                    return True
                if cached_ack and cached_ack.get("status") in {"failed", "cancelled"}:
                    safe_print(
                        f"[Avatar MQTT] [seq={seq}] [msg_id={msg_id}] Pi báo lỗi (cached): {cached_ack.get('error')}"
                    )
                    with _TURN_LOCK:
                        for seg in _CURRENT_TURN_SEGMENTS:
                            if seg["message_id"] == msg_id:
                                seg["status"] = cached_ack["status"]
                                break
                    return False

            try:
                # 1. Publish QoS 1 và chờ PUBACK từ broker
                info = _MQTT_CLIENT.publish(config.MQTT_AUDIO_OUTPUT_TOPIC, payload, qos=1)
                info.wait_for_publish(timeout=min(timeout, 2.5))
                if not info.is_published():
                    with _ACK_LOCK:
                        received = _ACK_RESULTS.get(msg_id, {}).get("status")
                    if received in {"queued", "playing", "played"}:
                        with _TURN_LOCK:
                            for seg in _CURRENT_TURN_SEGMENTS:
                                if seg["message_id"] == msg_id:
                                    seg["status"] = received
                        return True
                    safe_print(
                        f"[Avatar MQTT] [seq={seq}] [msg_id={msg_id}] PUBACK timeout (attempt {attempt+1}/{max_retries})."
                    )
                    if attempt < max_retries - 1:
                        time.sleep(0.2 * (attempt + 1))
                    continue

                safe_print(
                    f"[Avatar MQTT] [seq={seq}] [msg_id={msg_id}] Published {len(audio_bytes)} bytes audio (PUBACK ok). Chờ ACK queued từ Pi..."
                )

                if raw_payload:
                    with _TURN_LOCK:
                        for seg in _CURRENT_TURN_SEGMENTS:
                            if seg["message_id"] == msg_id:
                                seg["status"] = "queued"
                                break
                    return True

                # 2. Chờ Pi gửi ACK 'queued' cấp ứng dụng
                ack_timeout = timeout
                ack_event.wait(timeout=ack_timeout)

                with _ACK_LOCK:
                    res = _ACK_RESULTS.get(msg_id)

                if res and res.get("status") in {"queued", "playing", "played"}:
                    safe_print(
                        f"[Avatar MQTT] [seq={seq}] [msg_id={msg_id}] Nhận ACK '{res.get('status')}' từ Pi (attempt {attempt+1})."
                    )
                    with _TURN_LOCK:
                        for seg in _CURRENT_TURN_SEGMENTS:
                            if seg["message_id"] == msg_id:
                                seg["status"] = res.get("status")
                                break
                    return True
                elif res and res.get("status") in {"failed", "cancelled"}:
                    safe_print(
                        f"[Avatar MQTT] [seq={seq}] [msg_id={msg_id}] Pi báo lỗi: {res.get('error')}"
                    )
                    with _TURN_LOCK:
                        for seg in _CURRENT_TURN_SEGMENTS:
                            if seg["message_id"] == msg_id:
                                seg["status"] = res["status"]
                                break
                    return False
                else:
                    safe_print(
                        f"[Avatar MQTT] [seq={seq}] [msg_id={msg_id}] Timeout chờ Pi ACK queued ({ack_timeout}s, attempt {attempt+1}/{max_retries})."
                    )

            except Exception as e:
                safe_print(f"[Avatar MQTT] [seq={seq}] [msg_id={msg_id}] Lỗi gửi audio MQTT (attempt {attempt+1}/{max_retries}): {e}")

            if attempt < max_retries - 1:
                time.sleep(0.25 * (attempt + 1))

        with _ACK_LOCK:
            received = _ACK_RESULTS.get(msg_id, {}).get("status")
        if received in {"queued", "playing", "played"}:
            with _TURN_LOCK:
                for seg in _CURRENT_TURN_SEGMENTS:
                    if seg["message_id"] == msg_id:
                        seg["status"] = received
            return True
        safe_print(f"[Avatar MQTT] [seq={seq}] [msg_id={msg_id}] Gửi audio thất bại sau {max_retries} lần thử.")
        with _TURN_LOCK:
            for seg in _CURRENT_TURN_SEGMENTS:
                if seg["message_id"] == msg_id and seg["status"] != "played":
                    seg["status"] = "failed"
                    break
        return False
    finally:
        with _ACK_LOCK:
            _ACK_WAITERS.pop(msg_id, None)



def publish_audio_status(status: str, force: bool = False):
    """Gửi trạng thái phát âm thanh (speaking/idle) xuống Pi 5."""
    global _MQTT_CLIENT, _LAST_AUDIO_STATUS
    if _MQTT_CLIENT is not None:
        try:
            with _AUDIO_STATUS_LOCK:
                if not force and status == _LAST_AUDIO_STATUS:
                    return
                _MQTT_CLIENT.publish(
                    config.MQTT_AUDIO_STATUS_TOPIC,
                    json.dumps({"status": status}),
                    qos=1,
                )
                _LAST_AUDIO_STATUS = status
            print(f"[Avatar MQTT] Audio status -> {status}")
        except Exception as e:
            print(f"[Avatar MQTT] Error publishing audio status '{status}': {e}")


def publish_conversation_state(active: bool, force: bool = False):
    """Đồng bộ trạng thái hội thoại (IDLE vs ACTIVE) xuống Pi 5 Audio_service để chọn ngưỡng im lặng tối ưu."""
    global _MQTT_CLIENT, _LAST_CONVERSATION_STATE
    state_val = bool(active)
    if _MQTT_CLIENT is not None:
        try:
            with _CONVERSATION_STATE_LOCK:
                if not force and state_val is _LAST_CONVERSATION_STATE:
                    return
                ctrl_topic = getattr(config, "MQTT_AUDIO_CONTROL_TOPIC", "robot/audio/control")
                _MQTT_CLIENT.publish(
                    ctrl_topic,
                    json.dumps({"cmd": "conversation_active", "value": state_val}),
                    qos=1,
                    retain=True,
                )
                _LAST_CONVERSATION_STATE = state_val
        except Exception as e:
            print(f"[Avatar MQTT] Error publishing conversation_active '{state_val}': {e}")

class AvatarHTTPRequestHandler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        # Hỗ trợ CORS preflight
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        global STATE, AUDIO_DATA
        if self.path.startswith("/status"):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            with STATE_LOCK:
                payload = dict(STATE)
            ws_cnt = 0
            try:
                from src import ws_server as _ws_mod
                srv = getattr(_ws_mod, "_default_server", None)
                if srv is not None:
                    lock = getattr(srv, "_clients_lock", None)
                    if lock is not None:
                        with lock:
                            ws_cnt = len(getattr(srv, "_clients", ()))
                    else:
                        ws_cnt = len(getattr(srv, "_clients", ()))
            except Exception:
                ws_cnt = 0
            payload["ws_clients"] = int(ws_cnt)
            data = json.dumps(payload)
            self.wfile.write(data.encode("utf-8"))
            
        elif self.path.startswith("/set_speaking"):
            from urllib.parse import urlparse, parse_qs
            try:
                query = parse_qs(urlparse(self.path).query)
                val = query.get("val", ["false"])[0] == "true"
                set_speaking(val)
            except Exception:
                pass
            self.send_response(200)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(b"ok")
            return
            
        elif self.path.startswith("/set_query"):
            from urllib.parse import urlparse, parse_qs
            try:
                query = parse_qs(urlparse(self.path).query)
                q_text = query.get("q", [""])[0]
                affect = query.get("affect", [None])[0] or query.get("emotion", [None])[0]
                if q_text:
                    with STATE_LOCK:
                        set_conversation_active(True)
                        if affect:
                            STATE["user_emotion"] = affect
                            STATE["face_detected"] = True
                    meta = {"user_affect": affect} if affect else None
                    publish_voice_query(q_text, metadata=meta)
            except Exception:
                pass
            self.send_response(200)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(b"ok")
            return
            
        elif self.path.startswith("/audio.mp3"):
            with AUDIO_LOCK:
                audio_bytes = AUDIO_DATA
            
            if not audio_bytes:
                self.send_response(404)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(b"No audio available")
                return

            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Content-Length", str(len(audio_bytes)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(audio_bytes)

        elif self.path.startswith("/audio_chunk"):
            try:
                from urllib.parse import urlparse, parse_qs
                query = parse_qs(urlparse(self.path).query)
                idx = int(query.get("idx", [0])[0])
                with AUDIO_QUEUE_LOCK:
                    if 0 <= idx < len(AUDIO_QUEUE):
                        chunk_bytes = AUDIO_QUEUE[idx]
                    else:
                        chunk_bytes = None
            except Exception:
                chunk_bytes = None
                
            if not chunk_bytes:
                self.send_response(404)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(b"No chunk")
                return

            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Content-Length", str(len(chunk_bytes)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(chunk_bytes)
        elif self.path.startswith("/internal/"):
            self._handle_internal_get()
            return
        else:
            self.send_response(404)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(b"Not found")

    def _send_json(self, code: int, payload: dict):
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _check_internal_auth(self) -> bool:
        import hmac
        from pathlib import Path
        expected = os.getenv("CDT14_INTERNAL_TOKEN", "").strip()
        if not expected:
            tok_file = Path(__file__).resolve().parents[2] / "cdt14_dashboard" / "var" / ".internal_token"
            try:
                if tok_file.exists():
                    expected = tok_file.read_text(encoding="utf-8").strip()
            except OSError:
                expected = ""
        got = (self.headers.get("X-CDT14-Token") or "").strip()
        if not expected or not hmac.compare_digest(got, expected):
            self._send_json(401, {"ok": False, "error": "unauthorized"})
            return False
        return True

    def _handle_internal_get(self):
        if not self._check_internal_auth():
            return
        from urllib.parse import urlparse, parse_qs
        from src.cost_ledger import get_cost_ledger, get_turn_history

        parsed = urlparse(self.path)
        path = parsed.path
        ledger = get_cost_ledger()

        if path == "/internal/ai/turns":
            qs = parse_qs(parsed.query)
            try:
                since_id = int(qs.get("since_id", ["0"])[0])
            except ValueError:
                since_id = 0
            self._send_json(200, {"ok": True, "turns": get_turn_history().list_since(since_id)})
        elif path == "/internal/ai/routing":
            asst = get_registered_assistant()
            mode = getattr(getattr(asst, "model_router", None), "mode", None) or ledger.get_routing_mode()
            self._send_json(200, {"ok": True, "mode": mode, "locked": ledger.is_cloud_locked()})
        elif path == "/internal/ai/cost":
            self._send_json(200, {"ok": True, **ledger.summary()})
        elif path == "/internal/ai/conversation":
            self._send_json(200, {"ok": True, **get_conversation_status()})
        elif path == "/internal/ai/cost/ledger.csv":
            csv_bytes = ledger.export_csv().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Length", str(len(csv_bytes)))
            self.end_headers()
            self.wfile.write(csv_bytes)
        elif path == "/internal/ai/face_orient":
            with STATE_LOCK:
                enabled = bool(STATE.get("face_orient_enabled", False))
            self._send_json(200, {"ok": True, "enabled": enabled})
        else:
            self._send_json(404, {"ok": False, "error": "not_found"})

    def do_POST(self):
        if not self.path.startswith("/internal/"):
            self._send_json(404, {"ok": False, "error": "not_found"})
            return
        if not self._check_internal_auth():
            return
        from urllib.parse import urlparse
        from src.cost_ledger import get_cost_ledger, get_turn_history

        length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(min(length, 65536)) if length > 0 else b"{}"
        try:
            body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            if not isinstance(body, dict):
                body = {}
        except Exception:
            self._send_json(400, {"ok": False, "error": "invalid_json"})
            return

        path = urlparse(self.path).path
        ledger = get_cost_ledger()

        if path == "/internal/ai/inject":
            text = str(body.get("text", "")).strip()
            if not text or len(text) > 300:
                self._send_json(400, {"ok": False, "error": "invalid_text"})
                return
            with STATE_LOCK:
                set_conversation_active(True)
            ok = publish_voice_query(text, metadata={"source": "dashboard_inject"})
            if not ok:
                self._send_json(409, {"ok": False, "error": "PIPELINE_BUSY"})
                return
            self._send_json(200, {"ok": True, "queued": True, "text": text})
        elif path == "/internal/ai/routing":
            mode = str(body.get("mode", "")).strip().lower()
            try:
                mode = ledger.set_routing_mode(mode)
                asst = get_registered_assistant()
                if asst is not None and getattr(asst, "model_router", None) is not None:
                    asst.model_router.set_mode(mode)
            except ValueError as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            self._send_json(200, {"ok": True, "mode": mode, "locked": ledger.is_cloud_locked()})
        elif path == "/internal/ai/cost/budget":
            try:
                cap = float(body.get("daily_budget_usd", 0.50))
                auto_fb = bool(body.get("auto_fallback_local_only", True))
                res = ledger.set_budget(cap, auto_fb)
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            self._send_json(200, {"ok": True, **res})
        elif path == "/internal/ai/cost/reset_day":
            if not body.get("confirm"):
                self._send_json(400, {"ok": False, "error": "confirm_required"})
                return
            self._send_json(200, {"ok": True, **ledger.reset_day()})
        elif path == "/internal/ai/balance/refresh":
            try:
                res = ledger.refresh_balance(config.DEEPSEEK_API_KEY, config.DEEPSEEK_BASE_URL, force=True)
            except Exception as exc:
                self._send_json(503, {"ok": False, "error": str(exc)})
                return
            self._send_json(200, {"ok": True, **res})
        elif path == "/internal/ai/face_orient":
            enabled = bool(body.get("enabled", False))
            cb = _FACE_ORIENT_TOGGLE_CALLBACK
            if callable(cb):
                try:
                    enabled = bool(cb(enabled))
                except Exception as exc:
                    self._send_json(500, {"ok": False, "error": str(exc)})
                    return
            else:
                with STATE_LOCK:
                    STATE["face_orient_enabled"] = enabled
            self._send_json(200, {"ok": True, "enabled": enabled})
        elif path == "/internal/tts":
            text = str(body.get("text", "")).strip()
            if not text or len(text) > 200:
                self._send_json(400, {"ok": False, "error": "invalid_text"})
                return
            try:
                from src.tts_stream import download_tts
                audio_bytes = download_tts(text)
                if not audio_bytes:
                    self._send_json(503, {"ok": False, "error": "tts_synthesis_failed"})
                    return
                ok = publish_audio_to_pi(audio_bytes)
                msg_id = get_last_published_message_id() or ""
                if not ok:
                    self._send_json(503, {"ok": False, "error": "mqtt_publish_failed", "message_id": msg_id})
                    return
                self._send_json(200, {"ok": True, "message_id": msg_id})
            except Exception as exc:
                self._send_json(503, {"ok": False, "error": f"tts_error: {exc}"})
        else:
            self._send_json(404, {"ok": False, "error": "not_found"})

    def log_message(self, format, *args):
        print(f"[Avatar HTTP] {format % args}")

def run_http_server(port):
    global _HTTP_SERVER
    try:
        _HTTP_SERVER = ThreadingHTTPServer(("127.0.0.1", port), AvatarHTTPRequestHandler)
        print(f"[Avatar Server] Running at http://127.0.0.1:{port}")
        _HTTP_SERVER.serve_forever()
    except Exception as e:
        print(f"[Avatar Server] HTTP server error: {e}")

def run_camera():
    global STATE, _RUNNING, _MQTT_CLIENT
    print("[Avatar MQTT] Starting MQTT client thread...")
    
    last_smile_time = 0.0
    last_face_seen_time = time.time()
    
    def on_connect(client, userdata, flags, rc, properties=None):
        global _LAST_AUDIO_STATUS
        if rc == 0:
            print(f"[Avatar MQTT] Connected successfully to broker {config.MQTT_BROKER_IP}")
            client.subscribe(config.MQTT_TOPIC)
            audio_in_topic = getattr(config, 'MQTT_AUDIO_INPUT_TOPIC', 'robot/audio/input')
            client.subscribe(audio_in_topic, qos=1)
            ack_topic = getattr(config, 'MQTT_AUDIO_ACK_TOPIC', 'robot/audio/ack')
            client.subscribe(ack_topic, qos=1)
            barge_in_topic = getattr(config, 'MQTT_AUDIO_BARGE_IN_TOPIC', 'robot/audio/barge_in')
            client.subscribe(barge_in_topic, qos=1)
            vad_topic = getattr(config, 'MQTT_AUDIO_VAD_TOPIC', 'robot/audio/vad')
            client.subscribe(vad_topic, qos=0)
            client.subscribe("robot/session/reset", qos=1)
            print(f"[Avatar MQTT] Subscribed to topics: {config.MQTT_TOPIC}, {audio_in_topic} (QoS1), {ack_topic}, {barge_in_topic}, {vad_topic}, robot/session/reset")
            with STATE_LOCK:
                STATE["error"] = ""
                is_speaking = STATE.get("speaking", False)
                is_thinking = STATE.get("thinking", False)
            # A reconnecting Pi must receive the current lock even when the
            # logical status did not change on Windows.
            with _AUDIO_STATUS_LOCK:
                _LAST_AUDIO_STATUS = None
            publish_audio_status(
                "speaking" if is_speaking else ("thinking" if is_thinking else "idle")
            )
        else:
            print(f"[Avatar MQTT] Connection failed with code {rc}")
            with STATE_LOCK:
                STATE["error"] = f"Loi ket noi MQTT: {rc}"
            
    def on_message(client, userdata, msg):
        nonlocal last_face_seen_time, last_smile_time
        try:
            audio_in_topic = getattr(config, 'MQTT_AUDIO_INPUT_TOPIC', 'robot/audio/input')
            ack_topic = getattr(config, 'MQTT_AUDIO_ACK_TOPIC', 'robot/audio/ack')

            if msg.topic == "robot/session/reset":
                flush_audio_input()
                with STATE_LOCK:
                    set_conversation_active(False)
                    STATE["thinking"] = False
                    STATE["speaking"] = False
                    STATE["pending_clarification"] = False
                    STATE["voice_query"] = ""
                print("[Avatar MQTT] Reset session signal received: audio input flushed.")
                return

            if msg.topic == ack_topic:
                ack_recv_mono = time.monotonic()
                ack_recv_wall = time.time()
                try:
                    ack_data = json.loads(msg.payload.decode("utf-8"))
                    msg_id = ack_data.get("message_id")
                    st = ack_data.get("status")
                    duration_ms = ack_data.get("duration_ms")
                    if not isinstance(duration_ms, (int, float)) or isinstance(duration_ms, bool) or duration_ms <= 0:
                        duration_ms = None
                    if msg_id:
                        with _ACK_LOCK:
                            if _ACK_RESULTS.get(msg_id, {}).get('status') == 'cancelled' and st != 'cancelled':
                                return
                        # Callback first, outside all locks: terminal cache must not
                        # become visible (waiters/status) before mouth(false, ID)
                        # is enqueued. Cache write/signaling stays last.
                        _on_audio_ack_status(msg_id, st, duration_ms)

                        with _TURN_LOCK:
                            for seg in _CURRENT_TURN_SEGMENTS:
                                if seg["message_id"] == msg_id:
                                    if st == "played":
                                        seg["status"] = "played"
                                    elif st in {'failed', 'cancelled'} and seg['status'] != 'played':
                                        seg['status'] = st
                                    elif seg.get('cancel_requested'):
                                        pass
                                    elif st == "queued" and seg["status"] != "played":
                                        seg["status"] = "queued"
                                    elif st == "playing" and seg["status"] != "played":
                                        seg["status"] = "playing"
                                    break

                        with _ACK_LOCK:
                            _ACK_RESULTS[msg_id] = ack_data
                            if len(_ACK_RESULTS) > _ACK_RESULTS_MAX:
                                _ACK_RESULTS.popitem(last=False)
                            waiter = _ACK_WAITERS.get(msg_id)
                            if waiter and st in {"queued", "playing", "played", "skipped_muted", "failed", "cancelled"}:
                                waiter.set()
                            pb_waiter = _PLAYBACK_WAITERS.get(msg_id)
                            if pb_waiter and st in {"played", "skipped_muted", "failed", "cancelled"}:
                                pb_waiter.set()
                        # Giữ nguyên prefix legacy 'Pi ACK: msg_id=<id> status=<status>'
                        # (ID không quote) cho collector cũ, rồi mới thêm mốc thời gian.
                        safe_print(
                            f"[Avatar MQTT] Pi ACK: msg_id={_ack_log_id(msg_id)} "
                            f"status={_ack_log_status(st)} "
                            f"recv_mono={ack_recv_mono:.3f} recv_wall={ack_recv_wall:.3f}"
                        )
                except Exception as parse_err:
                    safe_print(f"[Avatar MQTT] Error parsing ACK message: {parse_err}")
                return

            vad_topic = getattr(config, 'MQTT_AUDIO_VAD_TOPIC', 'robot/audio/vad')
            if msg.topic == vad_topic:
                if getattr(msg, "retain", False) is True:
                    return
                handle_vad_mqtt_payload(msg.payload)
                return

            barge_in_topic = getattr(config, 'MQTT_AUDIO_BARGE_IN_TOPIC', 'robot/audio/barge_in')
            if msg.topic == barge_in_topic:
                if getattr(msg, "retain", False) is True:
                    return
                try:
                    bi_data = json.loads(msg.payload.decode("utf-8"))
                    bi_turn_id = str(bi_data.get("turn_id", "")).strip() if isinstance(bi_data, dict) else ""
                except Exception:
                    bi_turn_id = ""
                handle_barge_in_signal("voice_barge_in", turn_id=bi_turn_id)
                return

            if msg.topic == audio_in_topic:
                from src.barge_in_guard import parse_audio_input_payload

                wav_bytes, env_meta = parse_audio_input_payload(msg.payload)
                is_bi_env = bool(env_meta and isinstance(env_meta.get("barge_in"), dict))
                mark_audio_input_barge_in(is_bi_env)
                if is_bi_env:
                    bi_tid = str(
                        env_meta.get("turn_id")
                        or env_meta["barge_in"].get("turn_id")
                        or ""
                    ).strip()
                    handle_barge_in_signal("voice_barge_in_envelope", turn_id=bi_tid)
                size_kb = len(wav_bytes) / 1024.0
                print(f"[Avatar MQTT] Received {size_kb:.1f} KB of audio data from Pi 5 Micro INMP441.")
                if wav_bytes:
                    push_audio_input(wav_bytes)
                return

            if msg.topic == config.MQTT_TOPIC:
                payload = json.loads(msg.payload.decode("utf-8"))
                face_detected = bool(payload.get("face_detected", False))
                face_x = payload.get("face_x", 0.0)
                face_y = payload.get("face_y", 0.0)
                emotion = payload.get("emotion", "neutral")
                name = payload.get("name", "")
                # Strict boundary validation without loose coercion
                raw_face_detected = payload.get("face_detected")
                face_detected = (raw_face_detected is True)

                raw_epoch = payload.get("vision_epoch")
                vision_epoch = raw_epoch if (isinstance(raw_epoch, str) and raw_epoch.strip()) else ""

                raw_status = payload.get("identity_status")
                identity_status = raw_status if raw_status in {"ok", "ambiguous", "unavailable"} else "unavailable"

                raw_fc = payload.get("face_count")
                if not isinstance(raw_fc, bool) and isinstance(raw_fc, int) and raw_fc >= 0:
                    face_count = raw_fc
                else:
                    face_count = 0
                    identity_status = "unavailable"

                raw_ids = payload.get("face_ids")
                if isinstance(raw_ids, list) and all(isinstance(x, str) and x.strip() for x in raw_ids):
                    face_ids = list(raw_ids)
                else:
                    face_ids = []
                    if identity_status == "ok":
                        identity_status = "unavailable"

                if face_count == 0 or len(face_ids) != face_count:
                    if identity_status == "ok":
                        identity_status = "unavailable"

                raw_captured = payload.get("captured_at_ms")
                if not isinstance(raw_captured, bool) and isinstance(raw_captured, (int, float)):
                    try:
                        captured_at_ms = int(raw_captured)
                    except (ValueError, TypeError, OverflowError):
                        captured_at_ms = None
                else:
                    captured_at_ms = None
                now_mono = time.monotonic()
                
                # Cập nhật affect người dùng qua bộ ổn định chống spike
                stable_user_emotion = _AFFECT_STABILIZER.update(
                    emotion, face_detected=face_detected
                )

                # Giữ trạng thái nụ cười mượt mà (Smile Hold-Time 1.8s) tránh bị chớp nháy
                now_t = time.time()
                if emotion == "happy":
                    last_smile_time = now_t
                is_smiling = (emotion == "happy") or (now_t - last_smile_time < 1.8)
                
                with STATE_LOCK:
                    STATE["face_x"] = face_x
                    STATE["face_y"] = face_y
                    STATE["emotion"] = "happy" if is_smiling else emotion
                    # User emotion is stabilized vision input. Robot expression remains a
                    # separate WebSocket state controlled by RobotBackendService.
                    STATE["user_emotion"] = stable_user_emotion
                    STATE["smiling"] = is_smiling
                    STATE["face_detected"] = face_detected
                    STATE["vision_epoch"] = vision_epoch
                    STATE["identity_status"] = identity_status
                    STATE["face_count"] = face_count
                    STATE["face_ids"] = face_ids
                    STATE["captured_at_ms"] = captured_at_ms
                    STATE["last_packet_mono"] = now_mono
                    
                    if face_detected and name:
                        STATE["detected_name"] = name
                    
                    if face_detected:
                        last_face_seen_time = now_t
                        if now_t - getattr(run_camera, '_last_vis_log', 0) > 2.0:
                            run_camera._last_vis_log = now_t
                            safe_print(f"[Avatar MQTT] Camera Pi 5: Phat hien mat tai ({face_x:.2f}, {face_y:.2f}) - Cam xuc: {emotion} (on dinh: {stable_user_emotion})")
                payload["user_emotion"] = stable_user_emotion
                _notify_vision_callbacks(payload)
        except Exception as e:
            safe_print(f"[Avatar MQTT] Error parsing MQTT message: {e}")

    # Khởi tạo Client MQTT
    try:
        from paho.mqtt.enums import CallbackAPIVersion
        client = mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2)
    except Exception:
        client = mqtt.Client()
        
    client.on_connect = on_connect
    client.on_message = on_message
    _MQTT_CLIENT = client
    
    with STATE_LOCK:
        STATE["camera_active"] = True
        STATE["error"] = ""
        
    try:
        client.connect(config.MQTT_BROKER_IP, config.MQTT_PORT, 60)
    except Exception as conn_err:
        print(f"[Avatar MQTT] Cannot connect to MQTT Broker: {conn_err}")
        with STATE_LOCK:
            STATE["error"] = f"Loi ket noi MQTT: {conn_err}"
            
    client.loop_start()
    
    while _RUNNING:
        time.sleep(0.5)
        now = time.time()
        with STATE_LOCK:
            conversation_active = STATE.get("conversation_active", False)
            face_detected = STATE.get("face_detected", False)
            is_busy = STATE.get("thinking", False) or STATE.get("speaking", False)
            require_face = getattr(config, 'REQUIRE_FACE_FOR_WAKEUP', False)
            face_timeout = getattr(config, 'FACE_TIMEOUT', 15.0)
            
            if now - last_face_seen_time > face_timeout:
                if face_detected:
                    STATE["face_detected"] = False
                    STATE["detected_name"] = ""
                    STATE["face_x"] = 0.0
                    STATE["face_y"] = 0.0
                    STATE["emotion"] = "neutral"
                    STATE["user_emotion"] = "neutral"
                    STATE["smiling"] = False
                    STATE["identity_status"] = "unavailable"
                    STATE["face_count"] = 0
                    STATE["face_ids"] = []
                    _AFFECT_STABILIZER.reset()

                    
    client.loop_stop()
    client.disconnect()
    _MQTT_CLIENT = None
    with STATE_LOCK:
        STATE["camera_active"] = False

def start(port=8008):
    global _RUNNING, _CAMERA_THREAD, _SERVER_THREAD
    _RUNNING = True
    
    _AFFECT_STABILIZER.reset()
    # Reset status
    with STATE_LOCK:
        STATE["smiling"] = False
        STATE["thinking"] = False
        STATE["speaking"] = False
        STATE["audio_version"] = 0
        STATE["camera_active"] = False
        STATE["error"] = ""
        STATE["emotion"] = "neutral"
        STATE["user_emotion"] = "neutral"
        STATE["face_x"] = 0.0
        STATE["face_y"] = 0.0
        set_conversation_active(False)
        STATE["voice_query"] = ""
        STATE["navigation_active"] = False
        STATE["homing_active"] = False
        _NAV_UTTERANCE_QUEUE.clear()

    # Start HTTP Server thread
    _SERVER_THREAD = threading.Thread(target=run_http_server, args=(port,), daemon=True)
    _SERVER_THREAD.start()

    # Start Camera thread
    _CAMERA_THREAD = threading.Thread(target=run_camera, daemon=True)
    _CAMERA_THREAD.start()

def stop():
    global _RUNNING, _HTTP_SERVER
    _RUNNING = False
    _AFFECT_STABILIZER.reset()
    
    if _HTTP_SERVER is not None:
        try:
            _HTTP_SERVER.shutdown()
            _HTTP_SERVER.server_close()
        except Exception:
            pass

def _preserve_envelope_alternatives(alts):
    """Bảo toàn nguyên vẹn cấu trúc alternatives: giữ exact dict hoặc list, không ép dict thành list keys."""
    if alts is None:
        return []
    if isinstance(alts, dict):
        return alts
    if isinstance(alts, (list, tuple)):
        return list(alts)
    return alts


class QueryEnvelope(str):
    """Envelope bọc voice query vừa tương thích str vừa mang metadata STT transport."""

    def __new__(
        cls,
        text: Any,
        raw_stt: str | None = None,
        normalized_query: str | None = None,
        alternatives=None,
        confidence: float | None = None,
        reason: str | None = None,
        normalization_confidence: float | None = None,
        needs_clarification: bool | None = None,
        metadata: dict | None = None,
        **extra,
    ):
        if isinstance(text, dict):
            dict_data = dict(text)
            text_val = (
                dict_data.get("text")
                or dict_data.get("query")
                or dict_data.get("normalized_query")
                or dict_data.get("raw_stt")
                or ""
            )
            raw_stt_val = (
                dict_data.get("raw_stt")
                if "raw_stt" in dict_data
                else (raw_stt if raw_stt is not None else text_val)
            )
            norm_q = dict_data.get("normalized_query") or normalized_query or text_val
            alts = dict_data.get("alternatives") if "alternatives" in dict_data else alternatives
            conf = dict_data.get("confidence") if "confidence" in dict_data else confidence
            reas = (
                dict_data.get("reason")
                or dict_data.get("normalization_reason")
                or reason
            )
            norm_conf = (
                dict_data.get("normalization_confidence")
                if "normalization_confidence" in dict_data
                else normalization_confidence
            )
            needs_clar = (
                dict_data.get("needs_clarification")
                if "needs_clarification" in dict_data
                else needs_clarification
            )
            inner_meta = dict(dict_data.get("metadata") or {})
            for k, v in dict_data.items():
                if k not in (
                    "text", "query", "raw_stt", "normalized_query", "alternatives",
                    "confidence", "reason", "normalization_reason",
                    "normalization_confidence", "needs_clarification", "metadata"
                ):
                    inner_meta[k] = v
            extra_meta = dict(extra)
            extra_meta.update(inner_meta)

            str_val = str(text_val) if text_val is not None else ""
            instance = super().__new__(cls, str_val)
            instance.text = str_val
            instance.raw_stt = str(raw_stt_val) if raw_stt_val is not None else str_val
            instance.normalized_query = str(norm_q) if norm_q is not None else str_val
            instance.alternatives = _preserve_envelope_alternatives(alts)
            instance.confidence = float(conf) if conf is not None else None
            instance.reason = str(reas if reas is not None else "")
            instance.normalization_confidence = (
                float(norm_conf) if norm_conf is not None else None
            )
            instance.needs_clarification = (
                bool(needs_clar) if needs_clar is not None else False
            )
            meta = dict(metadata or {})
            meta.update(extra_meta)
            meta["raw_stt"] = instance.raw_stt
            meta["normalized_query"] = instance.normalized_query
            meta["alternatives"] = instance.alternatives
            meta["confidence"] = instance.confidence
            meta["reason"] = instance.reason
            meta["normalization_confidence"] = instance.normalization_confidence
            meta["needs_clarification"] = instance.needs_clarification
            instance.metadata = meta
            return instance

        str_val = str(text) if text is not None else ""
        instance = super().__new__(cls, str_val)
        instance.text = str_val
        instance.raw_stt = str(raw_stt) if raw_stt is not None else str_val
        instance.normalized_query = (
            str(normalized_query) if normalized_query is not None else str_val
        )
        instance.alternatives = _preserve_envelope_alternatives(alternatives)
        instance.confidence = float(confidence) if confidence is not None else None
        instance.reason = str(reason if reason is not None else "")
        instance.normalization_confidence = (
            float(normalization_confidence)
            if normalization_confidence is not None
            else None
        )
        instance.needs_clarification = (
            bool(needs_clarification) if needs_clarification is not None else False
        )
        meta = dict(metadata or {})
        meta.update(extra)
        meta["raw_stt"] = instance.raw_stt
        meta["normalized_query"] = instance.normalized_query
        meta["alternatives"] = instance.alternatives
        meta["confidence"] = instance.confidence
        meta["reason"] = instance.reason
        meta["normalization_confidence"] = instance.normalization_confidence
        meta["needs_clarification"] = instance.needs_clarification
        instance.metadata = meta
        return instance

    def get(self, key, default=None):
        if key == "text":
            return self.text
        if key == "raw_stt":
            return self.raw_stt
        if key == "normalized_query":
            return self.normalized_query
        if key == "alternatives":
            return self.alternatives
        if key == "confidence":
            return self.confidence
        if key in ("reason", "normalization_reason"):
            return self.reason
        if key in ("normalization_confidence", "norm_confidence"):
            return self.normalization_confidence
        if key == "needs_clarification":
            return self.needs_clarification
        return self.metadata.get(key, default)

    def __getitem__(self, item):
        if isinstance(item, str):
            val = self.get(item)
            if val is not None or item in self.metadata or item in (
                "text",
                "raw_stt",
                "normalized_query",
                "alternatives",
                "confidence",
                "reason",
                "normalization_reason",
                "normalization_confidence",
                "needs_clarification",
            ):
                return val
            raise KeyError(item)
        return super().__getitem__(item)

    def to_dict(self) -> dict:
        base = dict(self.metadata)
        base.update({
            "text": self.text,
            "raw_stt": self.raw_stt,
            "normalized_query": self.normalized_query,
            "alternatives": self.alternatives,
            "confidence": self.confidence,
            "reason": self.reason,
            "normalization_confidence": self.normalization_confidence,
            "needs_clarification": self.needs_clarification,
        })
        return base

def set_navigation_mode(active: bool, homing_active: bool = False) -> None:
    """Update runtime navigation/homing flags for voice buffering & emergency stop.

    Intentionally preserves `_NAV_UTTERANCE_QUEUE` when `active` becomes False so
    utterances spoken right before arrival/transition are still drained by `step()`.
    """
    with STATE_LOCK:
        STATE["navigation_active"] = bool(active)
        STATE["homing_active"] = bool(homing_active)


def clear_nav_utterances() -> None:
    """Explicitly clear buffered navigation utterances on session reset."""
    with STATE_LOCK:
        _NAV_UTTERANCE_QUEUE.clear()


def claim_nav_utterances() -> list:
    """Atomically drain utterances buffered while TTS/thinking was active during navigation."""
    with STATE_LOCK:
        if not _NAV_UTTERANCE_QUEUE:
            return []
        items = list(_NAV_UTTERANCE_QUEUE)
        _NAV_UTTERANCE_QUEUE.clear()
        return items


def publish_voice_query(query, metadata: dict | None = None, **kwargs) -> bool:
    """Publish a voice query if the pipeline is idle and no query is pending.

    Supports:
      - Plain string: publish_voice_query("cau hoi")
      - QueryEnvelope: publish_voice_query(envelope)
      - Dict envelope: publish_voice_query({"text": "...", "raw_stt": "...", ...})
      - String with metadata/kwargs: publish_voice_query("cau hoi", raw_stt="...", ...)

    Returns True when the query was accepted, False otherwise. Never
    overwrites an existing pending query and rejects while thinking/speaking.
    """
    if query is None:
        return False

    envelope = None
    if isinstance(query, QueryEnvelope):
        envelope = query
        text = envelope.text.strip()
        if not text:
            return False
    elif isinstance(query, dict):
        text = (
            query.get("text")
            or query.get("query")
            or query.get("normalized_query")
            or query.get("raw_stt")
            or ""
        )
        if not isinstance(text, str):
            return False
        if not text.strip():
            return False
        envelope = QueryEnvelope(query)
    elif isinstance(query, str):
        text = query.strip()
        if not text:
            return False
        combined_meta = dict(metadata or {})
        combined_meta.update(kwargs)
        if combined_meta:
            envelope = QueryEnvelope(text=text, **combined_meta)
    else:
        return False

    with STATE_LOCK:
        item = envelope if envelope is not None else text
        if STATE.get("voice_query") or STATE.get("thinking") or STATE.get("speaking"):
            if STATE.get("navigation_active", False):
                if len(_NAV_UTTERANCE_QUEUE) < _NAV_UTTERANCE_QUEUE_MAX:
                    _NAV_UTTERANCE_QUEUE.append(item)
                    VOICE_QUERY_EVENT.set()
                    return True
            return False
        STATE["voice_query"] = item
        STATE["voice_query_envelope"] = (
            envelope.to_dict() if envelope is not None else None
        )
        VOICE_QUERY_EVENT.set()
        return True

def claim_voice_query() -> str:
    """Atomically claim the pending voice query and mark thinking.

    Clears voice_query and sets thinking=True inside the same critical
    section, then publishes the thinking audio status outside the lock.
    Returns the claimed query (str or QueryEnvelope) or an empty string when nothing is pending.
    """
    with STATE_LOCK:
        query = STATE.get("voice_query") or ""
        envelope_dict = STATE.get("voice_query_envelope")
        if not query:
            return ""
        STATE["voice_query"] = ""
        STATE["voice_query_envelope"] = None
        STATE["thinking"] = True
    publish_audio_status("thinking")

    if isinstance(query, QueryEnvelope):
        return query
    if isinstance(query, dict):
        return QueryEnvelope(query)
    if envelope_dict:
        env_copy = dict(envelope_dict)
        if "text" not in env_copy and query:
            env_copy["text"] = str(query)
        return QueryEnvelope(env_copy)
    return query

def get_voice_query_envelope() -> dict | None:
    """Trả về metadata envelope của query hiện tại thread-safe (sidecar state)."""
    with STATE_LOCK:
        env = STATE.get("voice_query_envelope")
        return dict(env) if env else None

def set_thinking(is_thinking: bool):
    with STATE_LOCK:
        STATE["thinking"] = is_thinking
        is_speaking = STATE.get("speaking", False)
    publish_audio_status("speaking" if is_speaking else ("thinking" if is_thinking else "idle"))

def set_speaking(is_speaking: bool, *, turn_gen: int | None = None):
    if is_speaking and not is_turn_generation_current(turn_gen):
        return
    with STATE_LOCK:
        STATE["speaking"] = is_speaking
        if is_speaking:
            STATE["speaking_start_time"] = time.time()
        else:
            STATE["speaking_start_time"] = 0.0
        is_thinking = STATE.get("thinking", False)
    publish_audio_status("speaking" if is_speaking else ("thinking" if is_thinking else "idle"))

def set_audio(audio_bytes: bytes):
    global STATE, AUDIO_DATA
    with AUDIO_LOCK:
        AUDIO_DATA = audio_bytes
    with STATE_LOCK:
        STATE["audio_version"] += 1

def clear_audio_queue():
    global AUDIO_QUEUE
    with AUDIO_QUEUE_LOCK:
        AUDIO_QUEUE = []
    with STATE_LOCK:
        STATE["audio_queue_count"] = 0

def push_audio_chunk(audio_bytes: bytes):
    global AUDIO_QUEUE
    if not audio_bytes:
        return
    with AUDIO_QUEUE_LOCK:
        AUDIO_QUEUE.append(audio_bytes)
        count = len(AUDIO_QUEUE)
    with STATE_LOCK:
        STATE["audio_queue_count"] = count
