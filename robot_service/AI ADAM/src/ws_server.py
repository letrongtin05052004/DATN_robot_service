import asyncio
import json
import logging
import sys
import threading
import time
from typing import Callable, Optional, Set
from websockets.asyncio.server import serve, Server

from src.language_policy import validate_vietnamese_text, OUTPUT_LANGUAGE_FALLBACK
from src.speech_timeline import validate_timing

if sys.platform.startswith('win'):
    try:
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        if hasattr(sys.stderr, 'reconfigure'):
            sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

def safe_print(msg: str):
    try:
        print(msg)
    except Exception:
        try:
            print(msg.encode('ascii', errors='ignore').decode('ascii'))
        except Exception:
            pass

logger = logging.getLogger("RobotWSServer")


def _trace_id(value) -> str:
    """repr + cắt ngắn ID cho log: chống log injection, không lộ payload/text."""
    try:
        text = value if isinstance(value, str) else str(value)
    except Exception:
        text = "<unprintable>"
    return repr(text[:64])


def _log_ws_trace(msg_id, queue_ms, lock_wait_ms, send_ms, outcome, event_mono=None, event_wall=None) -> None:
    def _fmt(v):
        return "None" if v is None else f"{v:.2f}"

    def _stamp(v):
        return "None" if v is None else f"{v:.3f}"

    safe_print(
        f"[WS Trace] msg_id={_trace_id(msg_id)} outcome={outcome} "
        f"queue_ms={_fmt(queue_ms)} lock_wait_ms={_fmt(lock_wait_ms)} "
        f"send_ms={_fmt(send_ms)} event_mono={_stamp(event_mono)} "
        f"event_wall={_stamp(event_wall)}"
    )

class RobotWebSocketServer:
    """
    WebSocket Server thời gian thực kết nối Backend AI ADAM với Adam Face Tablet.
    Chạy trên cổng 8765 (0.0.0.0) qua USB Tethering / Wi-Fi / ADB.
    Hỗ trợ broadcast thread-safe các sự kiện: emotion, speaking, subtitle, state, gaze.
    """

    def __init__(self, host: str = "0.0.0.0", port: int = 8765):
        self.host = host
        self.port = port
        self._clients: Set = set()
        self._clients_lock = threading.Lock()
        self._send_locks: dict = {}
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._server: Optional[Server] = None
        self._running = False
        self._action_callbacks = []
        self._latest_battery_payload: dict = {
            "type": "battery",
            "v": 1,
            "seq": 0,
            "boot": "",
            "status": "unknown",
            "percent": None,
            "percent_state": "unknown",
            "voltage_v": None,
            "warning": 0,
            "charging": None,
            "charging_source": "none",
            "charging_basis": None,
            "age_ms": None,
        }

    def register_action_callback(self, cb: Callable[[str, dict], None]):
        """Đăng ký callback nhận hành động từ Tablet (ví dụ wake_up, stop_speaking)."""
        self._action_callbacks.append(cb)

    def start(self):
        """Khởi động WebSocket server trong thread riêng."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, name="WebSocketServerThread", daemon=True)
        self._thread.start()

    def _run_loop(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._main())

    async def _main(self):
        self._stop_event = asyncio.Event()
        safe_print(f"[WS Server] Đang khởi động WebSocket Server tại ws://{self.host}:{self.port} ...")
        async with serve(self._handle_client, self.host, self.port) as server:
            self._server = server
            safe_print(f"[WS Server] -> Đã sẵn sàng kết nối tại ws://{self.host}:{self.port}")
            await self._stop_event.wait()

    async def _handle_client(self, websocket):
        client_addr = websocket.remote_address
        safe_print(f"[WS Server] Tablet đã kết nối từ: {client_addr}")
        with self._clients_lock:
            self._clients.add(websocket)

        # Gửi lời chào / trạng thái ban đầu
        try:
            init_payload = {
                "type": "state",
                "connected": True,
                "listening": True,
                "conversation_active": False,
                "message": "Connected to AI ADAM Robot Backend"
            }
            await websocket.send(json.dumps(init_payload, ensure_ascii=False))
            with self._clients_lock:
                bat_snapshot = dict(self._latest_battery_payload)
            await websocket.send(json.dumps(bat_snapshot, ensure_ascii=False))
        except Exception as e:
            safe_print(f"[WS Server] Lỗi gửi tin khởi tạo: {e}")

        try:
            async for raw_message in websocket:
                try:
                    data = json.loads(raw_message)
                    action = data.get("action", "")
                    if action:
                        safe_print(f"[WS Server] Nhận action từ Tablet ({client_addr}): {action}")
                        for cb in self._action_callbacks:
                            try:
                                cb(action, data)
                            except Exception as cb_err:
                                safe_print(f"[WS Server] Lỗi thực thi callback action: {cb_err}")
                except json.JSONDecodeError:
                    safe_print(f"[WS Server] Nhận dữ liệu không phải JSON: {raw_message}")
        except Exception as e:
            # Client ngắt kết nối hoặc rút cáp USB
            pass
        finally:
            with self._clients_lock:
                self._clients.discard(websocket)
                self._send_locks.pop(websocket, None)
            safe_print(f"[WS Server] Tablet đã ngắt kết nối: {client_addr}")

    async def _send_to_client(self, ws, message: str, trace=None):
        lock_began = time.monotonic()
        with self._clients_lock:
            if ws not in self._clients:
                if trace is not None:
                    trace["outcome"] = "dropped"
                return
            lock = self._send_locks.setdefault(ws, asyncio.Lock())
        try:
            async with lock:
                if trace is not None:
                    trace["lock_wait_ms"] = (time.monotonic() - lock_began) * 1000.0
                with self._clients_lock:
                    if ws not in self._clients:
                        if trace is not None:
                            trace["outcome"] = "dropped"
                        return
                send_began = time.monotonic()
                await asyncio.wait_for(ws.send(message), timeout=1.0)
                if trace is not None:
                    trace["outcome"] = "sent"
                    trace["send_ms"] = (time.monotonic() - send_began) * 1000.0
        except Exception as e:
            if trace is not None:
                trace["outcome"] = "failure"
            safe_print(f"[WS Server] Lỗi gửi client {getattr(ws, 'remote_address', 'unknown')}: {e}")
            with self._clients_lock:
                self._clients.discard(ws)
                self._send_locks.pop(ws, None)
            try:
                await asyncio.wait_for(ws.close(), timeout=0.5)
            except Exception:
                pass
        finally:
            # Mốc thật của client này, chốt ngay lúc gửi xong/lỗi (không lấy sau gather)
            # nên peer chậm không kéo lệch log của peer nhanh.
            if trace is not None:
                trace["event_mono"] = time.monotonic()
                trace["event_wall"] = time.time()

    async def _broadcast_async(self, message: str, queued_mono=None, msg_id=None):
        with self._clients_lock:
            clients_snapshot = list(self._clients)
        queue_ms = None
        if queued_mono is not None:
            queue_ms = (time.monotonic() - queued_mono) * 1000.0
        if not clients_snapshot:
            if queued_mono is not None:
                _log_ws_trace(msg_id, queue_ms, None, None, "no_clients", time.monotonic(), time.time())
            return
        traces = {}
        await asyncio.gather(
            *(
                self._send_to_client(
                    ws,
                    message,
                    trace=(
                        traces.setdefault(
                            id(ws), {"msg_id": msg_id, "queue_ms": queue_ms}
                        )
                        if queued_mono is not None
                        else None
                    ),
                )
                for ws in clients_snapshot
            ),
            return_exceptions=True,
        )
        if queued_mono is not None:
            for ws in clients_snapshot:
                t = traces.get(id(ws), {})
                _log_ws_trace(
                    t.get("msg_id"),
                    t.get("queue_ms"),
                    t.get("lock_wait_ms"),
                    t.get("send_ms"),
                    t.get("outcome", "unknown"),
                    t.get("event_mono"),
                    t.get("event_wall"),
                )

    def broadcast_sync(self, payload: dict):
        """Hàm an toàn luồng (thread-safe) gửi JSON tới tất cả các Tablet đang kết nối."""
        if not self._loop or not self._loop.is_running():
            return
        try:
            message = json.dumps(payload, ensure_ascii=False)
            msg_id = payload.get("message_id")
            queued_mono = time.monotonic() if msg_id is not None else None
            asyncio.run_coroutine_threadsafe(
                self._broadcast_async(message, queued_mono=queued_mono, msg_id=msg_id),
                self._loop,
            )
        except Exception as e:
            safe_print(f"[WS Server] Lỗi broadcast_sync: {e}")

    # ==========================
    # CÁC HÀM TIỆN ÍCH PHÁT SỰ KIỆN
    # ==========================

    def send_emotion(self, emotion: str, decision_id: Optional[str] = None, has_choreography: bool = False):
        """
        Cập nhật biểu cảm trên Tablet:
        THINKING, HAPPY, NORMAL, BIG_SMILE, ANGRY, SLEEPY,...
        """
        payload = {
            "type": "emotion",
            "value": str(emotion).strip().upper()
        }
        if decision_id:
            payload["decision_id"] = str(decision_id)
        if has_choreography:
            payload["has_choreography"] = True
        self.broadcast_sync(payload)

    def send_speaking(self, is_speaking: bool):
        """
        Đồng bộ khẩu hình môi theo âm thanh TTS:
        true: môi mấp máy nói
        false: môi dừng
        """
        self.broadcast_sync({
            "type": "speaking",
            "value": bool(is_speaking)
        })

    def send_emotion_cue(
        self,
        value: str,
        duration_ms: int = 3000,
        source: str = "orchestrator",
        decision_id: Optional[str] = None,
        has_choreography: bool = False,
    ):
        """Gửi transient emotion cue tương thích ngược tới Tablet."""
        payload = {
            "type": "emotion_cue",
            "value": str(value).strip().upper(),
            "duration_ms": int(duration_ms),
            "source": str(source),
        }
        if decision_id:
            payload["decision_id"] = str(decision_id)
        if has_choreography:
            payload["has_choreography"] = True
        self.broadcast_sync(payload)

    def send_emotion_choreography(self, payload: dict):
        """Gửi chuỗi choreography (lead/primary/settle) version 1.0 tới Tablet."""
        if not isinstance(payload, dict):
            return
        data = dict(payload)
        data["type"] = "emotion_choreography"
        if "version" not in data:
            data["version"] = "1.0"
        if "timestamp_ms" not in data:
            data["timestamp_ms"] = int(time.time() * 1000)
        self.broadcast_sync(data)

    def send_cancel_choreography(self, turn_id: Optional[str] = None, generation: Optional[int] = None):
        """Hủy bỏ chuỗi choreography đang diễn ra khi bị interrupt hoặc chuyển lượt mới."""
        self.broadcast_sync({
            "type": "cancel_choreography",
            "turn_id": str(turn_id) if turn_id else "",
            "generation": int(generation) if generation is not None else 0,
            "timestamp_ms": int(time.time() * 1000),
        })

    def send_emotion_runtime(
        self,
        current_emotion: str,
        counts: dict,
        source: str = "",
        reason: str = "",
        ranked_candidates: Optional[list] = None,
        unused_emotions: Optional[list] = None,
        recent_history: Optional[list] = None,
        decision_id: Optional[str] = None,
    ):
        """Gửi telemetry runtime emotion và count snapshot cho tablet/debug client; client cũ bỏ qua an toàn."""
        payload = {
            "type": "emotion_runtime",
            "current_emotion": str(current_emotion).strip().upper(),
            "counts": dict(counts),
            "source": str(source),
            "reason": str(reason),
            "timestamp_ms": int(time.time() * 1000),
        }
        if decision_id:
            payload["decision_id"] = str(decision_id)
        if ranked_candidates is not None:
            payload["ranked_candidates"] = ranked_candidates
        if unused_emotions is not None:
            payload["unused_emotions"] = unused_emotions
        if recent_history is not None:
            payload["recent_history"] = recent_history
        self.broadcast_sync(payload)


    def send_mouth_active(self, active: bool, message_id: Optional[str] = None, duration_ms=None):
        """Gửi trạng thái mouth envelope (mở/đóng miệng) theo playback thật.
        Tách biệt với send_speaking() vốn dùng cho conversation activity lock.
        duration_ms: thời lượng audio thực (ms) từ ACK playing, chỉ gắn khi active và positive."""
        payload = {
            "type": "mouth",
            "active": bool(active)
        }
        if message_id is not None:
            payload["message_id"] = str(message_id)
        if active and isinstance(duration_ms, (int, float)) and not isinstance(duration_ms, bool) and duration_ms > 0:
            payload["duration_ms"] = duration_ms
        self.broadcast_sync(payload)

    def send_subtitle(self, text: str, append: bool = False, color: Optional[str] = None, typing: bool = False, message_id: Optional[str] = None, prevalidated: bool = False, timing: Optional[dict] = None):
        """
        Gửi phụ đề chữ hiển thị dưới cằm Robot:
        - text: nội dung chữ
        - append: true (nối tiếp từ), false (thay thế toàn bộ)
        - color: màu chữ neon (ví dụ '#00F3FF' hoặc '#FFA500')
        - typing: true (có con trỏ nhấp nháy ▌)
        - message_id: định danh segment audio tương ứng (tùy chọn, để đồng bộ phụ đề với playback)
        - prevalidated: true khi segment đã được process_question kiểm tra ở cấp toàn câu;
          chỉ khi đó mới bỏ validate lại đoạn ngắn. Mặc định False giữ guard cho mọi caller khác.
        - timing: dict chứa dữ liệu đồng bộ miệng (nếu có) sẽ được validate qua validate_timing.
          Nếu hợp lệ, attach kết quả chuẩn hóa vào payload. Nếu không hợp lệ hoặc text bị
          thay thế bởi language guard, timing sẽ bị bỏ qua.
        """
        text_replaced = False
        if text and not prevalidated:
            decision = validate_vietnamese_text(text)
            if decision.reason == "technical_name_list" and typing:
                # Con trỏ gõ cho tên kỹ thuật chưa phải caption đầy đủ; caption
                # đầy đủ đã gửi với typing=False nên không ghi đè.
                return
            if not decision.allowed:
                logger.warning("subtitle blocked: reason=%s", decision.reason)
                if typing:
                    # Prefix đang gõ (typing=True) chưa đủ tín hiệu Việt: bỏ qua
                    # broadcast để không ghi đè full caption đã gửi cùng message_id.
                    # Không phát raw ngoại ngữ, không phát apology sai audio.
                    return
                text = OUTPUT_LANGUAGE_FALLBACK
                text_replaced = True
        payload = {
            "type": "subtitle",
            "text": text,
            "append": bool(append),
            "typing": bool(typing)
        }
        if color:
            payload["color"] = color
        if message_id is not None:
            payload["message_id"] = str(message_id)
        if timing is not None:
            if not text_replaced:
                try:
                    normalized = validate_timing(timing, text)
                    if normalized is not None:
                        payload["timing"] = normalized
                    else:
                        logger.warning("subtitle timing omitted: validation_failed")
                except Exception:
                    logger.warning("subtitle timing omitted: unexpected_error")
            else:
                logger.warning("subtitle timing omitted: text_replaced_with_fallback")
        self.broadcast_sync(payload)

    def send_state(
        self,
        listening: bool = True,
        conversation_active: bool = False,
        session_id: Optional[str] = None,
    ):
        """Cập nhật trạng thái hội thoại và lắng nghe của Robot kèm session_id nếu có."""
        payload = {
            "type": "state",
            "listening": bool(listening),
            "conversation_active": bool(conversation_active),
        }
        if session_id is not None:
            payload["session_id"] = str(session_id)
        self.broadcast_sync(payload)

    def send_gaze(
        self,
        x: float,
        y: float,
        face_detected: bool,
        confidence: float = 0.0,
        source_timestamp_ms: Optional[int] = None,
        user_emotion: Optional[str] = None,
        gesture: Optional[str] = None,
        gesture_seq: Optional[int] = None,
        gesture_session_id: Optional[str] = None,
        session_face_present: Optional[bool] = None,
        session_id: Optional[str] = None,
    ):
        """Send a bounded gaze sample with owner presence and session context."""
        payload = {
            "type": "gaze",
            "x": max(-1.0, min(1.0, float(x))),
            "y": max(-1.0, min(1.0, float(y))),
            "confidence": max(0.0, min(1.0, float(confidence))),
            "face_detected": bool(face_detected),
            "sent_at_ms": int(time.time() * 1000),
        }
        if source_timestamp_ms is not None:
            payload["source_timestamp_ms"] = int(source_timestamp_ms)
        if user_emotion is not None and str(user_emotion).strip():
            payload["user_emotion"] = str(user_emotion).strip().lower()
        if gesture is not None:
            payload["gesture"] = str(gesture).strip().lower()
        if gesture_seq is not None:
            payload["gesture_seq"] = int(gesture_seq)
        if gesture_session_id is not None and str(gesture_session_id).strip():
            payload["gesture_session_id"] = str(gesture_session_id).strip()
        if session_face_present is not None:
            payload["session_face_present"] = bool(session_face_present)
        if session_id is not None:
            payload["session_id"] = str(session_id)
        self.broadcast_sync(payload)

    def send_battery(self, payload: dict):
        """Lưu snapshot pin mới nhất (để replay khi Tablet kết nối) và broadcast."""
        if not isinstance(payload, dict):
            return
        data = dict(payload)
        data["type"] = "battery"
        data.setdefault("v", 1)
        with self._clients_lock:
            self._latest_battery_payload = dict(data)
        self.broadcast_sync(data)

    def stop(self):
        """Dừng server nhẹ nhàng."""
        self._running = False
        if hasattr(self, '_stop_event') and self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._stop_event.set)
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None
        safe_print("[WS Server] Đã dừng WebSocket Server.")

# Instance mặc định toàn cục
_default_server: Optional[RobotWebSocketServer] = None

def get_server(host: str = "0.0.0.0", port: int = 8765) -> RobotWebSocketServer:
    global _default_server
    if _default_server is None:
        _default_server = RobotWebSocketServer(host, port)
    return _default_server
