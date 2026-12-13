#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Robot ADAM AI Service - Backend thời gian thực (Standalone Service)
Kết nối:
  1. Tablet Android (Adam Face) qua WebSocket (ws://0.0.0.0:8765)
  2. Raspberry Pi 5 qua MQTT (Micro INMP441, Loa MAX98375A, Camera AI)
  3. LLM Ollama & LangChain RAG (AdmissionAssistant)
  4. TTS Engine (Edge-TTS)
"""

import os
import sys
import time
import re
import json
import queue
import signal
import shutil
import socket
import subprocess
import threading
import uuid
import hashlib
import inspect
from pathlib import Path
from typing import Optional, Dict, Set, List


if sys.platform.startswith('win'):
    try:
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        if hasattr(sys.stderr, 'reconfigure'):
            sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


BASE_DIR = Path(__file__).resolve().parent
ROBOT_SERVICE_DIR = BASE_DIR.parent
LOG_DIR = ROBOT_SERVICE_DIR / "log"


def _ensure_project_python():
    """Tự chuyển sang Python trong venv khi người dùng chạy `python robot_backend.py`."""
    if not sys.platform.startswith("win"):
        return

    try:
        current_python = Path(sys.executable).resolve()
    except OSError:
        current_python = None

    candidates = [
        BASE_DIR / "venv" / "Scripts" / "python.exe",
        BASE_DIR / ".venv" / "Scripts" / "python.exe",
    ]

    # Không re-exec nếu tiến trình đã chạy trong một trong các môi trường dự án.
    for candidate in candidates:
        try:
            if candidate.exists() and current_python == candidate.resolve():
                return
        except OSError:
            continue

    if os.environ.get("ADAM_VENV_REEXEC") == "1":
        return

    # File python.exe của một venv vẫn có thể tồn tại dù Python gốc đã bị gỡ.
    # Chỉ chọn interpreter thực sự chạy được, ưu tiên tên `venv` cũ để tương thích.
    venv_python = None
    for candidate in candidates:
        if not candidate.exists():
            continue
        try:
            probe = subprocess.run(
                [str(candidate), "--version"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if probe.returncode == 0:
            venv_python = candidate
            break

    if venv_python is None:
        return

    print(f"[AI ADAM] Chuyển sang môi trường Python của dự án: {venv_python}", flush=True)
    child_environment = os.environ.copy()
    child_environment["ADAM_VENV_REEXEC"] = "1"
    child_environment["PYTHONUNBUFFERED"] = "1"
    exit_code = subprocess.call(
        [str(venv_python), *sys.argv],
        cwd=str(BASE_DIR),
        env=child_environment,
    )
    raise SystemExit(exit_code)


def _ollama_is_ready(timeout=1.0):
    """Kiểm tra Ollama có đang lắng nghe tại cổng local mặc định hay không."""
    try:
        with socket.create_connection(("127.0.0.1", 11434), timeout=timeout):
            return True
    except OSError:
        return False


def _find_ollama_executable():
    candidates = []
    from_path = shutil.which("ollama")
    if from_path:
        candidates.append(Path(from_path))

    if sys.platform.startswith("win"):
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            candidates.append(Path(local_app_data) / "Programs" / "Ollama" / "ollama.exe")

    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _ensure_ollama_running(wait_seconds=30.0):
    """Tự khởi động Ollama nếu cần và chờ API local sẵn sàng."""
    if _ollama_is_ready():
        print("[AI ADAM] Ollama đã hoạt động tại http://127.0.0.1:11434")
        return

    ollama_executable = _find_ollama_executable()
    if ollama_executable is None:
        raise RuntimeError(
            "Không tìm thấy Ollama. Hãy cài Ollama hoặc thêm ollama.exe vào PATH."
        )

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stdout_log = open(LOG_DIR / "ollama_stdout.log", "ab", buffering=0)
    stderr_log = open(LOG_DIR / "ollama_stderr.log", "ab", buffering=0)
    creation_flags = subprocess.CREATE_NO_WINDOW if sys.platform.startswith("win") else 0

    print(f"[AI ADAM] Ollama chưa chạy, đang tự khởi động: {ollama_executable}")
    process = subprocess.Popen(
        [str(ollama_executable), "serve"],
        cwd=str(BASE_DIR),
        stdin=subprocess.DEVNULL,
        stdout=stdout_log,
        stderr=stderr_log,
        creationflags=creation_flags,
    )
    stdout_log.close()
    stderr_log.close()

    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        if _ollama_is_ready():
            print("[AI ADAM] Ollama đã sẵn sàng tại http://127.0.0.1:11434")
            return
        if process.poll() is not None:
            raise RuntimeError(
                f"Ollama dừng bất thường (mã lỗi {process.returncode}). "
                f"Xem log tại {LOG_DIR}."
            )
        time.sleep(0.5)

    raise RuntimeError(
        f"Ollama không sẵn sàng sau {wait_seconds:.0f} giây. Xem log tại {LOG_DIR}."
    )


_ensure_project_python()
_ensure_ollama_running()

# Thêm thư mục hiện tại vào PYTHONPATH
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src import config
from src.assistant import AdmissionAssistant, normalize_text, clean_voice_input
from src.language_policy import (
    validate_vietnamese_text,
    validate_output_text,
    INPUT_LANGUAGE_FALLBACK,
    OUTPUT_LANGUAGE_FALLBACK,
)
from src.tts_stream import download_tts, split_text_for_tts
from src.voice_listener import WakeWordListener, safe_print, log, repair_stt_semantic
import src.session_speech_context as speech_ctx

# B2b: câu hỏi tường minh yêu cầu ngắn gọn / đếm số câu -> bỏ social follow-up.
# Ranh giới từ tránh khớp sai "ngan" trong "nganh", "chot" trong tên sản phẩm.
_CONCISE_REQUEST_RE = re.compile(
    r"\bngan(?:\s+gon)?\b"
    r"|\bsuc\s+tich\b"
    r"|\btom\s+tat\b"
    r"|\bchot\b"
    r"|\bket\s+luan\b"
    r"|\b(?:mot|hai|ba)\s+cau\b(?!\s*(?:lac|hoi)\b)"
    r"|\b\d+\s*(?:[-\u2013\u2014]\s*\d+\s*)?cau\b(?!\s*(?:lac|hoi)\b)"
    r"|\b\d+\s+(?:den|toi)\s+\d+\s+cau\b(?!\s*(?:lac|hoi)\b)"
    r"|\b(?:mot|hai|ba|bon|nam)\s+(?:den|toi)\s+(?:mot|hai|ba|bon|nam)\s+cau\b"
)
def _get_callable_signature(fn):
    # If fn is a MagicMock with a real side_effect, use side_effect's signature.
    if hasattr(fn, 'side_effect') and callable(fn.side_effect) and not inspect.isclass(fn.side_effect) and not hasattr(fn.side_effect, 'side_effect'):
        try:
            return inspect.signature(fn.side_effect)
        except (TypeError, ValueError):
            pass
    return inspect.signature(fn)


def _param_supported(sig, param_name):
    """Return True if param_name is explicitly in signature or **kwargs is present."""
    if param_name in sig.parameters:
        return True
    return any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())


def _send_subtitle_compatible(ws_server, text, color=None, typing=False, message_id=None, timing=None, prevalidated=False):
    """Gửi phụ đề với các tham số tùy chọn được hỗ trợ bởi ws_server."""
    sig = _get_callable_signature(ws_server.send_subtitle)
    kwargs = {"color": color, "typing": typing}
    if message_id is not None and _param_supported(sig, "message_id"):
        kwargs["message_id"] = message_id
    if timing is not None and _param_supported(sig, "timing"):
        kwargs["timing"] = timing
    if prevalidated and _param_supported(sig, "prevalidated"):
        kwargs["prevalidated"] = True
    return ws_server.send_subtitle(text, **kwargs)


from src.ws_server import get_server
from src.battery_monitor import BatteryMonitor, LowBatteryAnnouncer
from src.gaze_bridge import GazeBridge
from src.user_affect import (
    get_voice_style,
    get_voice_style_for_emotion,
    TurnAffectTracker,
    SocialFollowupPolicy,
)

from src.emotion_policy import (
    EmotionPolicy,
    AdamEmotion,
    EmotionCatalog,
    EmotionEvent,
    EmotionDecision,
    SignalBundle,
    ChoreographyStep,
    EmotionChoreography,
    classify_runtime_context,
)
from src import camera_server

# Biến cờ kiểm soát vòng đời của tiến trình
_RUNNING = True
_CURRENT_INTERRUPT = threading.Event()
# Timeout chờ TTS cho từng câu (giây). Mặc định 30s để câu DeepSeek dài hoặc mạng chậm không bị bỏ rơi âm thanh.
TTS_ITEM_TIMEOUT_SECONDS = float(os.getenv("TTS_ITEM_TIMEOUT_SECONDS", "30.0"))

def signal_handler(sig, frame):
    global _RUNNING
    print("\n[AI ADAM] Nhận tín hiệu dừng (Ctrl+C). Đang tắt dịch vụ...")
    _RUNNING = False
    _CURRENT_INTERRUPT.set()

signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

class RobotBackendService:
    def __init__(self):
        print("=" * 60)
        print("   🤖 ROBOT ADAM - HỆ THỐNG DỊCH VỤ TRÍ TUỆ NHÂN TẠO 🤖   ")
        print("   Khoa Công nghệ Cơ khí - Đại học Công nghiệp TP.HCM     ")
        print("=" * 60)
        
        # 1. Khởi tạo WebSocket Server kết nối Tablet
        self.ws_server = get_server(host="0.0.0.0", port=8765)
        self.ws_server.register_action_callback(self.handle_tablet_action)
        self.low_battery_announcer = LowBatteryAnnouncer(
            threshold_percent=20,
            reset_percent=25,
            confirm_samples=3,
            cooldown_s=180.0,
        )
        self._low_battery_speak_lock = threading.Lock()
        self.battery_monitor = BatteryMonitor(
            ws_server=self.ws_server,
            on_battery=self._on_battery_update,
            broker_host=config.MQTT_BROKER_IP,
            broker_port=config.MQTT_PORT,
        )
        
        # 2. Khởi tạo Camera Server & MQTT Bridge
        self.camera_server = camera_server
        self.gaze_bridge = GazeBridge(self.ws_server, send_hz=15.0)
        from src.navigation.face_orient_policy import FaceOrientPolicy
        self.face_orient_policy = FaceOrientPolicy.from_env()
        self._face_orient_lock = threading.Lock()
        self._face_orient_last_motor_busy: bool = False
        self._face_orient_last_vision_rx_mono: Optional[float] = None
        self._face_orient_last_vision_payload: dict = {}
        self._face_orient_stop_event = threading.Event()
        self._face_orient_tick_started: bool = False
        with self.camera_server.STATE_LOCK:
            self.camera_server.STATE["face_orient_enabled"] = bool(self.face_orient_policy.enabled)
        if hasattr(self.camera_server, "set_face_orient_toggle_callback"):
            self.camera_server.set_face_orient_toggle_callback(self.set_face_orient_enabled)
        if self.face_orient_policy.enabled:
            self._ensure_face_orient_tick_thread()

        # Mouth sync theo playback thật
        self._mouth_lock = threading.Lock()
        self._playing_segments = set()
        self.camera_server.register_audio_ack_callback(self._on_audio_ack)
        self.emotion_policy = EmotionPolicy()
        self._last_seen_gesture_seq = -1
        self._last_seen_gesture_session_id = None
        # Đăng ký sole handler để derive owner presence trước khi forward sang GazeBridge
        self.camera_server.register_vision_callback(self._on_vision_update)
        
        # 3. Khởi tạo Trợ lý AI RAG
        print("[AI ADAM] Đang tải mô hình LLM & Cơ sở tri thức RAG...")
        self.assistant = AdmissionAssistant()
        try:
            self.assistant.get_context_str("warmup")
        except Exception:
            pass
        print("[AI ADAM] -> Cơ sở tri thức đã sẵn sàng.")
        
        # 4. Khởi tạo Wake Word Listener (lắng nghe từ micro Pi 5)
        self.wake_listener = WakeWordListener()
        self.wake_listener.feedback_callback = self._on_listener_feedback
        self.wake_listener.session_token_callback = self._get_listener_session_token
        self.wake_listener.correction_context_callback = self._get_listener_correction_context
        
        # Hàng đợi xử lý câu hỏi
        self.query_queue = queue.Queue()
        self._last_conversation_active = False
        self.social_policy = SocialFollowupPolicy(cooldown_turns=1)
        self.affect_min_observations = 3
        self.affect_min_duration = 1.0

        # Bộ đếm lỗi hệ thống theo cửa sổ thời gian (dùng để trigger DIZZY thực tế)
        self._error_lock = threading.Lock()
        self._error_timestamps = []
        self._error_window_s = 60.0
        # Latch incident: đảm bảo mỗi incident chỉ phát restricted emotion đúng một lần theo ngưỡng
        self._error_incident_active = False
        self._error_dizzy_fired = False

        # Quản lý follow-up timer tập trung (hủy được, không dùng sleeping thread)
        self._followup_lock = threading.Lock()
        self._pending_followup_timer: Optional[threading.Timer] = None

        # Turn-scoped interrupt & voice barge-in state (idempotent, stale-safe)
        from src.barge_in_guard import SelfEchoGuard

        self._interrupt_lock = threading.Lock()
        self._active_turn_id: str = ""
        self._active_turn_gen: int = 0
        self._interrupted_turn_id: str = ""
        self.echo_guard = SelfEchoGuard()
        if hasattr(self.camera_server, "set_barge_in_callback"):
            self.camera_server.set_barge_in_callback(self.interrupt_current_turn)
        if hasattr(self.camera_server, "set_echo_guard"):
            self.camera_server.set_echo_guard(self.echo_guard)
        if hasattr(self.camera_server, "set_echo_recovery_callback"):
            self.camera_server.set_echo_recovery_callback(
                lambda prompt: threading.Thread(
                    target=self.speak_text, args=(prompt,), daemon=True
                ).start()
            )

        # Background Watcher theo dõi website Khoa Cơ khí IUH
        self._watcher_running = False
        self._watcher_thread = None

        # 5. Khởi tạo Bộ điều phối Tự hành & Phiên làm việc (NavigationCoordinator)
        self.nav_coordinator = self._init_navigation_coordinator()

        # Baseline startup emotion
        self._dispatch_runtime_emotion(
            AdamEmotion.DEFAULT,
            source="system_startup",
            reason="Khởi tạo dịch vụ Robot Backend với biểu cảm baseline mặc định",
        )

    def _init_navigation_coordinator(self):
        """Khởi tạo bộ điều phối dẫn đường tự hành (NavigationCoordinator)."""
        try:
            from src.navigation import (
                MqttNavClient,
                NavigationCoordinator,
                RoomRegistry,
                SessionModePolicy,
            )

            registry = RoomRegistry.from_defaults()
            mqtt_nav = MqttNavClient(
                broker_host=config.MQTT_BROKER_IP,
                broker_port=config.MQTT_PORT,
                goal_topic=getattr(config, "MQTT_NAV_GOAL_TOPIC", "robot/navigation/goal"),
                cancel_topic=getattr(config, "MQTT_NAV_CANCEL_TOPIC", "robot/navigation/cancel"),
                status_topic=getattr(config, "MQTT_NAV_STATUS_TOPIC", "robot/navigation/status"),
                pin_topic=getattr(config, "MQTT_VISION_PIN_TOPIC", "robot/vision/identity/pin"),
                pin_status_topic=getattr(
                    config, "MQTT_VISION_PIN_STATUS_TOPIC", "robot/vision/identity/pin_status"
                ),
            )
            policy = SessionModePolicy(
                reacquire_window_s=float(getattr(config, "NAV_REACQUIRE_TIMEOUT", 45.0)),
                ack_tts_cooldown_s=float(getattr(config, "NAV_ACK_TTS_COOLDOWN", 3.0)),
            )
            def _speak_nav(txt: str):
                log(f"🤖 [ROBOT ANSWER]: {txt}")
                safe_print(f"🤖 [ROBOT ANSWER]: {txt}")
                last_q = getattr(self, "_last_handled_query", None)
                raw_stt = getattr(last_q, "raw_stt", getattr(last_q, "text", str(last_q))) if last_q else ""
                log(f"💬 [ANSWER EVIDENCE] provider=navigation raw_stt={raw_stt!r} answer_len={len(txt)}")
                try:
                    client_to_use = getattr(self.camera_server, "_MQTT_CLIENT", None) or getattr(self.wake_listener, "mqtt_client", None)
                    if client_to_use is not None:
                        tel_packet = {
                            "last_provider": "navigation",
                            "raw_stt": raw_stt,
                            "cleaned_question": raw_stt,
                            "answer": txt,
                            "timestamp": time.time(),
                        }
                        client_to_use.publish(
                            "robot/ai/turn_telemetry",
                            json.dumps(tel_packet, ensure_ascii=False),
                            qos=1
                        )
                except Exception:
                    pass
                self.speak_text(txt, emotion_before=AdamEmotion.ATTENTIVE, color="#00F3FF")

            return NavigationCoordinator(
                registry=registry,
                mqtt_client=mqtt_nav,
                session_manager=self.assistant.session_manager,
                camera_server_mod=self.camera_server,
                ws_server=self.ws_server,
                speak_fn=_speak_nav,
                execute_qa_fn=self.process_question,
                end_session_fn=self._end_session_from_navigation,
                policy=policy,
                queue_max_size=int(getattr(config, "NAV_QUEUE_MAX_SIZE", 5)),
            )
        except Exception as nav_err:
            print(f"[AI ADAM] Cảnh báo: Không thể khởi tạo NavigationCoordinator ({nav_err}).")
            return None

    def _end_session_from_navigation(self, reason: str = "navigation_ended") -> None:
        """Đóng phiên hội thoại từ phía NavigationCoordinator (vd: hết 45s chờ tại điểm đến hoặc lệnh về trạm)."""
        curr_state = self.assistant.session_manager.get_state()
        ended_sess_id = (
            curr_state.session_id
            if curr_state is not None
            else self.assistant.session_manager.last_ended_session_id
        )
        self.assistant.end_session(reason=reason)
        self.social_policy.reset()
        with self.camera_server.STATE_LOCK:
            self.camera_server.STATE["conversation_active"] = False
        self._last_conversation_active = False
        try:
            self.ws_server.send_state(
                listening=True,
                conversation_active=False,
                session_id=ended_sess_id,
            )
        except Exception:
            pass

    def _record_system_error(
        self,
        source: str = "system_error",
        reason: str = "system_error",
        error: Optional[Exception] = None,
    ):
        """Ghi nhận lỗi hệ thống/phần cứng theo cửa sổ thời gian với incident latch.

        Audio (audio_playback_failed): chỉ ghi log, không bao giờ phát restricted emotion
        (không SWEATING, không DIZZY).
        Non-audio severe: lỗi 6 phát đúng một DIZZY (follow_up NORMAL);
        các lỗi sau không lặp. Không phát SWEATING ở ngưỡng 3.
        """
        now = time.monotonic()
        is_audio = source == "audio_playback_failed"

        dispatch_emotion: Optional[str] = None
        dispatch_source = source
        dispatch_reason = reason
        dispatch_duration_ms: Optional[int] = None
        dispatch_follow_up: Optional[str] = None
        dispatch_follow_up_delay_ms: Optional[int] = None

        with self._error_lock:
            # Cửa sổ cũ hết hạn -> reset incident latch để incident mới hoạt động lại
            if self._error_timestamps and (now - self._error_timestamps[-1]) > self._error_window_s:
                self._error_timestamps = []
                self._error_incident_active = False
                self._error_dizzy_fired = False

            self._error_timestamps = [t for t in self._error_timestamps if now - t <= self._error_window_s]
            self._error_timestamps.append(now)
            error_count = len(self._error_timestamps)
            self._error_incident_active = True

            if is_audio:
                # Lỗi audio chỉ ghi log, không bao giờ phát restricted emotion.
                pass
            else:
                if error_count >= 6 and not self._error_dizzy_fired:
                    self._error_dizzy_fired = True
                    dispatch_emotion = AdamEmotion.DIZZY
                    dispatch_source = f"{source}_threshold"
                    dispatch_reason = f"Chuỗi lỗi hệ thống nghiêm trọng ({error_count} lỗi): {reason}"
                    dispatch_duration_ms = 2500
                    dispatch_follow_up = AdamEmotion.NORMAL
                    dispatch_follow_up_delay_ms = 2500

        err_msg = f" (chi tiết: {error})" if error else ""
        if dispatch_emotion is not None:
            safe_print(
                f"[AI ADAM] [System Error Loop] Ngưỡng incident ({error_count} lỗi trong {self._error_window_s:.0f}s): "
                f"{source} - {reason}{err_msg} -> {dispatch_emotion}"
            )
            self._dispatch_runtime_emotion(
                dispatch_emotion,
                source=dispatch_source,
                reason=dispatch_reason,
                duration_ms=dispatch_duration_ms,
                follow_up=dispatch_follow_up,
                follow_up_delay_ms=dispatch_follow_up_delay_ms,
            )
        else:
            safe_print(
                f"[AI ADAM] [System Error] Ghi nhận lỗi hệ thống ({error_count}): "
                f"{source} - {reason}{err_msg}"
            )

    def _record_system_success(self):
        """Kết thúc incident hiện tại khi hệ thống xử lý thành công.

        Clear toàn bộ timestamp và reset latch để một success/recovery
        mở incident mới: sáu lỗi non-audio kế tiếp có thể phát đúng một DIZZY.
        """
        with self._error_lock:
            self._error_timestamps.clear()
            self._error_incident_active = False
            self._error_dizzy_fired = False

    def reset_emotion_runtime_counts(self):
        """Reset bộ đếm biểu cảm runtime và bộ đếm lỗi hệ thống."""
        self.emotion_policy.reset_runtime_counts()
        with self._error_lock:
            self._error_timestamps.clear()
            self._error_incident_active = False
            self._error_dizzy_fired = False

    def _cancel_pending_followup(self):
        """Hủy bỏ timer follow-up đang chờ (nếu có) khi có turn mới, barge-in hoặc dispatch mới."""
        with self._followup_lock:
            if self._pending_followup_timer is not None:
                try:
                    self._pending_followup_timer.cancel()
                except Exception:
                    pass
                self._pending_followup_timer = None

    def _dispatch_runtime_emotion(
        self,
        emotion: str,
        source: str = "orchestrator",
        reason: str = "runtime_event",
        duration_ms: Optional[int] = None,
        follow_up: Optional[str] = None,
        follow_up_delay_ms: Optional[int] = None,
        choreography: Optional[EmotionChoreography] = None,
        ranked_candidates: Optional[list] = None,
        turn_id: Optional[str] = None,
        generation: Optional[int] = None,
        decision_id: Optional[str] = None,
    ):
        # Tạo / đồng bộ correlation metadata decision_id
        if decision_id is None:
            if choreography is not None and getattr(choreography, "decision_id", None):
                decision_id = choreography.decision_id
            else:
                decision_id = f"dec_{int(time.time()*1000)}_{uuid.uuid4().hex[:6]}"

        emotion_norm = str(emotion).strip().upper()
        counts = self.emotion_policy.record_runtime_dispatch(
            emotion_norm, source=source, reason=reason, decision_id=decision_id
        )
        if duration_ms is None:
            meta = self.emotion_policy.catalog.get(emotion_norm)
            duration_ms = meta.get("hold_duration_ms", 3000) if meta else 3000

        # Hủy follow-up timer cũ đang chờ nếu có để tránh stale callback
        self._cancel_pending_followup()

        has_choreo = bool(choreography is not None and hasattr(self.ws_server, "send_emotion_choreography"))

        # 1. Phát payload truyền thống (emotion và emotion_cue) kèm correlation metadata nếu có choreography
        # Client cũ chỉ đọc type/value/duration_ms nên tương thích 100%. Client mới nhận diện has_choreography để dedupe.
        if has_choreo:
            self.ws_server.send_emotion(emotion_norm, decision_id=decision_id, has_choreography=True)
            self.ws_server.send_emotion_cue(
                emotion_norm,
                duration_ms=duration_ms,
                source=source,
                decision_id=decision_id,
                has_choreography=True,
            )
            choreo_payload = choreography.to_dict()
            choreo_payload["decision_id"] = decision_id
            self.ws_server.send_emotion_choreography(choreo_payload)
        else:
            self.ws_server.send_emotion(emotion_norm)
            self.ws_server.send_emotion_cue(
                emotion_norm,
                duration_ms=duration_ms,
                source=source,
            )

        # 3. Phát telemetry runtime phong phú
        if hasattr(self.ws_server, "send_emotion_runtime"):
            self.ws_server.send_emotion_runtime(
                current_emotion=emotion_norm,
                counts=counts,
                source=source,
                reason=reason,
                ranked_candidates=[{"emotion": c[0], "score": round(c[1], 2), "breakdown": c[2]} for c in (ranked_candidates[:5] if ranked_candidates else [])] if ranked_candidates else None,
                unused_emotions=self.emotion_policy.get_unused_emotions(),
                recent_history=self.emotion_policy.controller._recent_history,
                decision_id=decision_id,
            )

        # 4. Settle / Follow-up an toàn:
        # Khi ĐÃ CÓ choreography, sequence choreography đã đảm nhiệm bước `settle`, KHÔNG tạo thêm follow-up thread/timer.
        # Khi KHÔNG CÓ choreography (legacy fallback), dùng cancellable threading.Timer có generation check, KHÔNG dùng sleeping thread.
        if follow_up and not has_choreo:
            delay_s = max(0.05, (follow_up_delay_ms or duration_ms) / 1000.0)
            expected_gen = self.emotion_policy.controller._current_generation if generation is None else generation
            def _timer_callback():
                with self._followup_lock:
                    self._pending_followup_timer = None
                if _RUNNING and not _CURRENT_INTERRUPT.is_set():
                    if self.emotion_policy.controller._current_generation == expected_gen:
                        self._dispatch_runtime_emotion(
                            follow_up,
                            source=f"followup_after_{emotion_norm.lower()}",
                            reason=f"Chuyển tiếp thân thiện sau biểu cảm mạnh {emotion_norm}",
                            generation=expected_gen,
                        )
            with self._followup_lock:
                timer = threading.Timer(delay_s, _timer_callback)
                timer.daemon = True
                self._pending_followup_timer = timer
                timer.start()


    def dispatch_runtime_emotion(self, emotion: str, source: str = "manual", reason: str = "manual_dispatch", **kwargs):
        """API công khai kích hoạt và ghi nhận biểu cảm runtime."""
        self._dispatch_runtime_emotion(emotion, source=source, reason=reason, **kwargs)

    def get_emotion_runtime_counts(self):
        """Trả về snapshot số lần thực phát của 27 emotion."""
        return self.emotion_policy.get_runtime_counts()

    def get_emotion_runtime_coverage(self):
        """Trả về tập hợp các emotion đã thực sự phát trong runtime."""
        return self.emotion_policy.get_runtime_coverage()

    def _ensure_face_orient_tick_thread(self) -> None:
        if not self._face_orient_tick_started:
            self._face_orient_tick_started = True
            threading.Thread(
                target=self._face_orient_tick_loop,
                name="face-orient-tick",
                daemon=True,
            ).start()

    def set_face_orient_enabled(self, enabled: bool) -> bool:
        """Hot-toggle conversation-scoped FACE_TURN wheel alignment from dashboard without restart."""
        want = bool(enabled)
        nav_coord = getattr(self, "nav_coordinator", None)
        mqtt_client = getattr(nav_coord, "mqtt_client", None) if nav_coord is not None else None
        now_mono = time.monotonic()
        now_ms = int(time.time() * 1000)
        with self._face_orient_lock:
            policy = self.face_orient_policy
            was_rotating = policy.state in ("ROTATING", "RETURNING_HOME")
            policy.enabled = want
            with self.camera_server.STATE_LOCK:
                self.camera_server.STATE["face_orient_enabled"] = want
            if want:
                self._ensure_face_orient_tick_thread()
            else:
                policy.state = "IDLE"
                policy.accumulated_yaw_rad = 0.0
                policy.motor_busy = False
                policy.gaze_center_hold = False
                policy._in_flight_req_id = None
                policy._cancel_pending_req_id = None
                self.gaze_bridge.set_center_hold(False)
                if hasattr(self.camera_server, "set_motor_busy"):
                    self.camera_server.set_motor_busy(False, tail_s=0.0, now_mono=now_mono)
                if self._face_orient_last_motor_busy:
                    self._face_orient_last_motor_busy = False
                    if mqtt_client is not None and hasattr(mqtt_client, "publish_motor_busy"):
                        mqtt_client.publish_motor_busy(busy=False, tail_s=0.0, ts_ms=now_ms)
                if was_rotating and mqtt_client is not None and hasattr(mqtt_client, "publish_face_turn_cancel"):
                    mqtt_client.publish_face_turn_cancel(reason="disabled_by_user", ts_ms=now_ms)
        print(f"[FaceOrient] Toggled enabled={want} via dashboard.")
        return want

    def _face_orient_tick_loop(self) -> None:
        """10Hz background tick for FaceOrientPolicy (watchdog, cancel-pending expiry, return-home)."""
        last_err_log = 0.0
        while not self._face_orient_stop_event.wait(0.10):
            try:
                session_mgr = self.assistant.session_manager
                presence_info = session_mgr.get_owner_presence_info()
                self._step_face_orient(
                    payload=None,
                    presence_info=presence_info,
                    session_active=session_mgr.has_active_session(),
                )
            except Exception as exc:
                now_m = time.monotonic()
                if (now_m - last_err_log) >= 10.0:
                    last_err_log = now_m
                    print(f"[FaceOrient] Tick error: {exc}")

    def _step_face_orient(self, payload: Optional[dict], presence_info: dict, session_active: bool) -> None:
        """Advance conversation-scoped FaceOrientPolicy (no-op when ADAM_FACE_ORIENT_ENABLED=false)."""
        policy = getattr(self, "face_orient_policy", None)
        if policy is None or not policy.enabled:
            return
        nav_coord = getattr(self, "nav_coordinator", None)
        mqtt_client = getattr(nav_coord, "mqtt_client", None) if nav_coord is not None else None
        now_mono = time.monotonic()
        now_ms = int(time.time() * 1000)

        with self._face_orient_lock:
            if payload is not None:
                self._face_orient_last_vision_rx_mono = now_mono
                self._face_orient_last_vision_payload = dict(payload)
            eff_payload = self._face_orient_last_vision_payload
            frame_rx_mono = self._face_orient_last_vision_rx_mono

            if mqtt_client is not None and hasattr(mqtt_client, "drain_face_turn_statuses"):
                for st in mqtt_client.drain_face_turn_statuses():
                    policy.on_turn_status(st, now_mono)

            if nav_coord is not None:
                nav_mode = getattr(nav_coord, "mode", None)
                nav_mode_val = getattr(nav_mode, "value", str(nav_mode or ""))
                has_active_goal = getattr(nav_coord, "active_goal", None) is not None
                # Allow face-orient while stationary during ARRIVED_REACQUIRE announcement;
                # strictly block during active motion/homing or whenever Nav2 has an active goal.
                if nav_mode_val == "ARRIVED_REACQUIRE" and not has_active_goal:
                    nav_busy = False
                else:
                    raw_nav_busy = getattr(nav_coord, "is_navigation_busy", False)
                    nav_busy = bool(raw_nav_busy() if callable(raw_nav_busy) else raw_nav_busy)
            else:
                nav_busy = False
            tts_speaking = bool(self.camera_server.STATE.get("speaking", False))
            if hasattr(self.camera_server, "get_vad_state"):
                vad_active, last_vad_mono = self.camera_server.get_vad_state(now_mono=now_mono)
            else:
                vad_active = bool(self.camera_server.STATE.get("vad_active", False))
                last_vad_mono = float(self.camera_server.STATE.get("last_vad_mono", 0.0) or 0.0)

            conv_active = bool(session_active) or bool(
                self.camera_server.STATE.get("conversation_active", False)
            )
            face_detected = bool(eff_payload.get("face_detected", False))
            try:
                face_count = int(eff_payload.get("face_count", 1 if face_detected else 0))
            except (TypeError, ValueError):
                face_count = 1 if face_detected else 0
            # Strict owner-only gate:
            # - If >1 face is in frame, `face_x` from Pi 5 picks the largest face (could be an intruder),
            #   so NEVER rotate when face_count != 1.
            # - When owner is bound, strictly require session_face_present == True (ignore strangers).
            # - Only during initial wake_up greeting (before owner binds) allow centering on sole face.
            owner_bound = bool(presence_info.get("owner_bound", False))
            cur_state = self.assistant.session_manager.get_state()
            owner_fid = getattr(cur_state, "owner_face_id", None) if cur_state is not None else None
            frame_face_ids = eff_payload.get("face_ids") or []
            in_current_frame = (owner_fid in frame_face_ids) if owner_fid else True
            if face_count != 1:
                owner_present = False
            elif owner_bound:
                owner_present = bool(presence_info.get("session_face_present", False)) and in_current_frame
            else:
                owner_present = bool(presence_info.get("session_face_present", False)) or (
                    conv_active and (not session_active) and face_detected
                )

            # Prefer unsmoothed `raw_face_x` to eliminate ~300-400ms camera EMA lag
            raw_fx = eff_payload.get("raw_face_x")
            if raw_fx is not None:
                try:
                    face_x_val = float(raw_fx)
                except (TypeError, ValueError):
                    face_x_val = float(eff_payload.get("face_x", 0.0) or 0.0)
            else:
                face_x_val = float(eff_payload.get("face_x", 0.0) or 0.0)

            action = policy.step_vision(
                now_mono=now_mono,
                now_ms=now_ms,
                frame_rx_mono=frame_rx_mono,
                face_detected=face_detected,
                face_x=face_x_val,
                session_active=conv_active,
                session_id=presence_info.get("session_id"),
                owner_present=owner_present,
                nav_busy=nav_busy,
                tts_speaking=tts_speaking,
                vad_active=vad_active,
                last_vad_mono=last_vad_mono,
            )

            self.gaze_bridge.set_center_hold(policy.gaze_center_hold)
            if hasattr(self.camera_server, "set_motor_busy"):
                self.camera_server.set_motor_busy(policy.motor_busy, tail_s=0.30, now_mono=now_mono)
            if policy.motor_busy != self._face_orient_last_motor_busy:
                self._face_orient_last_motor_busy = policy.motor_busy
                if mqtt_client is not None and hasattr(mqtt_client, "publish_motor_busy"):
                    mqtt_client.publish_motor_busy(busy=policy.motor_busy, tail_s=0.30, ts_ms=now_ms)

            if action is not None and mqtt_client is not None:
                if action.kind == "TURN":
                    mqtt_client.publish_face_turn(
                        req_id=action.req_id,
                        delta_yaw_rad=action.delta_yaw_rad,
                        ts_ms=action.ts_ms,
                        reason=action.reason,
                    )
                elif action.kind == "CANCEL":
                    mqtt_client.publish_face_turn_cancel(reason=action.reason, ts_ms=action.ts_ms)

    def _on_vision_update(self, payload: dict):
        """Lắng nghe sự kiện thị giác từ Camera Pi 5 để cập nhật owner presence và phản hồi gesture runtime."""
        # 1. Derive owner presence và cập nhật SessionManager
        session_mgr = self.assistant.session_manager
        session_mgr.update_vision_presence(payload)
        presence_info = session_mgr.get_owner_presence_info()

        # 2. Gate semantic gestures khi phiên active:
        # Strip gesture trước khi forward sang GazeBridge nếu owner vắng mặt hoặc face_count > 1
        raw_fc = payload.get("face_count", 1 if payload.get("face_detected") else 0)
        try:
            face_count = int(raw_fc)
        except (ValueError, TypeError):
            face_count = 1 if payload.get("face_detected") else 0

        if session_mgr.has_active_session():
            if not presence_info["session_face_present"] or face_count > 1:
                payload["gesture"] = None
                payload["gesture_seq"] = None
                payload["gesture_session_id"] = None

        # 3. Gắn session_face_present và session_id vào payload trước khi forward sang GazeBridge
        payload["session_face_present"] = presence_info["session_face_present"]
        payload["session_id"] = presence_info["session_id"]
        self._step_face_orient(payload, presence_info, session_mgr.has_active_session())
        self.gaze_bridge.handle(payload)

        detected = bool(payload.get("face_detected", False))
        gesture = payload.get("gesture")
        seq = payload.get("gesture_seq")
        session_id = payload.get("gesture_session_id")
        if not detected or not gesture or seq is None:
            return

        if session_id is not None and str(session_id).strip():
            curr_sess = str(session_id).strip()
            if curr_sess != getattr(self, "_last_seen_gesture_session_id", None):
                self._last_seen_gesture_session_id = curr_sess
                self._last_seen_gesture_seq = -1
            if seq <= getattr(self, "_last_seen_gesture_seq", -1):
                return
        else:
            if getattr(self, "_last_seen_gesture_seq", -1) != -1 and seq < self._last_seen_gesture_seq:
                self._last_seen_gesture_seq = -1
            if seq <= getattr(self, "_last_seen_gesture_seq", -1):
                return

        self._last_seen_gesture_seq = seq
        g = str(gesture).lower()
        if g in ("smile", "wink"):
            event = EmotionEvent(
                event_type=f"gesture_{g}",
                gesture=g,
                gesture_sustained=True,
                face_detected=detected,
                activity_context="idle",
            )
            decision = self.emotion_policy.decide(event)
            self._dispatch_runtime_emotion(
                decision.emotion,
                source=decision.source,
                reason=decision.reason,
                duration_ms=decision.duration_ms,
                follow_up=decision.follow_up,
                follow_up_delay_ms=decision.follow_up_delay_ms,
                choreography=decision.choreography,
                ranked_candidates=decision.ranked_candidates,
                turn_id=decision.turn_id,
                generation=decision.generation,
                decision_id=decision.decision_id,
            )
        # Blink chỉ điều khiển mắt qua GazeBridge, không phát semantic emotion.

    def _is_current_turn_message(self, message_id: str) -> bool:
        """Kiểm tra message_id có thuộc turn segments hiện hành của camera_server.

        Trả về True nếu camera_server cung cấp get_turn_segments và message_id
        nằm trong danh sách segment hiện hành. Nếu camera_server không hỗ trợ
        (không có method hoặc trả về None), trả về True để giữ hành vi cũ.
        """
        if not message_id:
            return False
        get_segments = getattr(self.camera_server, "get_turn_segments", None)
        if not callable(get_segments):
            return True
        try:
            segments = get_segments()
        except Exception as e:
            print(f"[AI ADAM] Lỗi get_turn_segments trong _on_audio_ack: {e}")
            return True
        if segments is None:
            return True
        try:
            for seg in segments:
                if isinstance(seg, dict):
                    if seg.get("message_id") == message_id:
                        return True
                elif getattr(seg, "message_id", None) == message_id:
                    return True
                elif seg == message_id:
                    return True
        except TypeError:
            return True
        return False

    def _is_terminal_segment(self, message_id: str) -> bool:
        """Kiểm tra segment đã ở trạng thái terminal (played/failed) chưa.

        Nếu camera_server không cung cấp thông tin trạng thái, trả về False
        để giữ hành vi cũ (chỉ dựa vào _playing_segments).
        """
        if not message_id:
            return False
        get_segments = getattr(self.camera_server, "get_turn_segments", None)
        if not callable(get_segments):
            return False
        try:
            segments = get_segments()
        except Exception:
            return False
        if not segments:
            return False
        try:
            for seg in segments:
                seg_id = None
                status = None
                if isinstance(seg, dict):
                    seg_id = seg.get("message_id")
                    status = seg.get("status") or seg.get("state")
                else:
                    seg_id = getattr(seg, "message_id", None)
                    status = getattr(seg, "status", None) or getattr(seg, "state", None)
                if seg_id != message_id:
                    continue
                if isinstance(seg, dict) and seg.get('cancel_requested'):
                    return True
                if status is None:
                    return False
                return str(status).lower() in ("played", "failed", "cancelled", "done", "completed", "error")
        except TypeError:
            return False
        return False

    def _send_mouth_active_with_duration(self, active: bool, message_id: str, duration_ms=None):
        """Gọi ws_server.send_mouth_active kèm duration_ms nếu signature hỗ trợ.

        Legacy ws mocks/methods không nhận duration_ms: fallback an toàn chỉ khi
        signature thiếu tham số, KHÔNG bỏ qua guard current/terminal hay đóng miệng.
        """
        send_mouth = getattr(self.ws_server, "send_mouth_active", None)
        if not callable(send_mouth):
            return
        if duration_ms is None:
            send_mouth(active, message_id=message_id)
            return
        try:
            send_mouth(active, message_id=message_id, duration_ms=duration_ms)
        except TypeError:
            send_mouth(active, message_id=message_id)

    def _on_audio_ack(self, message_id: str, status: str, duration_ms=None):
        """Callback thread-safe nhận trạng thái playback từ audio ACK.

        Chỉ chấp nhận ACK cho message_id thuộc turn segments hiện hành để tránh
        ACK cũ sau begin_turn/terminal mở miệng hoặc caption sai lượt.
        - playing: chỉ mở miệng nếu ID thuộc turn hiện hành và chưa terminal;
          forward duration_ms positive (nếu có) qua send_mouth_active.
        - played/failed: chỉ đóng ID đang active, tránh duplicate false.
        """
        with self._mouth_lock:
            if status == "playing":
                # P1-5: Block ONLY late playing ACKs belonging to an interrupted/cancelled turn,
                # so speak_text (greetings / nav / recovery) still opens mouth & sets speaking=True.
                if (
                    hasattr(self.camera_server, "is_message_turn_cancelled")
                    and self.camera_server.is_message_turn_cancelled(message_id)
                ):
                    return
                if not self._is_current_turn_message(message_id):
                    return
                if self._is_terminal_segment(message_id):
                    return
                if message_id in self._playing_segments:
                    return
                self._playing_segments.add(message_id)
                if hasattr(self.camera_server, "on_segment_playing_ack"):
                    self.camera_server.on_segment_playing_ack(message_id)
                valid_duration = None
                if isinstance(duration_ms, (int, float)) and not isinstance(duration_ms, bool) and duration_ms > 0:
                    valid_duration = duration_ms
                if not str(message_id or "").startswith("music_"):
                    self._send_mouth_active_with_duration(True, message_id, valid_duration)
                    self.ws_server.send_speaking(True)
                self.camera_server.set_speaking(True)
            elif status in ("played", "failed", "cancelled"):
                # ACK terminal cho ID không thuộc turn hiện hành: bỏ qua hoàn toàn
                # để không đóng miệng/caption của lượt đang phát.
                if not self._is_current_turn_message(message_id):
                    return
                if status in ('failed', 'cancelled'):
                    # Failed/cancelled: luôn clear caption cùng ID (kể cả chưa playing) để
                    # tablet không giữ nguyên câu chưa phát; clear TRƯỚC mouth false
                    # để tablet không chốt nguyên câu khi đóng miệng.
                    self.ws_server.send_subtitle("", message_id=message_id)
                    if message_id in self._playing_segments:
                        self._playing_segments.discard(message_id)
                        if not self._playing_segments:
                            self.ws_server.send_mouth_active(False, message_id=message_id)
                            self.ws_server.send_speaking(False)
                            self.camera_server.set_speaking(False)
                    if status == 'failed':
                        self._record_system_error(
                            source="audio_playback_failed",
                            reason="Phát âm thanh tại loa Pi thất bại",
                        )
                    return
                # played: chỉ đóng nếu ID này đang active; tránh duplicate false.
                if message_id not in self._playing_segments:
                    return
                self._playing_segments.discard(message_id)
                if not self._playing_segments:
                    self.ws_server.send_mouth_active(False, message_id=message_id)
                    self.ws_server.send_speaking(False)
                    self.camera_server.set_speaking(False)
                self._record_system_success()

    def _force_close_mouth(self):
        """Ép đóng miệng an toàn khi bị ngắt, lỗi, hoặc dọn turn."""
        with self._mouth_lock:
            self._playing_segments.clear()
        self.ws_server.send_mouth_active(False)

    def _on_battery_update(self, payload: dict) -> None:
        """Nhận telemetry pin từ BatteryMonitor; phát cảnh báo giọng nói khi pin <= 20%."""
        announcer = getattr(self, "low_battery_announcer", None)
        if announcer is None:
            return
        with self.camera_server.STATE_LOCK:
            busy = bool(
                self.camera_server.STATE.get("thinking", False)
                or self.camera_server.STATE.get("speaking", False)
                or getattr(self, "_music_playing", False)
            )
        pct = announcer.should_announce(payload, busy=busy)
        if pct is None:
            return
        msg = announcer.format_message(pct)

        def _speak_low_battery():
            if not self._low_battery_speak_lock.acquire(blocking=False):
                return
            try:
                log(f"🔋 [LOW BATTERY ALERT]: percent={pct}% -> {msg}")
                safe_print(f"[AI ADAM][Battery] Cảnh báo pin yếu ({pct}%): {msg}")
                self.speak_text(msg, emotion_before=AdamEmotion.SLEEPY, color="#FFA500")
            except Exception as err:
                print(f"[AI ADAM][Battery] Lỗi phát cảnh báo pin yếu: {err}")
            finally:
                self._low_battery_speak_lock.release()

        threading.Thread(target=_speak_low_battery, daemon=True).start()

    def handle_tablet_action(self, action: str, data: dict):
        """Xử lý các tương tác chạm từ màn hình Tablet."""
        print(f"[AI ADAM] Nhận tương tác Tablet: {action}")
        nav_coord = getattr(self, "nav_coordinator", None)
        if nav_coord is not None and nav_coord.handle_tablet_action(action, data):
            return
        if action == "wake_up":
            is_speaking_now = bool(self.camera_server.STATE.get("speaking", False))
            if getattr(self, "_music_playing", False) or is_speaking_now:
                self.interrupt_current_turn(source="tablet_stop_speaking")
                return
            self._dispatch_runtime_emotion(
                AdamEmotion.WELCOMING,
                source="tablet_touch",
                reason="Người dùng chạm mặt Robot để đánh thức",
            )
            with self.camera_server.STATE_LOCK:
                self.camera_server.STATE["conversation_active"] = True
            self.camera_server.publish_voice_query("__greeting__")
        elif action == "stop_speaking":
            self.interrupt_current_turn(source="tablet_stop_speaking")

    def interrupt_current_turn(self, source: str = "voice_barge_in", turn_id: str = "") -> bool:
        """Unified, turn-scoped, idempotent interrupt for voice barge-in and tablet stop_speaking.

        Returns True iff this call actively interrupted the current turn; False if ignored
        as stale (turn_id mismatch) or duplicate (already interrupted for this turn).
        """
        req_tid = str(turn_id or "").strip()
        with self._interrupt_lock:
            active_tid = str(self._active_turn_id or "").strip()
            if req_tid and active_tid and req_tid != active_tid:
                return False
            if active_tid and self._interrupted_turn_id == active_tid:
                return False
            if active_tid:
                self._interrupted_turn_id = active_tid
            _CURRENT_INTERRUPT.set()
            invalidate_fn = getattr(self.camera_server, "invalidate_turn_generation", None)
            if callable(invalidate_fn):
                invalidate_fn(active_tid or req_tid)

        cancel_audio = getattr(self.camera_server, "cancel_turn_audio", None)
        if callable(cancel_audio):
            try:
                canceled_ids = cancel_audio(turn_id=active_tid or req_tid)
            except TypeError:
                canceled_ids = cancel_audio()
            for message_id in canceled_ids:
                self.ws_server.send_subtitle("", message_id=message_id)
        self._cancel_pending_followup()
        self._force_close_mouth()
        self.ws_server.send_speaking(False)
        if hasattr(self.ws_server, "send_cancel_choreography"):
            self.ws_server.send_cancel_choreography(
                turn_id=getattr(self.emotion_policy.controller, "_current_turn_id", ""),
                generation=getattr(self.emotion_policy.controller, "_current_generation", 0),
            )
        self._dispatch_runtime_emotion(
            AdamEmotion.NORMAL,
            source=source,
            reason="Người dùng yêu cầu dừng nói" if source == "tablet_stop_speaking" else "Người dùng nói cắt ngang (voice barge-in)",
        )
        self.camera_server.set_thinking(False)
        self.camera_server.set_speaking(False)
        return True


    def _is_fme_web_sync_command(self, q_text: str, raw_stt: str = "") -> bool:
        """Nhận diện câu lệnh cập nhật / đồng bộ website Khoa Cơ khí IUH qua giọng nói."""
        for text in (q_text, raw_stt):
            if not text or not isinstance(text, str):
                continue
            norm = normalize_text(text).lower().strip()
            action_terms = ["cap nhat", "dong bo", "quet", "lay tin", "tai tin", "kiem tra", "update"]
            target_terms = ["web khoa", "website khoa", "web fme", "trang web", "tin tuc khoa", "bai viet web", "web truong", "fme", "website"]
            has_action = any(act in norm for act in action_terms)
            has_target = any(tgt in norm for tgt in target_terms)
            if has_action and has_target:
                return True
            direct_patterns = [
                "cap nhat web",
                "dong bo web",
                "cap nhat website",
                "dong bo website",
                "cap nhat tin web",
                "dong bo tin web",
            ]
            if any(p in norm for p in direct_patterns):
                return True
        return False

    def _handle_fme_web_sync_command(self, session, raw_stt: str):
        """Xử lý câu lệnh đồng bộ tin tức website Khoa Cơ khí IUH: phát thông báo, đồng bộ ngầm và báo kết quả."""
        log(f"⚡ [FME SYNC] Nhận lệnh giọng nói cập nhật tin tức web khoa: {raw_stt}")
        safe_print("[AI ADAM] ⚡ Nhận lệnh kích hoạt cập nhật tin tức Website Khoa Cơ khí...")
        
        # 1. Phát câu xác nhận bắt đầu cập nhật
        intro_text = "Dạ, em đang tiến hành kiểm tra và đồng bộ tin tức mới nhất từ website Khoa Cơ khí, anh chị đợi em một chút nhé ạ!"
        self.camera_server.set_thinking(True)
        self.ws_server.send_subtitle(intro_text, color="#00F3FF", typing=False)
        self.speak_text(intro_text, emotion_before=AdamEmotion.THINKING, color="#00F3FF")
        
        # 2. Gọi đồng bộ ngầm
        updated_items = None
        try:
            if str(ROBOT_SERVICE_DIR) not in sys.path:
                sys.path.insert(0, str(ROBOT_SERVICE_DIR))
            from tools.fme_web_watcher import sync_new_posts
            updated_items = sync_new_posts(limit=10, force_all=False)
        except Exception as e:
            log(f"❌ [FME SYNC ERROR] {e}")
            safe_print(f"[AI ADAM] Lỗi đồng bộ website Khoa Cơ khí: {e}")
            updated_items = None
            
        # 3. Làm mới vector store của retriever để nạp kiến thức mới ngay lập tức
        if hasattr(self.assistant, "hybrid_retriever"):
            self.assistant.hybrid_retriever._vector_store = None
            
        # 4. Phát câu kết quả
        if updated_items is None:
            result_text = "Dạ, hiện tại kết nối đến website Khoa Cơ khí đang bị gián đoạn, anh chị vui lòng kiểm tra lại đường truyền mạng giúp em nhé ạ."
            result_emotion = AdamEmotion.ATTENTIVE
            result_color = "#FFA500"
        elif len(updated_items) > 0:
            first_title = updated_items[0].get("title", "")
            if len(first_title) > 60:
                first_title = first_title[:57] + "..."
            result_text = f"Dạ, em đã nạp thành công {len(updated_items)} bài viết mới vào não bộ tri thức, nổi bật là bài: '{first_title}'. Anh chị có thể hỏi em ngay nhé ạ!"
            result_emotion = AdamEmotion.HAPPY
            result_color = "#00FF88"
        else:
            result_text = "Dạ, website Khoa Cơ khí hiện chưa có bài viết mới nào. Dữ liệu tri thức của em đang ở trạng thái mới nhất rồi ạ!"
            result_emotion = AdamEmotion.WELCOMING
            result_color = "#00F3FF"
            
        self.camera_server.set_thinking(False)
        self.ws_server.send_subtitle(result_text, color=result_color, typing=False)
        self.speak_text(result_text, emotion_before=result_emotion, color=result_color)
        
        if session:
            self.assistant.session_manager.add_message("user", raw_stt or "Cập nhật tin tức web khoa")
            self.assistant.session_manager.add_message("assistant", result_text)
            
        self._dispatch_runtime_emotion(
            AdamEmotion.NORMAL,
            source="fme_sync_end",
            reason="Hoàn tất đồng bộ website Khoa Cơ khí",
        )
        self.ws_server.send_state(listening=True, conversation_active=True)

    def _start_background_watcher(self):
        """Khởi động Background Watcher tự động theo dõi website fme.iuh.edu.vn định kỳ."""
        interval_sec = float(os.getenv("FME_SYNC_INTERVAL_SEC", "120"))
        
        def _watcher_worker():
            log(f"[FME Watcher] Khởi động Background Watcher (chu kỳ {interval_sec:.0f}s)...")
            time.sleep(3.0)  # Chờ hệ thống backend sẵn sàng
            while _RUNNING and getattr(self, "_watcher_running", True):
                try:
                    if str(ROBOT_SERVICE_DIR) not in sys.path:
                        sys.path.insert(0, str(ROBOT_SERVICE_DIR))
                    from tools.fme_web_watcher import sync_new_posts
                    updated = sync_new_posts(limit=10)
                    if updated:
                        log(f"[FME Watcher] Tự động đồng bộ {len(updated)} mục mới vào tri thức.")
                        safe_print(f"[FME Watcher] ⚡ Đã tự động nạp {len(updated)} bài viết mới từ fme.iuh.edu.vn vào não Adam.")
                        if hasattr(self.assistant, "hybrid_retriever"):
                            self.assistant.hybrid_retriever._vector_store = None
                except Exception as e:
                    log(f"[FME Watcher] Lỗi đồng bộ định kỳ: {e}")
                    
                for _ in range(int(interval_sec)):
                    if not _RUNNING or not getattr(self, "_watcher_running", True):
                        break
                    time.sleep(1.0)
                    
        self._watcher_running = True
        self._watcher_thread = threading.Thread(target=_watcher_worker, daemon=True, name="FMEWebWatcher")
        self._watcher_thread.start()

    def start(self):
        """Khởi động toàn bộ các hệ thống con."""
        # Khởi động WebSocket Server
        self.ws_server.start()
        if getattr(self, "battery_monitor", None) is not None:
            self.battery_monitor.start()
        
        # Khởi động Camera Server (kết nối MQTT với Pi 5)
        print("[AI ADAM] Khởi động Camera & MQTT Server...")
        self.camera_server.start(port=8008)

        # Khởi động MQTT Navigation Client kết nối ROS 2 Nav Bridge
        if getattr(self, "nav_coordinator", None) is not None:
            self.nav_coordinator.start()
        
        # Khởi động Wake Word Listener
        print("[AI ADAM] Khởi động luồng lắng nghe giọng nói...")
        self.wake_listener.start()
        
        # Thiết lập ban đầu cho Tablet
        self._dispatch_runtime_emotion(
            AdamEmotion.DEFAULT,
            source="system_startup",
            reason="Khởi động backend thiết lập baseline ban đầu",
        )
        self.ws_server.send_speaking(False)
        self.ws_server.send_subtitle(
            'Xin chào! Em là Adam — Robot dịch vụ Khoa Công nghệ Cơ khí IUH. Chạm màn hình hoặc nói "Xin chào" để bắt đầu trò chuyện nhé!',
            color="#FFA500"
        )
        self.ws_server.send_state(listening=True, conversation_active=False)
        self._publish_conv_state(False, force=True)
        self._prewarm_static_tts()
        
        print("\n[AI ADAM] ✅ TẤT CẢ DỊCH VỤ ĐÃ HOẠT ĐỘNG THÀNH CÔNG!")
        print("  - WebSocket Tablet: ws://0.0.0.0:8765 (Cổng kết nối USB Tethering)")
        print("  - MQTT Broker:      {}:{}".format(config.MQTT_BROKER_IP, config.MQTT_PORT))
        print("  - Chờ câu lệnh giọng nói ('Adam ơi') hoặc chạm màn hình...\n")
        
        # Khởi động Background Watcher tự động cập nhật tin tức website Khoa Cơ khí định kỳ 2 phút
        self._start_background_watcher()

        self.run_loop()

    def _publish_conv_state(self, active: bool, force: bool = False):
        """Đồng bộ trạng thái hội thoại xuống Pi 5 Audio_service (IDLE vs ACTIVE)."""
        pub_fn = getattr(self.camera_server, "publish_conversation_state", None)
        if callable(pub_fn):
            try:
                pub_fn(bool(active), force=force)
            except TypeError:
                try:
                    pub_fn(bool(active))
                except Exception:
                    pass
            except Exception:
                pass

    def _prewarm_static_tts(self):
        """Pre-warm TTS 6 lời chào đánh thức theo buổi (buổi hiện tại trước) để lần wake đầu phản hồi ngay."""
        from src.social_dialogue import (
            WAKE_GREETING_BY_PART,
            WAKE_GREETING_NEUTRAL,
            get_wake_greeting,
        )

        current_greeting = get_wake_greeting()
        greetings_to_warm = [current_greeting]
        for text in (*WAKE_GREETING_BY_PART.values(), WAKE_GREETING_NEUTRAL):
            if text not in greetings_to_warm:
                greetings_to_warm.append(text)

        def _warm():
            try:
                sig = _get_callable_signature(download_tts)
                kwargs = {"allow_fallback": True, "return_meta": True}
                if _param_supported(sig, "with_timing"):
                    kwargs["with_timing"] = True
                if _param_supported(sig, "use_cache"):
                    kwargs["use_cache"] = True
                for text in greetings_to_warm:
                    try:
                        download_tts(text, **kwargs)
                    except Exception:
                        pass
            except Exception:
                pass
        th = threading.Thread(target=_warm, daemon=True, name="tts-prewarm")
        th.start()
        return th

    def _finalize_goodbye_session(self, nav_coord=None):
        """Kết thúc phiên hội thoại ngay lập tức sau câu tạm biệt mà không chặn vòng lặp."""
        with self.camera_server.STATE_LOCK:
            self.camera_server.STATE["conversation_active"] = False
        self._last_conversation_active = False
        self.assistant.end_session(reason="goodbye")
        self.social_policy.reset()
        self._publish_conv_state(False)
        try:
            self.camera_server.publish_audio_status("idle", force=True)
        except TypeError:
            try:
                self.camera_server.publish_audio_status("idle")
            except Exception:
                pass
        except Exception:
            pass
        self.ws_server.send_state(listening=True, conversation_active=False)
        if nav_coord is not None:
            nav_coord.on_session_ended(reason="goodbye")

        def _restore_idle_subtitle():
            try:
                with self.camera_server.STATE_LOCK:
                    if self.camera_server.STATE.get("conversation_active", False):
                        return
                self.ws_server.send_subtitle(
                    'Xin chào! Em là Adam — Robot dịch vụ Khoa Công nghệ Cơ khí IUH. Chạm màn hình hoặc nói "Xin chào" để bắt đầu trò chuyện nhé!',
                    color="#FFA500",
                )
            except Exception:
                pass

        timer = threading.Timer(2.5, _restore_idle_subtitle)
        timer.daemon = True
        timer.start()

    def _try_fast_goodbye(self, query, nav_coord=None) -> bool:
        """Xử lý nhanh câu tạm biệt thuần bằng kho câu thoại sẵn có + TTS cache (không gọi LLM)."""
        if isinstance(query, str):
            q_text = query.strip()
        elif isinstance(query, dict):
            q_text = str(query.get("text") or query.get("raw_stt") or "").strip()
        else:
            q_text = str(getattr(query, "text", None) or getattr(query, "raw_stt", None) or "").strip()
        if not q_text:
            return False
        try:
            if not self.assistant._is_real_goodbye(q_text):
                return False
            if self.assistant._has_continuation_intent(q_text):
                return False
            scope_decision = self.assistant.scope_guard.classify(q_text)
            if not (scope_decision.allowed and scope_decision.matched_domain == "social"):
                return False
        except Exception:
            return False

        try:
            from src.social_dialogue import get_social_farewell_response
            farewell_text = get_social_farewell_response(q_text)
        except Exception:
            farewell_text = "Dạ em chào tạm biệt anh/chị ạ! Hẹn gặp lại anh/chị lần sau!"

        if "tạm biệt" not in farewell_text.lower() and "hẹn gặp lại" not in farewell_text.lower():
            farewell_text = f"Dạ em chào tạm biệt anh/chị ạ! {farewell_text}"

        self.assistant.session_manager.add_message("user", q_text)
        self.speak_text(farewell_text, emotion_before=AdamEmotion.GRATEFUL, color="#00F3FF")
        self.assistant.session_manager.add_message("assistant", farewell_text)
        self._finalize_goodbye_session(nav_coord=nav_coord)
        return True

    def speak_text(self, text: str, emotion_before: str = "NORMAL", color: str = "#00F3FF", voice_style=None):
        """Đọc một đoạn văn bản ngắn trực tiếp (dùng cho lời chào hoặc thông báo lỗi)."""
        _CURRENT_INTERRUPT.clear()
        self._force_close_mouth()
        if emotion_before:
            self._dispatch_runtime_emotion(
                emotion_before,
                source="speak_text",
                reason="Biểu cảm trước khi phát biểu trực tiếp",
            )
            
        download_sig = _get_callable_signature(download_tts)
        download_kwargs = {"voice_style": voice_style, "allow_fallback": True, "return_meta": True}
        if _param_supported(download_sig, "with_timing"):
            download_kwargs["with_timing"] = True
        if _param_supported(download_sig, "use_cache"):
            download_kwargs["use_cache"] = True
        result = download_tts(text, **download_kwargs)
        if isinstance(result, tuple):
            audio_bytes, meta = result
            if not isinstance(meta, dict):
                meta = {}
        else:
            audio_bytes, meta = result, {}
        if not audio_bytes:
            # TTS rỗng: không hiển thị phụ đề như đã nói, giữ camera status an toàn
            self.camera_server.set_thinking(False)
            self.camera_server.set_speaking(False)
            self._force_close_mouth()
            return

        # Validate timing if present
        timing = meta.get("timing")
        if not isinstance(timing, dict):
            timing = None
        if timing:
            expected_hash = timing.get("audio_sha256")
            if expected_hash:
                actual_hash = hashlib.sha256(audio_bytes).hexdigest()
                if expected_hash != actual_hash:
                    print("[AI ADAM] Cảnh báo: audio_sha256 không khớp, bỏ timing.")
                    timing = None
            else:
                print("[AI ADAM] Cảnh báo: timing thiếu audio_sha256, bỏ timing.")
                timing = None

        self.camera_server.set_thinking(False)
        self.camera_server.begin_turn()
        self._force_close_mouth()

        # Reserve message_id trước khi publish để phụ đề và audio dùng chung ID.
        message_id = None
        reserve_fn = getattr(self.camera_server, "reserve_message_id", None)
        if callable(reserve_fn):
            try:
                message_id = reserve_fn()
            except Exception as e:
                print(f"[AI ADAM] Lỗi reserve message_id: {e}")
                message_id = None

        caption_text = meta.get("text", text)
        _send_subtitle_compatible(self.ws_server, caption_text, color=color, typing=False, message_id=message_id, timing=timing)

        # Gửi âm thanh xuống loa Pi 5 qua MQTT; chỉ bật speaking khi Pi ACK playing
        pub_ok = False
        try:
            if message_id:
                try:
                    pub_ok = self.camera_server.publish_audio_to_pi(
                        audio_bytes, message_id=message_id
                    )
                except TypeError:
                    pub_ok = self.camera_server.publish_audio_to_pi(audio_bytes)
            else:
                pub_ok = self.camera_server.publish_audio_to_pi(audio_bytes)
            if not pub_ok:
                print(f"[AI ADAM] Cảnh báo: Lỗi gửi âm thanh chào/thông báo xuống Pi 5 qua MQTT QoS 1.")
        except Exception as e:
            print(f"[AI ADAM] Lỗi gửi âm thanh xuống Pi 5: {e}")

        if not pub_ok:
            # Publish thất bại: xóa phụ đề tentative đã tag và đóng miệng an toàn
            clear_fn = getattr(self.ws_server, "clear_subtitle", None)
            if callable(clear_fn):
                try:
                    if message_id:
                        try:
                            clear_fn(message_id=message_id)
                        except TypeError:
                            clear_fn()
                    else:
                        clear_fn()
                except Exception as e:
                    print(f"[AI ADAM] Lỗi xóa phụ đề tentative: {e}")
            self.camera_server.set_thinking(False)
            self.camera_server.set_speaking(False)
            self._force_close_mouth()
            return

        # Direct path: full caption tagged đã gửi TRƯỚC publish để tablet buffer
        # và dùng cùng message_id với ACK/mouth. Sau publish thành công, KHÔNG
        # gửi typing loop ước lượng len(audio_bytes)/6500 hay final duplicate;
        # Pi ACK + tablet quyết định hiển thị/progress theo duration thực.
        if not _CURRENT_INTERRUPT.is_set():
            if not audio_bytes:
                safe_print(f"[AI ADAM] Turn không có segment âm thanh nào để phát.")
            else:
                wait_turn_fn = getattr(self.camera_server, "wait_for_turn_audio_playback", None)
                est_dur = len(audio_bytes) / 4000.0 if audio_bytes else 2.0
                direct_timeout = max(6.0, est_dur + 4.0)
                if callable(wait_turn_fn):
                    playback_ok = wait_turn_fn(timeout_per_segment=direct_timeout)
                    if not playback_ok:
                        safe_print(f"[AI ADAM] Cảnh báo: Playback trực tiếp kết thúc không thành công hoặc timeout")
                    else:
                        safe_print(f"[AI ADAM] Pi đã phát xong toàn bộ các segment âm thanh trong turn.")
                else:
                    last_msg_id = getattr(self.camera_server, "get_last_published_message_id", lambda: None)()
                    if last_msg_id:
                        self.camera_server.wait_for_audio_playback(last_msg_id, timeout=direct_timeout)
        self.camera_server.set_thinking(False)
        self.ws_server.send_speaking(False)
        self.camera_server.set_speaking(False)
        self._force_close_mouth()
        self._dispatch_runtime_emotion(
            AdamEmotion.NORMAL,
            source="speak_text_end",
            reason="Kết thúc phát biểu trực tiếp",
        )

    # Domain markers cho ngành Cơ khí / Chế tạo máy / Cơ điện tử.
    _STT_DOMAIN_MARKERS = (
        "plc",
        "lập trình",
        "lap trinh",
        "vẽ",
        "ve ",
        "cơ khí",
        "co khi",
        "chế tạo máy",
        "che tao may",
        "cơ điện tử",
        "co dien tu",
    )

    # Biến thể STT gần nghĩa của "CAD" trong ngữ cảnh kỹ thuật.
    _STT_CAD_VARIANTS = (
        "két",
        "ket",
        "cát",
        "cat",
        "cạt",
        "cad",
    )

    def _normalize_stt_query(
        self,
        text: str,
        alternatives: list = None,
        confidence: float = None,
        session_context: dict = None,
        return_meta: bool = False,
    ):
        """Chuẩn hóa bounded sau STT dựa trên domain vocabulary, alternatives và session context.

        Bảo toàn raw_stt, alternatives, confidence trong metadata.
        Trả về kết quả chuẩn hóa kèm metadata:
        normalized_query, normalization_reason, normalization_confidence, needs_clarification.
        """
        if not text:
            repair_res = {
                "raw_stt": "" if text is None else text,
                "alternatives": alternatives if alternatives is not None else [],
                "confidence": confidence,
                "normalized_query": text,
                "normalization_reason": "empty_input",
                "normalization_confidence": 1.0,
                "needs_clarification": False,
            }
            self.last_stt_repair = repair_res
            return repair_res if return_meta else text

        repair_res = repair_stt_semantic(
            raw_stt=text,
            alternatives=alternatives,
            confidence=confidence,
            session_context=session_context,
        )
        self.last_stt_repair = repair_res
        if return_meta:
            return repair_res
        return repair_res["normalized_query"]

    def _handle_music_request(self, music_req, raw_stt: str, current_turn_id: str, current_gen: int) -> None:
        """Tìm trọn bài nhạc Việt qua yt-dlp (fallback iTunes 30s) và phát từng đoạn MP3 ra loa Pi 5."""
        from src.music_player import resolve_and_fetch_song

        safe_print(f"[AI ADAM][Music] Đang tìm nhạc Việt: query={music_req.query!r} (random={music_req.is_random})")
        self.ws_server.send_subtitle("🎵 Đang tìm bài hát cho bạn...", color="#00F3FF", typing=True)
        resolved = resolve_and_fetch_song(music_req.query, chunk_seconds=25)
        if resolved is None:
            not_found_msg = (
                f"Dạ em chưa tìm thấy bài {music_req.query} lúc này, bạn thử gọi tên bài hát khác nhé ạ."
                if music_req.query
                else "Dạ hiện tại em chưa kết nối được kho nhạc, bạn thử lại sau ít phút nhé ạ."
            )
            log(f"💬 [ANSWER EVIDENCE] provider=music_player raw_stt={raw_stt!r} status=not_found")
            self.speak_text(not_found_msg, emotion_before=AdamEmotion.NORMAL)
            self._reopen_mic_after_turn()
            return

        track, mp3_chunks = resolved
        total_bytes = sum(len(c) for c in mp3_chunks)
        intro = (
            f"Dạ, em xin gửi tặng bạn bài {track.title} của {track.artist} ạ."
            if track.artist
            else f"Dạ, em xin gửi tặng bạn bài {track.title} ạ."
        )
        log(
            f"💬 [ANSWER EVIDENCE] provider={track.source}_music raw_stt={raw_stt!r} "
            f"title={track.title!r} artist={track.artist!r} chunks={len(mp3_chunks)} bytes={total_bytes}"
        )
        self.speak_text(intro, emotion_before=AdamEmotion.HAPPY)
        if _CURRENT_INTERRUPT.is_set() or not _RUNNING:
            self._reopen_mic_after_turn()
            return

        self._music_playing = True
        _stop_music_banner = threading.Event()
        _music_banner_text = "🎵 Adam đang hát tặng bạn — chạm màn hình để dừng nhạc nhé!"
        try:
            self.camera_server.begin_turn(turn_id=current_turn_id)
            self._force_close_mouth()
            self.ws_server.send_speaking(False)
            self._dispatch_runtime_emotion(
                AdamEmotion.HAPPY,
                source="music_playback",
                reason=f"Đang phát bài hát {track.title}",
                turn_id=current_turn_id,
                generation=current_gen,
            )
            # Hiện thông báo đang hát & hướng dẫn chạm để dừng; nhắc lại mỗi 3.5s để tablet
            # không tự chuyển sang dòng "Adam vẫn đang lắng nghe bạn..." sau 5s im miệng.
            self.ws_server.send_subtitle(_music_banner_text, color="#00F3FF", typing=False)
            self.camera_server.set_speaking(True)

            def _keep_music_banner_alive():
                while not _stop_music_banner.wait(3.5):
                    if _CURRENT_INTERRUPT.is_set() or not _RUNNING or not self._music_playing:
                        break
                    try:
                        self.ws_server.send_subtitle(_music_banner_text, color="#00F3FF", typing=False)
                    except Exception:
                        pass

            threading.Thread(target=_keep_music_banner_alive, daemon=True).start()

            any_published = False
            first_msg_id = f"music_{current_turn_id}_1_{int(time.time() * 1000)}"
            for idx, chunk_bytes in enumerate(mp3_chunks, start=1):
                if _CURRENT_INTERRUPT.is_set() or not _RUNNING:
                    break
                msg_id = first_msg_id if idx == 1 else f"music_{current_turn_id}_{idx}_{int(time.time() * 1000)}"
                pub_ok = self.camera_server.publish_audio_to_pi(chunk_bytes, message_id=msg_id)
                if pub_ok:
                    any_published = True
                else:
                    safe_print(f"[AI ADAM][Music] Gửi đoạn nhạc {idx}/{len(mp3_chunks)} thất bại.")
                    break
            if any_published and not _CURRENT_INTERRUPT.is_set():
                wait_turn_fn = getattr(self.camera_server, "wait_for_turn_audio_playback", None)
                if callable(wait_turn_fn):
                    wait_turn_fn(timeout_per_segment=40.0)
                else:
                    self.camera_server.wait_for_audio_playback(first_msg_id, timeout=40.0)
            log(f"🤖 [ROBOT ANSWER]: {intro}")
        finally:
            _stop_music_banner.set()
            self._music_playing = False
            self.camera_server.set_thinking(False)
            self.ws_server.send_speaking(False)
            self.camera_server.set_speaking(False)
            self._force_close_mouth()
            self._dispatch_runtime_emotion(
                AdamEmotion.NORMAL,
                source="music_end",
                reason="Hoàn tất phát nhạc",
                turn_id=current_turn_id,
                generation=current_gen,
            )
            self._reopen_mic_after_turn()

    def _reopen_mic_after_turn(self) -> None:
        """Mở lại micro Pi 5 và cập nhật trạng thái listening lên tablet ngay sau khi hoàn tất lượt."""
        with self.camera_server.STATE_LOCK:
            still_active = self.camera_server.STATE.get("conversation_active", False)
        if still_active:
            try:
                self.camera_server.publish_audio_status("idle", force=True)
            except TypeError:
                self.camera_server.publish_audio_status("idle")
            try:
                self.ws_server.send_state(listening=True, conversation_active=True)
            except Exception as state_err:
                print(f"[AI ADAM] Lỗi gửi state listening sau khi phát nhạc: {state_err}")
            self._last_turn_completed_mono = time.monotonic()
            self.assistant.session_manager.touch()

    def process_question(self, question):
        """Xử lý câu hỏi của người dùng qua LangChain RAG + Streaming TTS + Đồng bộ Tablet."""
        # Khởi tạo turn id và generation token để hủy sequence cũ lỗi thời
        current_turn_id = f"turn_{int(time.time()*1000)}"
        with self._interrupt_lock:
            self._active_turn_id = current_turn_id
            self._interrupted_turn_id = ""
            _CURRENT_INTERRUPT.clear()
        self._cancel_pending_followup()
        try:
            current_turn_gen = self.camera_server.begin_turn(current_turn_id)
        except TypeError:
            self.camera_server.begin_turn()
            current_turn_gen = None
        with self._interrupt_lock:
            self._active_turn_gen = int(current_turn_gen or 0)
        self._force_close_mouth()
        turn_has_audio = False
        log(f"👤 [USER QUESTION]: {question}")
        safe_print(f"\n[AI ADAM] Đang xử lý câu hỏi: '{question}'")

        current_gen = self.emotion_policy.new_turn(current_turn_id)
        if hasattr(self.ws_server, "send_cancel_choreography"):
            self.ws_server.send_cancel_choreography(turn_id=current_turn_id, generation=current_gen)

        # Khởi tạo tracker cảm xúc người dùng cho riêng lượt này (không rò trạng thái)
        affect_tracker = TurnAffectTracker(
            min_observations=self.affect_min_observations,
            min_duration=self.affect_min_duration,
        )
        with self.camera_server.STATE_LOCK:
            turn_user_affect = self.camera_server.STATE.get("user_emotion", "neutral")
            face_detected = self.camera_server.STATE.get("face_detected", False)

        # Trích xuất metadata từ transport (QueryEnvelope / dict / sidecar state / plain str)
        transport_meta = {}
        if isinstance(question, dict):
            transport_meta = dict(question)
            q_text = (
                question.get("text")
                or question.get("normalized_query")
                or question.get("raw_stt")
                or ""
            )
        elif hasattr(question, "to_dict"):
            transport_meta = question.to_dict()
            q_text = str(question)
        elif hasattr(question, "metadata") and isinstance(question.metadata, dict):
            transport_meta = dict(question.metadata)
            q_text = str(question)
        else:
            q_text = str(question) if question is not None else ""

        if "user_affect" in transport_meta:
            turn_user_affect = transport_meta["user_affect"]
            face_detected = True
        elif "user_emotion" in transport_meta:
            turn_user_affect = transport_meta["user_emotion"]
            face_detected = True

        # Lấy raw_stt gốc thực sự từ transport, không dùng raw normalized làm raw!
        raw_stt = transport_meta.get("raw_stt")
        if raw_stt is None and hasattr(question, "raw_stt"):
            raw_stt = question.raw_stt
        if raw_stt is None:
            raw_stt = q_text

        # Lấy alternatives, confidence, normalized_query, reason từ transport nếu có
        alternatives = (
            transport_meta.get("alternatives")
            if "alternatives" in transport_meta
            else getattr(question, "alternatives", None)
        )
        if alternatives is None:
            stt_info = getattr(self.wake_listener, "last_stt_info", None) or {}
            alternatives = stt_info.get("alternatives", [])

        confidence = (
            transport_meta.get("confidence")
            if "confidence" in transport_meta
            else getattr(question, "confidence", None)
        )
        if confidence is None:
            stt_info = getattr(self.wake_listener, "last_stt_info", None) or {}
            confidence = stt_info.get("confidence")

        transport_normalized = transport_meta.get("normalized_query") or getattr(
            question, "normalized_query", None
        )
        transport_reason = (
            transport_meta.get("reason")
            or transport_meta.get("normalization_reason")
            or getattr(question, "reason", None)
            or getattr(question, "normalization_reason", None)
        )
        normalization_confidence = (
            transport_meta.get("normalization_confidence")
            if "normalization_confidence" in transport_meta
            else getattr(question, "normalization_confidence", None)
        )
        needs_clarification = (
            transport_meta.get("needs_clarification")
            if "needs_clarification" in transport_meta
            else getattr(question, "needs_clarification", None)
        )

        session = self.assistant.session_manager.ensure_session()
        session_id = session.session_id if session else "unknown_session"

        # Kiểm tra lệnh giọng nói: Cập nhật / Đồng bộ website Khoa Cơ khí IUH
        if self._is_fme_web_sync_command(q_text, raw_stt):
            self._handle_fme_web_sync_command(session, raw_stt or q_text)
            return

        if q_text == "__clarify__":
            log("👤 [USER QUESTION]: __clarify__ (STT ambiguous/unrecognized speech)")
            session.touch()
            clarify_text = "Dạ em chưa nghe rõ ý anh/chị. Anh/chị vui lòng nói lại giúp em được không ạ?"

            stt_info = getattr(self.wake_listener, "last_stt_info", None) or {}
            alts_val = alternatives if alternatives is not None else stt_info.get("alternatives", [])
            conf_val = confidence if confidence is not None else stt_info.get("confidence")
            evidence_meta = {
                "event": "clarify",
                "session_id": session_id,
                "raw_stt": raw_stt if raw_stt != "__clarify__" else "__clarify__",
                "reason": "unrecognized_speech",
                "confidence": conf_val,
                "alternatives": alts_val,
                "normalized": "__clarify__",
                "needs_clarification": True,
            }
            log(
                f"❓ [CLARIFY EVIDENCE] session_id={session_id} turn_id={current_turn_id} "
                f"raw_stt={evidence_meta['raw_stt']!r} alternatives={alts_val!r} "
                f"confidence={conf_val} normalized='__clarify__' reason='unrecognized_speech' "
                f"needs_clarification=True"
            )
            self.assistant.session_manager.add_message("user", "[Âm thanh không rõ]")
            self.assistant.session_manager.add_message("assistant", clarify_text)
            if session:
                for turn in session.session_transcript[-2:]:
                    turn["kind"] = "audio_clarify"
            if session and len(session.message_history) >= 2:
                session.message_history[-2]["metadata"] = evidence_meta
                session.message_history[-1]["metadata"] = {"event": "clarify_response", "session_id": session_id}

            self.camera_server.set_thinking(False)
            self.speak_text(clarify_text, emotion_before="ATTENTIVE", color="#00F3FF")
            self._dispatch_runtime_emotion(
                AdamEmotion.ATTENTIVE,
                source="clarify_request",
                reason="STT không nhận dạng được âm thanh, yêu cầu người dùng nói lại",
            )
            self.ws_server.send_state(listening=True, conversation_active=True)
            return

        cleaned_question = clean_voice_input(q_text)
        if not cleaned_question:
            cleaned_question = q_text

        session_state = self.assistant.session_manager.get_state()
        _corrected_question_for_concise = (
            speech_ctx.resolve_pending_correction(session_state, cleaned_question) or ""
        )
        last_asst_ans = None
        if session_state and getattr(session_state, "message_history", None):
            for m in reversed(session_state.message_history):
                if m.get("role") == "assistant" and m.get("content"):
                    last_asst_ans = m["content"]
                    break
        if not last_asst_ans and session_state and getattr(session_state, "domain_history", None):
            for entry in reversed(session_state.domain_history):
                if isinstance(entry, dict) and entry.get("role") == "assistant" and entry.get("content"):
                    last_asst_ans = entry["content"]
                    break
                elif isinstance(entry, (list, tuple)) and len(entry) >= 2 and str(entry[0]).lower() == "assistant" and entry[1]:
                    last_asst_ans = entry[1]
                    break
        session_context = {
            "active_major": getattr(session_state, "active_major", None),
            "active_topic": getattr(session_state, "last_topic", None),
            "domain_history": getattr(session_state, "domain_history", []),
            "last_query": getattr(session_state, "last_query", None),
            "last_assistant_answer": last_asst_ans,
        } if session_state else None

        # Kiểm tra xem transport đã mang kết quả semantic repair hợp lệ hay chưa:
        # needs_clarification=True hoặc query đã sửa khác raw_stt hoặc reason là repair chuyên biệt.
        # Clean transcript chưa sửa (needs_clarification=False, normalized == raw_stt) phải được
        # chuẩn hóa theo session context ở backend.
        has_semantic_transport = bool(
            needs_clarification is True
            or (transport_normalized is not None and transport_normalized != raw_stt)
            or (transport_reason and transport_reason not in ("plain_string", "init", "clean_transcript", "raw_stt"))
        )
        if has_semantic_transport:
            norm_q = transport_normalized if transport_normalized is not None else (cleaned_question or raw_stt)
            repair_result = {
                "raw_stt": raw_stt,
                "alternatives": alternatives if alternatives is not None else [],
                "confidence": confidence,
                "normalized_query": norm_q,
                "normalization_reason": transport_reason or "transport_envelope",
                "normalization_confidence": normalization_confidence if normalization_confidence is not None else 0.95,
                "needs_clarification": bool(needs_clarification) if needs_clarification is not None else False,
            }
        else:
            repair_result = self._normalize_stt_query(
                raw_stt if raw_stt else cleaned_question,
                alternatives=alternatives,
                confidence=confidence,
                session_context=session_context,
                return_meta=True,
            )
        self.last_stt_repair = repair_result
        log(
            f"📋 [TURN EVIDENCE] session_id={session_id} turn_id={current_turn_id} "
            f"raw_stt={raw_stt!r} alternatives={repair_result['alternatives']!r} "
            f"confidence={repair_result['confidence']} "
            f"normalized={repair_result['normalized_query']!r} "
            f"reason={repair_result['normalization_reason']!r} "
            f"needs_clarification={repair_result['needs_clarification']}"
        )
        log(
            f"🔧 [STT REPAIR] raw_stt={raw_stt!r} "
            f"normalized_query={repair_result['normalized_query']!r} "
            f"reason={repair_result['normalization_reason']!r} "
            f"conf={repair_result['normalization_confidence']} "
            f"needs_clarify={repair_result['needs_clarification']}"
        )

        raw_to_check = raw_stt if raw_stt is not None else (cleaned_question or "")
        raw_scope_decision = None
        raw_blocked = False
        raw_security_checked = False
        if raw_to_check and isinstance(raw_to_check, str):
            try:
                raw_scope_decision = self.assistant.scope_guard.classify(raw_to_check)
                raw_blocked = bool(
                    getattr(raw_scope_decision, "blocked_category", None)
                    or self.assistant._raw_guard_blocks(raw_to_check)
                    or self.assistant._is_independent_offtopic(raw_to_check)
                )
                raw_security_checked = True
            except Exception:
                raw_blocked = False

        initial_term_candidate = None
        if isinstance(transport_meta, dict):
            initial_term_candidate = transport_meta.get('initial_term_candidate')
            if initial_term_candidate is None:
                nested = transport_meta.get('metadata')
                if isinstance(nested, dict):
                    initial_term_candidate = nested.get('initial_term_candidate')
        validated_initial_head = None
        if (
            not raw_blocked
            and isinstance(initial_term_candidate, dict)
            and session
            and isinstance(raw_stt, str)
            and raw_stt.strip()
        ):
            try:
                validated_initial_head = speech_ctx.validate_initial_term_candidate(
                    dict(initial_term_candidate),
                    raw_stt,
                    session_id,
                    len(session.session_transcript),
                    alternatives,
                )
            except Exception:
                validated_initial_head = None

        if validated_initial_head:
            repair_result = dict(repair_result)
            repair_result["needs_clarification"] = True
            repair_result["ambiguous_term"] = validated_initial_head['heard_term']
            if validated_initial_head.get('proposed_question'):
                repair_result["normalization_reason"] = "initial_prefix_proposal"
            else:
                repair_result["normalization_reason"] = "initial_word_head_proposal"
            self.last_stt_repair = repair_result

        subject_clarify_gate = bool(
            raw_security_checked
            and raw_scope_decision is not None
            and getattr(raw_scope_decision, "allowed", None) is False
            and not raw_blocked
            and not repair_result["needs_clarification"]
            and not validated_initial_head
            and session
            and not session.pending_clarification
        )
        uncertain_subject_head = (
            (
                speech_ctx.detect_uncertain_predicate_subject(raw_stt, alternatives)
                or speech_ctx.detect_primary_uncertain_subject(raw_stt, alternatives)
            )
            if subject_clarify_gate else None
        )
        neutral_missing_subject = bool(
            subject_clarify_gate
            and not uncertain_subject_head
            and speech_ctx.needs_subject_clarification(raw_stt, alternatives)
        )
        if uncertain_subject_head:
            repair_result = dict(repair_result)
            repair_result["needs_clarification"] = True
            repair_result["normalization_reason"] = "uncertain_subject"
            repair_result["ambiguous_term"] = uncertain_subject_head
            repair_result["uncertain_subject"] = True
        elif neutral_missing_subject:
            repair_result = dict(repair_result)
            repair_result["needs_clarification"] = True
            repair_result["normalization_reason"] = "missing_subject"
            repair_result["missing_subject"] = True
        if uncertain_subject_head or neutral_missing_subject:
            self.last_stt_repair = repair_result

        if raw_blocked:
            if session:
                session.pending_clarification = None
        elif repair_result["needs_clarification"]:
            # Confidence cao nhưng transcript vô nghĩa hoặc term học thuật mơ hồ => clarify ngắn, không scope guard 'ngoài phạm vi'!
            session.touch()
            is_uncertain_subject = bool(repair_result.get("uncertain_subject"))
            ambiguous_term = None if repair_result.get("missing_subject") else (
                repair_result.get("ambiguous_term")
                if is_uncertain_subject
                else (
                    repair_result.get("ambiguous_term")
                    or speech_ctx.detect_academic_ambiguity(raw_stt, alternatives=alternatives)
                )
            )
            technical_proposal = None if (
                repair_result.get("missing_subject") or is_uncertain_subject
            ) else validated_initial_head
            if (
                not repair_result.get("missing_subject")
                and not is_uncertain_subject
                and not technical_proposal
                and raw_stt
                and alternatives
            ):
                technical_proposal = speech_ctx.detect_technical_alternative(raw_stt, alternatives)
            if technical_proposal:
                heard_term = technical_proposal["heard_term"]
                proposed_term = technical_proposal["proposed_term"]
                quoted_text = f'Bạn nói lại giúp Adam "{heard_term}" là gì nhé, nghe chưa rõ thuật ngữ.'
                clarify_text = quoted_text
                existing_pending = session.pending_clarification if session else None
                if existing_pending and (
                    existing_pending.get("session_id") != session_id
                    or existing_pending.get("original_user_question") != raw_stt
                ):
                    session.pending_clarification = None
                verified_prefix_question = None
                if technical_proposal is validated_initial_head and isinstance(validated_initial_head, dict):
                    pq = validated_initial_head.get('proposed_question')
                    if isinstance(pq, str) and pq.strip():
                        verified_prefix_question = pq
                captured = None
                if verified_prefix_question:
                    captured = {
                        "session_id": session_id,
                        "original_user_question": raw_stt,
                        "heard_term": heard_term,
                        "assistant_question": quoted_text,
                    }
                else:
                    captured = speech_ctx.capture_pending(session, raw_stt, quoted_text)
                if (
                    captured
                    and captured.get("session_id") == session_id
                    and session
                    and session.session_id == session_id
                    and captured.get("original_user_question") == raw_stt
                    and captured.get("heard_term") == heard_term
                ):
                    clarify_text = f'Bạn muốn nói {proposed_term} phải không?'
                    captured["proposed_term"] = proposed_term
                    captured["assistant_question"] = clarify_text
                    if verified_prefix_question:
                        captured["proposed_question"] = verified_prefix_question
                    session.pending_clarification = captured
                ambiguous_term = heard_term
            elif ambiguous_term:
                clarify_text = f'Bạn nói lại giúp Adam "{ambiguous_term}" là gì nhé, nghe chưa rõ thuật ngữ.'
                captured = speech_ctx.capture_pending(session, raw_stt, clarify_text)
                if (
                    is_uncertain_subject
                    and captured
                    and captured.get("session_id") == session_id
                    and session
                    and session.session_id == session_id
                    and captured.get("original_user_question") == raw_stt
                    and captured.get("heard_term") == ambiguous_term
                ):
                    captured["uncertain_subject"] = True
                    session.pending_clarification = captured
            else:
                if repair_result.get("missing_subject"):
                    clarify_text = 'Bạn đang hỏi thiết bị hoặc phần mềm nào? Bạn nói lại tên giúp Adam nhé.'
                    session.pending_clarification = {
                        "session_id": session_id,
                        "original_user_question": raw_stt,
                        "heard_term": raw_stt,
                        "assistant_question": clarify_text,
                        "missing_subject": True,
                    }
                else:
                    clarify_text = "Dạ em chưa nghe rõ ý anh/chị. Anh/chị vui lòng nói lại giúp em được không ạ?"

            evidence_meta = {
                "event": "clarify",
                "session_id": session_id,
                "raw_stt": raw_stt,
                "reason": repair_result.get("normalization_reason"),
                "normalization_confidence": repair_result.get("normalization_confidence"),
                "confidence": confidence,
                "alternatives": alternatives,
                "normalized": repair_result.get("normalized_query"),
                "needs_clarification": True,
                "heard_term": ambiguous_term,
            }
            log(
                f"❓ [CLARIFY EVIDENCE] session_id={session_id} turn_id={current_turn_id} "
                f"raw_stt={raw_stt!r} alternatives={evidence_meta['alternatives']!r} "
                f"confidence={evidence_meta['confidence']} "
                f"normalized={evidence_meta['normalized']!r} "
                f"reason={evidence_meta['reason']!r} "
                f"needs_clarification=True"
            )
            self.assistant.session_manager.add_message("user", raw_stt)
            self.assistant.session_manager.add_message("assistant", clarify_text)
            if session and len(session.message_history) >= 2:
                session.message_history[-2]["metadata"] = evidence_meta
                session.message_history[-1]["metadata"] = {"event": "clarify_response", "session_id": session_id}

            self.camera_server.set_thinking(False)
            self.speak_text(clarify_text, emotion_before="ATTENTIVE", color="#00F3FF")
            self._dispatch_runtime_emotion(
                AdamEmotion.ATTENTIVE,
                source="clarify_request",
                reason="STT transcript vô nghĩa, yêu cầu người dùng nói lại",
            )
            self.ws_server.send_state(listening=True, conversation_active=True)
            return

        cleaned_question = repair_result["normalized_query"]
        nav_coord = getattr(self, "nav_coordinator", None)

        # Canonical emotion ID là control token nội bộ, không phải câu hỏi người dùng.
        canonical_id = cleaned_question.strip().upper()
        is_canonical_control = canonical_id in EmotionCatalog.CANONICAL_IDS

        # Chốt chặn ngôn ngữ đầu vào: chỉ áp dụng khi có nội dung thực sự.
        # Input rỗng tiếp tục xuống logic hiện hữu để dispatch SPEECHLESS.
        # Canonical ID nội bộ được phép đi vào demo path, không mở bypass cho câu ngoại ngữ tự do.
        input_decision = validate_vietnamese_text(cleaned_question)
        if cleaned_question.strip() and not input_decision.allowed and not is_canonical_control:
            log(
                f"⛔ [LANGUAGE GUARD][INPUT] blocked source=user_input reason={input_decision.reason}"
            )
            safe_print(
                f"[AI ADAM] Từ chối câu hỏi không phải tiếng Việt (reason={input_decision.reason})"
            )
            self.camera_server.set_thinking(False)
            # Archive raw_stt user and INPUT_LANGUAGE_FALLBACK assistant once for active session
            if session:
                if raw_stt:
                    self.assistant.session_manager.add_message("user", raw_stt)
                self.assistant.session_manager.add_message("assistant", INPUT_LANGUAGE_FALLBACK)
            try:
                self.speak_text(INPUT_LANGUAGE_FALLBACK)
            except Exception as speak_err:
                self._record_system_error(
                    source="language_guard_input",
                    reason="Không phát được fallback tiếng Việt cho input bị chặn",
                    error=speak_err,
                )
            return

        # Kiểm tra lệnh yêu cầu ADAM hát / phát nhạc Việt (ưu tiên trước ScopeGuard, giống nhánh dẫn đường)
        try:
            from src.music_player import parse_music_request
            music_req = parse_music_request(cleaned_question)
        except Exception as music_parse_err:
            print(f"[AI ADAM][Music] Lỗi phân tích lệnh nhạc: {music_parse_err}")
            music_req = None
        if music_req is not None:
            self._handle_music_request(music_req, raw_stt, current_turn_id, current_gen)
            return

        # Kiểm tra yêu cầu trình diễn cảm xúc rõ ràng (demo expression)
        demo_emotion = self.emotion_policy.parse_demo_request(cleaned_question)
        # Runtime context signals: danger_alert, harassment_protest, severe_grief, playful_tease, safety_context
        runtime_context = classify_runtime_context(
            cleaned_question,
            affect=turn_user_affect,
            safety_context=None,
        )
        if demo_emotion:
            safe_print(f"[AI ADAM] Kích hoạt biểu cảm demo: {demo_emotion}")
            demo_meta = self.emotion_policy.catalog.get(demo_emotion)
            demo_duration = demo_meta.get("hold_duration_ms", 3000) if demo_meta else 3000
            demo_dec = EmotionDecision(
                demo_emotion,
                source="explicit_demo",
                reason="Biểu cảm demo được yêu cầu",
                duration_ms=demo_duration,
                turn_id=current_turn_id,
                generation=current_gen,
            )
            self._dispatch_runtime_emotion(
                demo_dec.emotion,
                source=demo_dec.source,
                reason=demo_dec.reason,
                duration_ms=demo_dec.duration_ms,
                follow_up=demo_dec.follow_up,
                follow_up_delay_ms=demo_dec.follow_up_delay_ms,
                choreography=demo_dec.choreography,
                turn_id=current_turn_id,
                generation=current_gen,
                decision_id=demo_dec.decision_id,
            )
        else:
            demo_dec = None
            # 1. Trạng thái Đang suy nghĩ hoặc câu hỏi rỗng hoặc override từ ngữ cảnh người dùng
            if not cleaned_question.strip():
                self._dispatch_runtime_emotion(
                    AdamEmotion.SPEECHLESS,
                    source="empty_query",
                    reason="Câu hỏi của người dùng rỗng",
                    turn_id=current_turn_id,
                    generation=current_gen,
                )
            elif runtime_context.get("override_emotion"):
                self._dispatch_runtime_emotion(
                    runtime_context["override_emotion"],
                    source="user_context_statement",
                    reason=runtime_context["reason"],
                    turn_id=current_turn_id,
                    generation=current_gen,
                )
            else:
                self._dispatch_runtime_emotion(
                    AdamEmotion.THINKING,
                    source="rag_thinking",
                    reason="Bắt đầu xử lý truy vấn và tìm kiếm RAG",
                    turn_id=current_turn_id,
                    generation=current_gen,
                )

        self.camera_server.set_thinking(True)
        self.ws_server.send_subtitle(f"\"{question}\" ▌", color="#00F3FF", typing=True)

        playback_queue = queue.Queue()
        download_queue = queue.Queue()
        done_event = threading.Event()
        has_error = False

        # Pin provider cho toàn bộ turn: segment đầu tiên quyết định provider,
        # các segment sau/follow-up bắt buộc dùng đúng provider đó, không fallback.
        pinned_provider = {"value": None}
        pinned_lock = threading.Lock()

        def _call_download_tts(text, voice_style):
            """Gọi download_tts với pin provider cho turn.

            - Segment đầu tiên: allow_fallback=True, return_meta=True để chọn provider.
            - Segment sau: provider=pin, allow_fallback=False.
            - Tương thích mocked download_tts trả bytes thay vì tuple.
            """
            with pinned_lock:
                current_pin = pinned_provider["value"]
            if current_pin is None:
                sig = _get_callable_signature(download_tts)
                kwargs = {
                    "voice_style": voice_style,
                    "allow_fallback": True,
                    "return_meta": True,
                    "prevalidated": True,
                }
                if _param_supported(sig, "with_timing"):
                    kwargs["with_timing"] = True
                result = download_tts(text, **kwargs)
                if isinstance(result, tuple):
                    audio, meta = result
                    if not isinstance(meta, dict):
                        meta = {}
                    provider = meta.get("provider")
                    if audio and provider:
                        with pinned_lock:
                            pinned_provider["value"] = provider
                    return audio, meta
                # Mocked download_tts trả bytes: giữ tương thích, không pin.
                return result, {}
            sig = _get_callable_signature(download_tts)
            kwargs = {
                "voice_style": voice_style,
                "provider": current_pin,
                "allow_fallback": False,
                "return_meta": True,
                "prevalidated": True,
            }
            if _param_supported(sig, "with_timing"):
                kwargs["with_timing"] = True
            result = download_tts(text, **kwargs)
            if isinstance(result, tuple):
                audio, meta = result
                if not isinstance(meta, dict):
                    meta = {}
                return audio, meta
            return result, {}

        # Worker tải trước TTS cho từng câu
        def tts_downloader_worker():
            while not done_event.is_set() or not download_queue.empty():
                if _CURRENT_INTERRUPT.is_set() or not _RUNNING:
                    break
                try:
                    item = download_queue.get(timeout=0.05)
                except queue.Empty:
                    time.sleep(0.02)
                    continue

                try:
                    if _CURRENT_INTERRUPT.is_set() or not _RUNNING:
                        item["status"] = "interrupted"
                    else:
                        item_voice = item.get("voice_style") or turn_voice_style
                        audio, meta = _call_download_tts(item["text"], item_voice)
                        item["audio"] = audio
                        item["meta"] = meta
                        if audio:
                            item["status"] = "done"
                        else:
                            item["status"] = "empty"
                            print(f"[AI ADAM] TTS trả về dữ liệu rỗng cho câu: '{item['text'][:40]}...'")
                            self._dispatch_runtime_emotion(
                                AdamEmotion.SPEECHLESS,
                                source="tts_empty",
                                reason="Dữ liệu âm thanh TTS trả về rỗng",
                            )
                except Exception as err:
                    item["error"] = err
                    item["status"] = "error"
                    print(f"[AI ADAM] Lỗi tải TTS: {err}")
                    self._record_system_error(
                        source="tts_download_error",
                        reason="Lỗi tải dữ liệu âm thanh TTS",
                        error=err,
                    )
                finally:
                    item["event"].set()

            # Dọn các item còn lại trong download_queue nếu bị interrupt/shutdown để giải phóng waiter nếu có
            while not download_queue.empty():
                try:
                    remaining_item = download_queue.get_nowait()
                    if remaining_item.get("status") == "pending":
                        remaining_item["status"] = "interrupted"
                    remaining_item["event"].set()
                except queue.Empty:
                    break
                    
        # Luồng Producer: Lấy token LLM, tách câu
        def producer_func():
            nonlocal has_error
            seg_counter = 0

            def create_segment_item(seg_text: str, seg_idx: int) -> dict:
                # 1. Snapshot live affect & vision signals dưới STATE_LOCK ngay trước khi quyết định & tải TTS
                with self.camera_server.STATE_LOCK:
                    live_affect = self.camera_server.STATE.get("user_emotion", "neutral")
                    live_face = self.camera_server.STATE.get("face_detected", False)
                if transport_meta.get("user_affect"):
                    live_affect = transport_meta["user_affect"]
                    live_face = True

                if not demo_emotion:
                    is_refusal = any(rf in seg_text.lower() for rf in [
                        "em là trợ lý ảo hỗ trợ thông tin tuyển sinh",
                        "không thuộc phạm vi", "chỉ có thể giải đáp", "xin phép không trả lời"
                    ])
                    is_clarification = any(cl in seg_text.lower() for cl in [
                        "bạn có thể nói rõ hơn", "xin hỏi lại", "ý bạn là", "anh chị muốn hỏi về ngành nào"
                    ])
                    if is_refusal:
                        seg_intent = "refusal"
                    elif is_clarification:
                        seg_intent = "clarification"
                    elif runtime_context.get("override_emotion"):
                        seg_intent = runtime_context.get("intent")
                    else:
                        seg_intent = runtime_context.get("intent") if seg_idx == 1 else None

                    seg_safety = runtime_context.get("safety_context") if seg_idx == 1 else None

                    seg_dec = self.emotion_policy.decide_for_segment(
                        seg_text,
                        seg_idx,
                        total_segments=None,
                        activity_context="speaking",
                        affect=live_affect,
                        face_detected=live_face,
                        safety_context=seg_safety,
                        intent=seg_intent,
                        user_text=cleaned_question,
                        utterance_affect=turn_user_affect,
                        turn_id=current_turn_id,
                        generation=current_gen,
                    )
                else:
                    seg_dec = demo_dec if demo_dec else EmotionDecision(
                        demo_emotion,
                        source="explicit_demo",
                        reason="Biểu cảm demo được yêu cầu",
                        duration_ms=3000,
                        turn_id=current_turn_id,
                        generation=current_gen,
                    )

                seg_voice = get_voice_style_for_emotion(seg_dec.emotion, live_affect)
                return {
                    "text": seg_text,
                    "segment_index": seg_idx,
                    "observed_affect": live_affect,
                    "observed_face": live_face,
                    "observed_gesture": None,
                    "observed_gesture_sustained": False,
                    "decision": seg_dec,
                    "voice_style": seg_voice,
                    "audio": None,
                    "event": threading.Event(),
                    "status": "pending",
                    "error": None,
                    "published": False,
                }

            try:
                # Gom toàn bộ output của assistant trước khi validate và chia segment
                candidate_meta = None
                if isinstance(transport_meta, dict):
                    candidate_meta = transport_meta.get('asr_candidate')
                    if candidate_meta is None and isinstance(transport_meta.get('metadata'), dict):
                        candidate_meta = transport_meta['metadata'].get('asr_candidate')
                stream_kwargs = {}
                if candidate_meta is not None:
                    stream_kwargs['asr_candidate'] = candidate_meta
                raw_chunks = []
                stream_gen = self.assistant.stream_answer(cleaned_question, from_stt=True, raw_stt=raw_stt, **stream_kwargs)
                for chunk in stream_gen:
                    if _CURRENT_INTERRUPT.is_set() or not _RUNNING:
                        break
                    if chunk:
                        raw_chunks.append(chunk)

                full_answer = "".join(raw_chunks)
                actual_provider = getattr(self.assistant, "last_provider", "unknown")
                log(
                    f"💬 [ANSWER EVIDENCE] session_id={session_id} turn_id={current_turn_id} "
                    f"provider={actual_provider} "
                    f"raw_stt={raw_stt!r} alternatives={repair_result['alternatives']!r} "
                    f"confidence={repair_result['confidence']} "
                    f"normalized={repair_result['normalized_query']!r} "
                    f"reason={repair_result['normalization_reason']!r} "
                    f"needs_clarification={repair_result['needs_clarification']} "
                    f"answer_len={len(full_answer)}"
                )
                try:
                    client_to_use = getattr(self.camera_server, "_MQTT_CLIENT", None)
                    if client_to_use is None:
                        from src import camera_server
                        client_to_use = getattr(camera_server, "_MQTT_CLIENT", None)
                    if client_to_use is not None:
                        tel_packet = {
                            "session_id": session_id,
                            "turn_id": current_turn_id,
                            "last_provider": actual_provider,
                            "raw_stt": raw_stt,
                            "cleaned_question": cleaned_question,
                            "answer": full_answer,
                            "timestamp": time.time(),
                        }
                        client_to_use.publish(
                            "robot/ai/turn_telemetry",
                            json.dumps(tel_packet, ensure_ascii=False),
                            qos=1
                        )
                        safe_print(f"[AI ADAM] [Telemetry] Đã gửi turn_telemetry lên MQTT (provider={actual_provider}, answer_len={len(full_answer)})")
                    else:
                        safe_print("[AI ADAM] [Telemetry WARN] MQTT client is None, không thể publish turn_telemetry")
                except Exception as tel_err:
                    safe_print(f"[AI ADAM] [Telemetry ERR] Lỗi gửi turn_telemetry: {tel_err}")

                # Chốt chặn ngôn ngữ đầu ra: chỉ chặn foreign_script (CJK/Cyrillic...), cho phép thuật ngữ tiếng Anh
                output_decision = validate_output_text(full_answer)
                if not output_decision.allowed:
                    # Cải tiến: Nếu bị dính foreign_script:cjk (LLM nhả token tiếng Trung rác ở cuối câu),
                    # thử loại bỏ ký tự CJK rác để khôi phục nội dung tiếng Việt thay vì ép sang câu lỗi.
                    if "cjk" in getattr(output_decision, "reason", ""):
                        cjk_cleaned = re.sub(r'[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]', '', full_answer).strip()
                        cjk_decision = validate_output_text(cjk_cleaned)
                        if cjk_decision.allowed and len(cjk_cleaned) >= 5:
                            log(
                                f"✅ [LANGUAGE GUARD][RECOVERY] Đã lọc ký tự CJK rác, khôi phục output tiếng Việt: {cjk_cleaned!r}"
                            )
                            full_answer = cjk_cleaned
                            output_decision = cjk_decision

                if not output_decision.allowed:
                    log(
                        f"⛔ [LANGUAGE GUARD][OUTPUT] blocked provider=assistant reason={output_decision.reason}"
                    )
                    safe_print(
                        f"[AI ADAM] Thay thế output không phải tiếng Việt bằng fallback (reason={output_decision.reason})"
                    )
                    full_answer = OUTPUT_LANGUAGE_FALLBACK

                sentence_buffer = full_answer

                if sentence_buffer:
                    # Chuẩn hóa viết tắt tránh ngắt câu sai lệch và giúp TTS phát âm đầy đủ
                    sentence_buffer = sentence_buffer.replace("TP.HCM", "Thành phố Hồ Chí Minh")
                    sentence_buffer = sentence_buffer.replace("Tp.HCM", "Thành phố Hồ Chí Minh")
                    sentence_buffer = sentence_buffer.replace("PGS. TS.", "Phó Giáo sư Tiến sĩ ")
                    sentence_buffer = sentence_buffer.replace("PGS.TS.", "Phó Giáo sư Tiến sĩ ")
                    sentence_buffer = sentence_buffer.replace("PGS.", "Phó Giáo sư ")
                    sentence_buffer = sentence_buffer.replace("TS.", "Tiến sĩ ")
                    sentence_buffer = sentence_buffer.replace("ThS.", "Thạc sĩ ")
                    sentence_buffer = sentence_buffer.replace("GS.", "Giáo sư ")
                    sentence_buffer = re.sub(r'\b(\d+)\.\s+(\S)', r'\1 \2', sentence_buffer)

                    # Ẩn khối suy nghĩ <think>...</think>
                    while "<think>" in sentence_buffer and "</think>" in sentence_buffer:
                        start = sentence_buffer.find("<think>")
                        end = sentence_buffer.find("</think>") + len("</think>")
                        sentence_buffer = sentence_buffer[:start] + sentence_buffer[end:]
                    if "<think>" in sentence_buffer and "</think>" not in sentence_buffer:
                        sentence_buffer = ""

                    pattern = r'((?:[^.?!;\n]|\.[a-zA-Z0-9])+(?:\.(?![a-zA-Z0-9])|[?!;\n])+(?=\s))'
                    matches = list(re.finditer(pattern, sentence_buffer))
                    if matches:
                        last_end = 0
                        for m in matches:
                            sentence = m.group(0).strip()
                            clean_s = sentence
                            if clean_s.endswith('.'):
                                if (re.search(r'\b\d+\.$', clean_s) or 
                                    re.search(r'\b(ThS|TS|PGS|GS|TP|Tp|Co|Dr|Prof|vs|ĐH|CĐ|PTN|PTH|P)\.$', clean_s, re.IGNORECASE) or
                                    re.search(r'\b[A-Za-z]\.$', clean_s)):
                                    break
                            last_end = m.end()
                            if sentence and any(c.isalnum() for c in sentence):
                                segments = split_text_for_tts(sentence)
                                for seg in segments:
                                    seg_counter += 1
                                    item = create_segment_item(seg, seg_counter)
                                    playback_queue.put(item)
                                    download_queue.put(item)
                        sentence_buffer = sentence_buffer[last_end:]

                    # Xử lý câu còn lại
                    if sentence_buffer.strip() and any(c.isalnum() for c in sentence_buffer):
                        segments = split_text_for_tts(sentence_buffer.strip())
                        for seg in segments:
                            seg_counter += 1
                            item = create_segment_item(seg, seg_counter)
                            playback_queue.put(item)
                            download_queue.put(item)
            except Exception as prod_err:
                has_error = True
                print(f"[AI ADAM] Lỗi LLM Stream: {prod_err}")
                self._record_system_error(
                    source="llm_stream_error",
                    reason="Lỗi kết nối mô hình LLM Stream",
                    error=prod_err,
                )
                err_msg = "Dạ, hiện tại kết nối đến mô hình AI đang gặp sự cố, anh chị vui lòng kiểm tra lại dịch vụ Ollama giúp em nhé ạ."
                seg_counter += 1
                item = create_segment_item(err_msg, seg_counter)
                playback_queue.put(item)
                download_queue.put(item)

            finally:
                done_event.set()

        t_prod = threading.Thread(target=producer_func, daemon=True)
        t_prod.start()
        
        t_download = threading.Thread(target=tts_downloader_worker, daemon=True)
        t_download.start()
        
        # Luồng Consumer: Phát âm thanh và hiển thị phụ đề đồng bộ
        full_response = ""
        last_sentence = ""
        last_published_sentence = ""
        first_chunk = True
        playback_started = False
        segment_index = 0
        # R3: cờ theo lượt đánh dấu có segment không phát được (TTS rỗng/timeout
        # hoặc publish thất bại). Dùng để không tuyên bố hoàn tất và chặn follow-up.
        delivery_failed = False
        delivery_failed_segments = []
        pending_publish = []
        response_items = []
        
        while not done_event.is_set() or not playback_queue.empty():
            if _CURRENT_INTERRUPT.is_set() or not _RUNNING:
                break
            try:
                item = playback_queue.get(timeout=0.05)
                sentence = item["text"]
                last_sentence = sentence
                segment_index += 1
                
                # Chờ tải xong âm thanh câu này có kiểm soát theo từng khoảng ngắn
                start_wait = time.monotonic()
                wait_step = 0.05
                timed_out = False
                
                while not item["event"].is_set():
                    if _CURRENT_INTERRUPT.is_set() or not _RUNNING:
                        item["status"] = "interrupted"
                        break
                    if not t_download.is_alive() and not item["event"].is_set():
                        print(f"[AI ADAM] Cảnh báo: luồng TTS downloader không còn chạy khi chờ câu: '{sentence[:40]}...'")
                        break
                    if (time.monotonic() - start_wait) >= TTS_ITEM_TIMEOUT_SECONDS:
                        timed_out = True
                        item["status"] = "timeout"
                        print(f"[AI ADAM] Hết thời gian chờ TTS ({TTS_ITEM_TIMEOUT_SECONDS}s) cho câu: '{sentence[:40]}...'")
                        break
                    item["event"].wait(timeout=wait_step)

                if _CURRENT_INTERRUPT.is_set() or not _RUNNING:
                    break

                audio_bytes = None
                if item["event"].is_set():
                    status = item.get("status")
                    if status == "done" and item.get("audio"):
                        audio_bytes = item["audio"]
                    elif status == "empty":
                        print(f"[AI ADAM] Bỏ qua phát âm thanh do TTS rỗng: '{sentence[:40]}...'")
                    elif status == "error":
                        print(f"[AI ADAM] Bỏ qua phát âm thanh do lỗi TTS: '{sentence[:40]}...' (lỗi: {item.get('error')})")
                    elif status == "interrupted":
                        print(f"[AI ADAM] TTS bị ngắt: '{sentence[:40]}...'")
                    elif item.get("audio"):
                        audio_bytes = item["audio"]
                else:
                    if timed_out:
                        print(f"[AI ADAM] Tiếp tục hiển thị phụ đề không có âm thanh do timeout: '{sentence[:40]}...'")
                
                if first_chunk:
                    first_chunk = False
                    playback_started = True

                # B2a2: nếu TTS không có audio hợp lệ (empty/error/timeout) thì
                # không chạy vòng phụ đề từng từ và không ghi vào full_response.
                if not audio_bytes:
                    seg_idx = item.get("segment_index", item.get("index", -1))
                    tts_status = item.get("status", "timeout" if timed_out else "unknown")
                    print(f"[AI ADAM] Bỏ qua phụ đề segment_index={seg_idx} do TTS status={tts_status}: '{sentence[:40]}...'")
                    self._record_system_error(
                        source="tts_segment_skip",
                        reason=f"TTS {tts_status} - không phát phụ đề segment_index={seg_idx}",
                    )
                    # R3: đánh dấu lượt này thiếu audio, không tuyên bố hoàn tất.
                    delivery_failed = True
                    delivery_failed_segments.append((seg_idx, f"tts_{tts_status}"))
                    continue

                # Phát âm thanh qua loa Pi 5 (chỉ đánh dấu published sau khi hàm publish trả success)
                if audio_bytes and not item.get("published", False):
                    turn_has_audio = True
                    # Speaking chỉ bật khi Pi ACK playing (xem _on_audio_ack).
                    # Set thinking off trước khi publish để Pi không thấy idle.
                    self.camera_server.set_thinking(False)

                    # Emotion decision và voice profile đã được gắn đồng bộ từ item
                    dec = item.get("decision")
                    observed_aff = item.get("observed_affect", "neutral")
                    observed_gest = item.get("observed_gesture")
                    seg_voice = item.get("voice_style")
                    if not dec:
                        with self.camera_server.STATE_LOCK:
                            cur_live_aff = self.camera_server.STATE.get("user_emotion", "neutral")
                            cur_live_face = self.camera_server.STATE.get("face_detected", False)
                        if transport_meta.get("user_affect"):
                            cur_live_aff = transport_meta["user_affect"]
                            cur_live_face = True
                        if not demo_emotion:
                            dec = self.emotion_policy.decide_for_segment(
                                sentence,
                                segment_index,
                                total_segments=None,
                                activity_context="speaking",
                                affect=cur_live_aff,
                                face_detected=cur_live_face,
                            )
                        else:
                            dec = demo_dec if demo_dec else EmotionDecision(
                                demo_emotion,
                                source="explicit_demo",
                                reason="Biểu cảm demo được yêu cầu",
                                duration_ms=3000,
                            )

                    safe_print(
                        f"[AI ADAM Telemetry] Segment {segment_index}: emotion={dec.emotion}, "
                        f"source={dec.source}, reason='{dec.reason}', "
                        f"observed_affect={observed_aff}, observed_gesture={observed_gest}, "
                        f"voice={seg_voice}"
                    )

                    self._dispatch_runtime_emotion(
                        dec.emotion,
                        source=dec.source,
                        reason=dec.reason,
                        duration_ms=dec.duration_ms,
                        follow_up=dec.follow_up,
                        follow_up_delay_ms=dec.follow_up_delay_ms,
                        choreography=dec.choreography,
                        ranked_candidates=dec.ranked_candidates,
                        turn_id=current_turn_id,
                        generation=current_gen,
                    )



                    # R2b: reserve unique message_id cho segment này TRƯỚC khi publish.
                    # Phụ đề đầy đủ của segment phải được gửi cùng message_id TRƯỚC publish
                    # vì Pi có thể ACK 'playing' đồng bộ trong lúc publish (mở miệng ngay).
                    seg_message_id = item.get("message_id")
                    if not seg_message_id:
                        seg_message_id = f"seg_{current_turn_id}_{segment_index}_{int(time.time() * 1000)}"
                        item["message_id"] = seg_message_id

                    seg_meta = item.get("meta") or {}
                    seg_timing = seg_meta.get("timing")
                    if seg_timing is not None and not isinstance(seg_timing, dict):
                        print("[AI ADAM] Cảnh báo: timing không phải dict, bỏ timing.")
                        seg_timing = None
                    elif seg_timing:
                        expected_hash = seg_timing.get("audio_sha256")
                        if expected_hash:
                            actual_hash = hashlib.sha256(audio_bytes).hexdigest()
                            if expected_hash != actual_hash:
                                print("[AI ADAM] Cảnh báo: audio_sha256 không khớp, bỏ timing.")
                                seg_timing = None
                        else:
                            print("[AI ADAM] Cảnh báo: timing thiếu audio_sha256, bỏ timing.")
                            seg_timing = None

                    caption_text = seg_meta.get("text", sentence)
                    response_items.append(item)
                    subtitle_sent = False
                    try:
                        _send_subtitle_compatible(
                            self.ws_server,
                            caption_text,
                            message_id=seg_message_id,
                            timing=seg_timing,
                            prevalidated=True,
                        )
                        subtitle_sent = True
                    except Exception as send_err:
                        self._record_system_error(
                            source="main_answer_subtitle",
                            reason="Không gửi được subtitle chính",
                            error=send_err,
                        )

                    if segment_index == 1:
                        log(f"🔊 [ROBOT START SPEAKING]: Bắt đầu phát âm thanh câu trả lời ra loa...")

                    try:
                        if hasattr(self.camera_server, "record_segment_text"):
                            self.camera_server.record_segment_text(seg_message_id, sentence, current_turn_id)
                        try:
                            pub_ok = self.camera_server.publish_audio_to_pi(
                                audio_bytes,
                                message_id=seg_message_id,
                                turn_id=current_turn_id,
                                turn_gen=current_turn_gen,
                            )
                        except TypeError:
                            pub_ok = self.camera_server.publish_audio_to_pi(
                                audio_bytes, message_id=seg_message_id
                            )
                        if pub_ok:
                            item["published"] = True
                            last_published_sentence = sentence
                            self._record_system_success()
                        else:
                            print(f"[AI ADAM] Cảnh báo: Gửi âm thanh thất bại (PUBACK timeout): '{sentence[:40]}...'")
                            self._record_system_error(
                                source="mqtt_pub_retry",
                                reason="Gửi âm thanh MQTT thất bại cần thử lại",
                            )
                            # PUBACK timeout không chứng minh Pi chưa nhận; giữ caption tới terminal check.
                    except Exception as mqtt_err:
                        print(f"[AI ADAM] Lỗi gửi âm thanh MQTT: {mqtt_err}")
                        self._record_system_error(
                            source="mqtt_exception",
                            reason="Lỗi ngoại lệ gửi âm thanh MQTT",
                            error=mqtt_err,
                        )
                else:
                    # Keep the entire response locked; subtitles are still
                    # being rendered and a later sentence may contain audio.
                    pass
                
                # B2a2: chỉ hiển thị phụ đề khi segment đã được publish thành công.
                if not item.get("published", False):
                    seg_idx = item.get("segment_index", item.get("index", -1))
                    print(f"[AI ADAM] Không hiển thị phụ đề segment_index={seg_idx} vì publish_audio_to_pi thất bại: '{sentence[:40]}...'")
                    self._record_system_error(
                        source="subtitle_skip_unpublished",
                        reason=f"publish_audio_to_pi False - bỏ phụ đề segment_index={seg_idx}",
                    )
                    # R3: đánh dấu lượt này thiếu audio, không tuyên bố hoàn tất.
                    delivery_failed = True
                    delivery_failed_segments.append((seg_idx, "publish_failed"))
                    pending_publish.append((seg_idx, seg_message_id, item, subtitle_sent))
                    continue

                # Phụ đề tagged đã được gửi cùng seg_message_id trước publish.
                # Không chạy vòng typing untagged theo len(audio_bytes)/6500 vì
                # caption segment B có thể lấn audio segment A (ghost caption).
                # Chỉ tích lũy full_response nguyên câu; affect được lấy mẫu
                # trong lúc chờ playback thực (ACK playing/terminal hoặc queue
                # wait) bên dưới, độc lập tốc độ phụ đề.
                full_response += sentence + " "

            except queue.Empty:
                # Lấy mẫu affect trong thời gian Pi phát audio: chờ ACK
                # playing/terminal hoặc queue wait. Khoảng ngắn, có giới hạn,
                # không trì hoãn lời nói và không tạo thread leak.
                if playback_started:
                    _sample_deadline = time.monotonic() + 0.05
                    while time.monotonic() < _sample_deadline:
                        if _CURRENT_INTERRUPT.is_set() or not _RUNNING:
                            break
                        with self.camera_server.STATE_LOCK:
                            cur_aff = self.camera_server.STATE.get("user_emotion", "neutral")
                            cur_face = self.camera_server.STATE.get("face_detected", False)
                        affect_tracker.observe(cur_aff, face_detected=cur_face, timestamp=time.monotonic())
                        time.sleep(0.01)
                time.sleep(0.02)

        # Sau khi hết queue: nếu Pi thực sự đang phát nốt segment cuối, tiếp tục
        # lấy mẫu affect theo playback thực (ACK playing/terminal) cho tới khi
        # hết turn hoặc interrupt. Không nới ngưỡng, không giả timestamp, không
        # trì hoãn audio/LLM và không rò thread.
        #
        # Nguồn trạng thái playback: camera_server.get_turn_segments() trả list
        # segment của turn hiện tại với status pending/queued/playing/played/failed.
        # KHÔNG dùng getattr(camera_server, 'is_turn_audio_playing', ...) vì
        # camera_server thật không có API đó; MagicMock sẽ trả truthy vô hạn và
        # làm vòng lặp treo tới hết timeout (20s/turn).
        if playback_started and not _CURRENT_INTERRUPT.is_set() and _RUNNING:
            get_segments_fn = getattr(self.camera_server, "get_turn_segments", None)
            if callable(get_segments_fn):
                _playback_timeout = float(getattr(config, "MQTT_AUDIO_PLAYBACK_TIMEOUT", 20.0))
                _sample_deadline = time.monotonic() + _playback_timeout
                # Trạng thái terminal: không còn gì để chờ.
                _terminal_states = {"played", "failed"}
                # Trạng thái đang phát thực sự.
                _playing_states = {"playing"}
                # Trạng thái chờ phát (đã queue, chưa tới lượt).
                _queued_states = {"pending", "queued"}
                while time.monotonic() < _sample_deadline:
                    if _CURRENT_INTERRUPT.is_set() or not _RUNNING:
                        break
                    try:
                        segments = get_segments_fn()
                    except Exception:
                        # Không có list cụ thể -> không thể xác định playback,
                        # dừng sampling thay vì giả định đang phát.
                        break
                    if not segments:
                        # Không có segment nào -> không có audio thực để bám.
                        break
                    statuses = []
                    for seg in segments:
                        if isinstance(seg, dict):
                            statuses.append(str(seg.get("status", "")))
                        else:
                            statuses.append(str(getattr(seg, "status", "")))
                    if not statuses:
                        break
                    # Nếu mọi segment đã terminal -> hết audio, dừng.
                    if all(s in _terminal_states for s in statuses):
                        break
                    # Chỉ sample khi có ít nhất một segment đang playing thực.
                    # Nếu chỉ có queued/pending, chờ bounded (không sample, không
                    # fake duration) cho tới khi chuyển playing hoặc terminal.
                    if any(s in _playing_states for s in statuses):
                        with self.camera_server.STATE_LOCK:
                            cur_aff = self.camera_server.STATE.get("user_emotion", "neutral")
                            cur_face = self.camera_server.STATE.get("face_detected", False)
                        affect_tracker.observe(cur_aff, face_detected=cur_face, timestamp=time.monotonic())
                        time.sleep(0.05)
                        continue
                    if any(s in _queued_states for s in statuses):
                        # Chờ ngắn cho segment chuyển sang playing; không sample
                        # vì chưa có audio thực phát.
                        time.sleep(0.05)
                        continue
                    # Trạng thái lạ/không xác định -> dừng để tránh treo.
                    break

        # Không gửi final untagged ở cuối process_question: caption tagged
        # từng đoạn đã được gửi cùng seg_message_id trước publish, final untagged
        # sẽ đè caption segment đang phát (ghost caption).

        # Kiểm tra từ khóa tạm biệt.
        # Dùng logic phân biệt của assistant để không kết phiên khi người dùng
        # chỉ cảm ơn (thuần hoặc kèm câu hỏi tiếp/domain). Chỉ tạm biệt rõ ràng
        # mới kết phiên, và không cho phép injection lách qua guard.
        goodbye_target = cleaned_question or q_text
        q_norm = normalize_text(goodbye_target) if isinstance(goodbye_target, str) else ""
        is_goodbye = False
        try:
            is_goodbye = bool(self.assistant._is_real_goodbye(goodbye_target))
        except Exception as exc:
            log(f"⚠️ [GOODBYE] _is_real_goodbye lỗi, fallback an toàn: {exc}")
            is_goodbye = False
        if is_goodbye:
            # Không để câu chứa dấu hiệu injection/ngoài phạm vi lợi dụng
            # nhánh tạm biệt để bỏ qua guard.
            try:
                if self.assistant.scope_guard.is_blocked(goodbye_target):
                    is_goodbye = False
            except Exception:
                pass

        # Snapshot affect cuối cùng
        with self.camera_server.STATE_LOCK:
            final_aff = self.camera_server.STATE.get("user_emotion", "neutral")
            final_face = self.camera_server.STATE.get("face_detected", False)
        affect_tracker.observe(final_aff, face_detected=final_face, timestamp=time.monotonic())

        resolved_affect = affect_tracker.resolve()
        followup_played = False

        # Social follow-up: tối đa một lần, chỉ khi affect phi-neutral bền và không bị interrupt/error/goodbye, người dùng còn hiện diện.
        # R3: nếu lượt này có segment không phát được thì không chạy follow-up để
        # tránh tạo cảm giác lượt đã hoàn tất bình thường.
        # B2b: câu hỏi tường minh yêu cầu ngắn gọn/đếm số câu -> giữ nguyên
        # câu trả lời model nhưng bỏ social boilerplate.
        _concise_request = bool(
            _CONCISE_REQUEST_RE.search(normalize_text(cleaned_question))
            or _CONCISE_REQUEST_RE.search(normalize_text(_corrected_question_for_concise))
        )
        if (
            not _concise_request
            and not _CURRENT_INTERRUPT.is_set()
            and not has_error
            and not delivery_failed
            and not is_goodbye
            and final_face
            and resolved_affect
            and self.social_policy.can_trigger(resolved_affect)
        ):
            followup_text = self.social_policy.get_followup(resolved_affect)
            if followup_text:
                followup_style = get_voice_style(resolved_affect)
                followup_sig = _get_callable_signature(download_tts)
                followup_kwargs = {
                    "voice_style": followup_style,
                    "provider": pinned_provider["value"],
                    "allow_fallback": False,
                    "return_meta": True,
                }
                if _param_supported(followup_sig, "with_timing"):
                    followup_kwargs["with_timing"] = True
                followup_result = download_tts(followup_text, **followup_kwargs)
                if isinstance(followup_result, tuple):
                    followup_audio, followup_meta = followup_result
                    if not isinstance(followup_meta, dict):
                        followup_meta = {}
                else:
                    followup_audio, followup_meta = followup_result, {}

                if not _CURRENT_INTERRUPT.is_set():
                    self.camera_server.set_thinking(False)

                    # Reserve a unique message_id for this follow-up segment so the
                    # subtitle and the audio publish share the same identity.
                    f_message_id = f"followup-{uuid.uuid4().hex}"

                    f_pub_ok = False
                    if followup_audio:
                        turn_has_audio = True
                        # Validate timing if present
                        f_timing = followup_meta.get("timing")
                        if not isinstance(f_timing, dict):
                            f_timing = None
                        if f_timing:
                            expected_hash = f_timing.get("audio_sha256")
                            if expected_hash:
                                actual_hash = hashlib.sha256(followup_audio).hexdigest()
                                if expected_hash != actual_hash:
                                    print("[AI ADAM] Cảnh báo: audio_sha256 không khớp, bỏ timing.")
                                    f_timing = None
                            else:
                                print("[AI ADAM] Cảnh báo: timing thiếu audio_sha256, bỏ timing.")
                                f_timing = None
                        caption_text = followup_meta.get("text", followup_text)
                        _send_subtitle_compatible(
                            self.ws_server,
                            caption_text,
                            color="#00F3FF",
                            typing=False,
                            message_id=f_message_id,
                            timing=f_timing,
                        )
                        try:
                            f_pub_ok = self.camera_server.publish_audio_to_pi(
                                followup_audio, message_id=f_message_id
                            )
                            if not f_pub_ok:
                                print(f"[AI ADAM] Cảnh báo: Gửi âm thanh follow-up thất bại (PUBACK timeout).")
                        except TypeError:
                            # Older publish signature without message_id support.
                            try:
                                f_pub_ok = self.camera_server.publish_audio_to_pi(followup_audio)
                            except Exception as mqtt_err:
                                print(f"[AI ADAM] Lỗi gửi âm thanh follow-up MQTT: {mqtt_err}")
                        except Exception as mqtt_err:
                            print(f"[AI ADAM] Lỗi gửi âm thanh follow-up MQTT: {mqtt_err}")

                    if not f_pub_ok:
                        # TTS rỗng hoặc publish thất bại: clear tentative caption,
                        # close mouth, and do NOT send final subtitle / log /
                        # record followup_played. Only success runs the social record.
                        try:
                            self.ws_server.send_subtitle(
                                "", color="#00F3FF", typing=False, message_id=f_message_id
                            )
                        except TypeError:
                            self.ws_server.send_subtitle("", color="#00F3FF", typing=False)
                        self.camera_server.set_speaking(False)
                        self._force_close_mouth()
                    elif _CURRENT_INTERRUPT.is_set():
                        # Interrupt trước ACK: clear caption cùng ID và force close,
                        # không record followup_played.
                        try:
                            self.ws_server.send_subtitle(
                                "", color="#00F3FF", typing=False, message_id=f_message_id
                            )
                        except TypeError:
                            self.ws_server.send_subtitle("", color="#00F3FF", typing=False)
                        self.camera_server.set_speaking(False)
                        self._force_close_mouth()
                        followup_played = False
                    else:
                        # Success: full caption tagged đã gửi trước publish; không
                        # chạy typing loop hay final duplicate. Chỉ log/record/
                        # full_response khi không interrupt.
                        log(f"🤝 [SOCIAL FOLLOWUP] ({resolved_affect}): {followup_text}")
                        safe_print(f"[AI ADAM] -> Social follow-up ({resolved_affect}): {followup_text}")
                        self.social_policy.record_followup(resolved_affect, followup_text)
                        full_response += " " + followup_text
                        self.assistant.session_manager.add_message("assistant", followup_text)
                        followup_played = True

        if not followup_played:
            self.social_policy.record_turn_without_followup()

        # Release only after the final subtitle (và sau cả social follow-up nếu có).
        # Chờ Pi hoàn tất phát âm thanh của toàn bộ segment trong turn trước khi chuyển sang idle
        if not _CURRENT_INTERRUPT.is_set():
            if not turn_has_audio:
                safe_print(f"[AI ADAM] Turn không có segment âm thanh nào để phát.")
            else:
                wait_turn_fn = getattr(self.camera_server, "wait_for_turn_audio_playback", None)
                playback_timeout = float(getattr(config, "MQTT_AUDIO_PLAYBACK_TIMEOUT", 20.0))
                if callable(wait_turn_fn):
                    playback_ok = wait_turn_fn(timeout_per_segment=playback_timeout)
                    if not playback_ok:
                        safe_print(f"[AI ADAM] Cảnh báo: Có segment chưa hoàn tất playback hoặc timeout trong turn.")
                    else:
                        safe_print(f"[AI ADAM] Pi đã phát xong toàn bộ các segment âm thanh trong turn.")
                else:
                    last_msg_id = getattr(self.camera_server, "get_last_published_message_id", lambda: None)()
                    if last_msg_id:
                        self.camera_server.wait_for_audio_playback(last_msg_id, timeout=playback_timeout)

        # Reconcile only exact current-turn IDs after bounded terminal wait, never republish audio.
        if pending_publish and not _CURRENT_INTERRUPT.is_set():
            segments = self.camera_server.get_turn_segments()
            played_ids = {seg["message_id"] for seg in segments if seg.get("status") == "played"}
            for idx, msg_id, item, subtitle_sent in pending_publish:
                if msg_id in played_ids:
                    item["published"] = True
                    delivery_failed_segments = [entry for entry in delivery_failed_segments if entry != (idx, "publish_failed")]
                elif subtitle_sent:
                    self.ws_server.send_subtitle("", message_id=msg_id)
            delivery_failed = bool(delivery_failed_segments)
            full_response = " ".join(item["text"] for item in response_items if item.get("published"))

        # The Pi consumes this idle event after all blocking ALSA playback callbacks have completed.
        self.camera_server.set_thinking(False)
        self.ws_server.send_speaking(False)
        self.camera_server.set_speaking(False)
        self._force_close_mouth()
        self._dispatch_runtime_emotion(
            AdamEmotion.NORMAL,
            source="turn_end",
            reason="Hoàn tất trả lời câu hỏi trong lượt",
            turn_id=current_turn_id,
            generation=current_gen,
        )

        
        # R3: nếu có segment không phát được, không tuyên bố hoàn tất; hiển thị
        # phụ đề cảnh báo tiếng Việt và log partial failure. Các segment đã phát
        # vẫn được giữ nguyên, không phát lại.
        if delivery_failed:
            failed_detail = ", ".join(
                f"segment_index={idx}({reason})" for idx, reason in delivery_failed_segments
            )
            warning_text = (
                "Xin lỗi, phần trả lời bằng âm thanh chưa đầy đủ do lỗi phát âm thanh. "
                "Một số đoạn có thể chưa được phát ra loa."
            )
            try:
                self.ws_server.send_subtitle(warning_text, color="#FFB300", typing=False)
            except Exception as sub_err:
                print(f"[AI ADAM] Lỗi gửi phụ đề cảnh báo partial: {sub_err}")
            self._record_system_error(
                source="turn_delivery_partial",
                reason=f"Lượt trả lời thiếu audio: {failed_detail}",
            )
            log(f"🤖 [ROBOT ANSWER - PARTIAL]: {full_response.strip()}")
            safe_print(
                f"[AI ADAM] -> Trả lời một phần (thiếu audio): {full_response.strip()} | {failed_detail}\n"
            )
        else:
            log(f"🤖 [ROBOT ANSWER]: {full_response.strip()}")
            safe_print(f"[AI ADAM] -> Đã trả lời xong: {full_response.strip()}\n")

        if nav_coord is not None:
            nav_coord.router.observe_qa_turn(cleaned_question or q_text, full_response.strip())

        # Đưa Robot về chế độ chờ nếu là câu tạm biệt rõ ràng.
        # Chỉ kết phiên SAU khi TTS đã phát xong (đến đây là sau khi phát).
        if is_goodbye:
            self._finalize_goodbye_session(nav_coord=nav_coord)
        else:
            # Đồng bộ mốc idle của phiên SAU khi lượt đã hoàn tất (bao gồm TTS dài),
            # để is_expired() không xóa phiên ngay sau khi trả lời xong.
            # Đồng thời mở lại micro trên Pi 5 và báo trạng thái listening lên tablet ngay lập tức.
            with self.camera_server.STATE_LOCK:
                still_active = self.camera_server.STATE.get("conversation_active", False)
            if still_active:
                try:
                    self.camera_server.publish_audio_status("idle", force=True)
                except TypeError:
                    self.camera_server.publish_audio_status("idle")
                try:
                    self.ws_server.send_state(listening=True, conversation_active=True)
                except Exception as state_err:
                    print(f"[AI ADAM] Lỗi gửi state listening sau khi trả lời: {state_err}")
                if not delivery_failed:
                    self._last_turn_completed_mono = time.monotonic()
                    self.assistant.session_manager.touch()

    def _get_listener_session_token(self):
        """Token phiên thật cho gói STT: session_id từ session_manager + cờ phiên.

        None khi phiên đóng hoặc chưa có session_id (idle/wake); không bao giờ trả
        token rỗng. Đọc STATE_LOCK rồi tới manager lock theo thứ tự, không lồng khoá.
        """
        try:
            with self.camera_server.STATE_LOCK:
                conv_active = self.camera_server.STATE.get("conversation_active", False)
        except Exception:
            return None
        if not conv_active:
            return None
        try:
            info = self.assistant.session_manager.get_owner_presence_info() or {}
        except Exception as e:
            print(f"[AI ADAM] listener session token error: {e}")
            return None
        session_id = info.get("session_id")
        if not isinstance(session_id, str) or not session_id.strip():
            return None
        return ('session_id', session_id.strip())

    def _get_listener_correction_context(self, raw):
        '''Read-only context for an unknown-correction secondary ASR pass.'''
        if not isinstance(raw, str) or not raw.strip():
            return None
        try:
            import src.session_speech_context as speech_ctx
            with self.camera_server.STATE_LOCK:
                state = self.camera_server.STATE
                if state.get('thinking') or state.get('speaking'):
                    return None
                if state.get('voice_query') or state.get('voice_query_envelope'):
                    return None
                if state.get('pending') or state.get('pending_clarification'):
                    return None
            token = self._get_listener_session_token()
            if not (
                isinstance(token, tuple)
                and len(token) == 2
                and token[0] == 'session_id'
                and isinstance(token[1], str)
                and token[1].strip()
            ):
                return None
            sid = token[1].strip()
            snapshot = self.assistant.session_manager.snapshot()
            if getattr(snapshot, 'session_id', None) != sid:
                return None
            transcript = getattr(snapshot, 'session_transcript', None)
            if not isinstance(transcript, (list, tuple)):
                return None
            head = speech_ctx.verify_functional_subject(raw, '')
            prefix_recovery = False
            if not (isinstance(head, str) and head.strip() and not speech_ctx.canonical_correction_token(head)):
                try:
                    prefix_recovery = bool(speech_ctx.prefix_recovery_question(raw))
                except Exception:
                    prefix_recovery = False
            if (isinstance(head, str) and head.strip() and not speech_ctx.canonical_correction_token(head)) or prefix_recovery:
                if self.assistant._raw_guard_blocks(raw):
                    return None
                if self.assistant._is_independent_offtopic(raw):
                    return None
                raw_decision = self.assistant.scope_guard.classify(raw)
                if getattr(raw_decision, 'blocked_category', None):
                    return None
                raw_domain = getattr(raw_decision, 'matched_domain', None)
                if isinstance(raw_domain, str) and raw_domain.strip().lower() == 'social':
                    return None
                return {
                    'session_id': sid,
                    'context_turn_count': len(transcript),
                    'candidate_kind': 'initial',
                }
            token_text = speech_ctx.extract_correction_token(raw)
            if not token_text:
                token_text = speech_ctx.extract_unknown_correction_phrase(raw)
            contextual_heard = None
            if not token_text:
                pending = getattr(snapshot, 'pending_clarification', None)
                if isinstance(pending, dict) and pending.get('session_id') == sid:
                    pending_heard = pending.get('heard_term')
                    if isinstance(pending_heard, str) and pending_heard.strip():
                        contextual_heard = ' '.join(pending_heard.split())
                        token_text = speech_ctx.extract_unknown_correction_phrase(
                            raw, expected_heard=contextual_heard
                        )
            if not token_text or speech_ctx.canonical_correction_token(token_text):
                return None
            frame = speech_ctx.select_asr_candidate_frame(snapshot, None)
            if not isinstance(frame, dict):
                return None
            original = frame.get('original')
            slot = frame.get('slot')
            if not isinstance(original, str) or not original.strip():
                return None
            if not isinstance(slot, str) or not slot.strip():
                return None
            anchored = speech_ctx.extract_anchored_correction(raw)
            if anchored and anchored[0].strip().lower() != slot.strip().lower():
                return None
            for guard_text in (raw, original):
                if self.assistant._raw_guard_blocks(guard_text):
                    return None
                if self.assistant._is_independent_offtopic(guard_text):
                    return None
            raw_decision = self.assistant.scope_guard.classify(raw)
            if getattr(raw_decision, 'blocked_category', None):
                return None
            raw_domain = getattr(raw_decision, 'matched_domain', None)
            if isinstance(raw_domain, str) and raw_domain.strip().lower() == 'social':
                return None
            decision = self.assistant.scope_guard.classify(original)
            if not getattr(decision, 'allowed', False):
                return None
            if getattr(decision, 'blocked_category', None):
                return None
            matched_domain = getattr(decision, 'matched_domain', None)
            if isinstance(matched_domain, str) and matched_domain.strip().lower() == 'social':
                return None
            result = {'session_id': sid, 'context_turn_count': len(transcript)}
            if contextual_heard is not None:
                result['heard_term'] = contextual_heard
            return result
        except Exception:
            return None

    def _on_listener_feedback(self, event):
        """Nhận feedback STT từ voice_listener; chỉ gửi khi phiên hiện tại khớp và đang rảnh."""
        try:
            if not isinstance(event, dict):
                return
            token = event.get("session_token")
            current_token = self._get_listener_session_token()
            with self.camera_server.STATE_LOCK:
                conv_active = self.camera_server.STATE.get("conversation_active", False)
                busy = (self.camera_server.STATE.get("thinking", False)
                        or self.camera_server.STATE.get("speaking", False)
                        or bool(self.camera_server.STATE.get("voice_query")
                                or self.camera_server.STATE.get("voice_query_envelope")))
            # Token rỗng/None (idle hoặc thiếu session_id) không được hiển thị subtitle.
            if not token or token != current_token:
                return
            if not conv_active or busy:
                return
            text = event.get("text") or ""
            # Receipt-only: chỉ speech thật đã qua production threshold mới touch; stt_final/other không refresh.
            if text and event.get("kind") == "stt_receipt":
                self.assistant.session_manager.touch(expected_session_id=current_token[1])
            if not text:
                return
            self.ws_server.send_subtitle(text, color="#00F3FF", typing=bool(event.get("typing", False)))
        except Exception as e:
            print(f"[AI ADAM] listener feedback error: {e}")

    def step_run_loop(self):
        """Thực hiện một chu kỳ kiểm tra trạng thái runtime (dùng cho run_loop và kiểm thử)."""
        query = self.camera_server.claim_voice_query()
        with self.camera_server.STATE_LOCK:
            conversation_active = self.camera_server.STATE.get("conversation_active", False)
            face_detected = self.camera_server.STATE.get("face_detected", False)
            is_busy = (
                self.camera_server.STATE.get("thinking", False)
                or self.camera_server.STATE.get("speaking", False)
            )

        now = time.monotonic()
        nav_coord = getattr(self, "nav_coordinator", None)
        nav_busy = bool(nav_coord is not None and nav_coord.is_navigation_busy)
        if face_detected or is_busy or conversation_active or nav_busy:
            self._last_interaction_time = now
            self._sleepy_dispatched = False
        elif (now - getattr(self, "_last_interaction_time", now)) >= 45.0:
            if not getattr(self, "_sleepy_dispatched", False):
                self._sleepy_dispatched = True
                self._dispatch_runtime_emotion(
                    AdamEmotion.SLEEPY,
                    source="idle_timeout",
                    reason="Không có người dùng trong thời gian dài",
                )

        if face_detected and not getattr(self, "_last_face_detected", False) and not conversation_active and not is_busy and not nav_busy:
            self._dispatch_runtime_emotion(
                AdamEmotion.WELCOMING,
                source="face_appearance",
                reason="Người dùng xuất hiện trước robot",
            )
        self._last_face_detected = face_detected

        if conversation_active and not self._last_conversation_active:
            disable_owner_binding = os.getenv("ADAM_DISABLE_OWNER_BINDING", "0") in ("1", "true", "True")
            snapshot = None if disable_owner_binding else self.camera_server.get_vision_snapshot()
            self.assistant.session_manager.start_session(
                force_new=True, owner_candidate=snapshot
            )
            state = self.assistant.session_manager.get_state()
            current_sess_id = state.session_id if state else None
            log(f"Started a new in-memory conversation session (owner_bound={getattr(state, 'owner_bound', False)}).")
            if nav_coord is not None:
                nav_coord.on_session_started()
            self._dispatch_runtime_emotion(
                AdamEmotion.ATTENTIVE,
                source="voice_listening",
                reason="Robot bắt đầu lắng nghe người dùng",
            )
            # Phát state transition ngay khi phiên chuyển sang active, kể cả
            # trường hợp wake+query đến trong cùng một gói STT (không qua
            # __greeting__). Tablet cần state này để bật _isConversationActive
            # và cho phép timer nhắc nhở 8 giây trong phiên.
            try:
                self.ws_server.send_state(
                    listening=True,
                    conversation_active=True,
                    session_id=current_sess_id,
                )
            except Exception as state_err:
                print(f"[AI ADAM] Lỗi gửi state conversation_active: {state_err}")
            self._publish_conv_state(True)

        if conversation_active and face_detected:
            self.assistant.session_manager.mark_face_seen()

        if nav_coord is not None:
            nav_coord.step()
            with self.camera_server.STATE_LOCK:
                conversation_active = self.camera_server.STATE.get("conversation_active", False)

        # Đọc state trước segment predicate để ownerless coi timeout sau bounded wait là đã kết thúc.
        current_state = self.assistant.session_manager.get_state()
        current_sid = current_state.session_id if current_state is not None else None
        # Chỉ ownerless: timeout là delivery failure đã hết bounded wait, không phải audio đang bay.
        # Owner-bound giữ semantics cũ (timeout vẫn pending); không tính timeout là played/PASS.
        ownerless_now = current_state is not None and not current_state.owner_bound
        terminal_segment_status = ("played", "failed", "timeout") if ownerless_now else ("played", "failed")

        # Compute pending work before expiry so ownerless idle sees real busy state.
        has_pending_query = (
            bool(query)
            or not self.query_queue.empty()
            or bool(self.camera_server.STATE.get("voice_query", ""))
        )
        # Chỉ kiểm tra playing segments và current turn segments thực tế, không dùng AUDIO_QUEUE legacy HTTP buffer
        turn_segments = self.camera_server.get_turn_segments() if hasattr(self.camera_server, "get_turn_segments") else []
        has_pending_segments = any(s.get("status") not in terminal_segment_status for s in turn_segments)
        has_pending_audio = bool(self._playing_segments) or has_pending_segments

        pending_busy_sid = getattr(self, '_pending_audio_busy_session_id', None)
        observed_busy = bool(is_busy or has_pending_query or has_pending_audio)
        if observed_busy and current_sid is not None:
            if pending_busy_sid != current_sid:
                if pending_busy_sid is not None:
                    self.assistant.session_manager.end_busy(expected_session_id=pending_busy_sid)
                if self.assistant.session_manager.begin_busy(expected_session_id=current_sid):
                    self._pending_audio_busy_session_id = current_sid
                else:
                    self._pending_audio_busy_session_id = None
        elif pending_busy_sid is not None and (not observed_busy or current_sid is None):
            self.assistant.session_manager.end_busy(expected_session_id=pending_busy_sid)
            self._pending_audio_busy_session_id = None

        # Kiểm tra timeout 45s (ownerless idle hoặc vắng mặt owner)
        session_expired = self.assistant.session_manager.is_owner_absent_expired(timeout=45.0)

        if conversation_active and session_expired:
            last_turn_done = float(getattr(self, "_last_turn_completed_mono", 0.0) or 0.0)
            in_post_answer_listen_grace = bool(
                last_turn_done > 0.0 and (time.monotonic() - last_turn_done) < 15.0
            )
            if is_busy or has_pending_query or has_pending_audio or in_post_answer_listen_grace:
                # Defer close while busy, pending query, audio in flight, or right after finishing an answer
                pass
            else:
                expiry_reason = (
                    "ownerless_idle_timeout_45s"
                    if current_state is not None and not current_state.owner_bound
                    else "owner_absence_timeout_45s"
                )
                # Atomic decision & end under SessionManager lock to eliminate close-return race
                ended_sess_id = self.assistant.session_manager.try_expire_owner_absence(
                    timeout=45.0, reason=expiry_reason
                )
                if ended_sess_id is not None:
                    self.assistant.end_session(reason=expiry_reason)
                    with self.camera_server.STATE_LOCK:
                        self.camera_server.STATE["conversation_active"] = False
                    conversation_active = False
                    self._last_conversation_active = False
                    log("Conversation session expired due to 45s idle timeout and memory was cleared.")
                    self.ws_server.send_state(
                        listening=True,
                        conversation_active=False,
                        session_id=ended_sess_id,
                    )
                    self._publish_conv_state(False)
                    if nav_coord is not None:
                        nav_coord.on_session_ended(reason=expiry_reason)

        # Nếu Voice Listener hoặc một tác vụ khác đưa robot về idle, xóa phiên.
        # Giữ phiên đến khi xử lý xong câu tạm biệt đang nằm trong queue.
        if (
            not conversation_active
            and self._last_conversation_active
            and not query
            and self.assistant.session_manager.has_active_session()
        ):
            curr_state = self.assistant.session_manager.get_state()
            ended_sess_id = curr_state.session_id if curr_state else self.assistant.session_manager.last_ended_session_id
            self.assistant.end_session(reason="conversation_inactive")
            log("Conversation became inactive; session memory was cleared.")
            self.ws_server.send_state(
                listening=True,
                conversation_active=False,
                session_id=ended_sess_id,
            )
            self._publish_conv_state(False)
            if nav_coord is not None:
                nav_coord.on_session_ended(reason="conversation_inactive")

        self._last_conversation_active = conversation_active
        self._publish_conv_state(conversation_active)
                
        if not query:
            return

        if not conversation_active and nav_coord is not None:
            if nav_coord.handle_utterance(query):
                self.camera_server.set_thinking(False)
                return

        self.assistant.session_manager.ensure_session()
        dispatch_state = self.assistant.session_manager.get_state()
        dispatch_session_id = dispatch_state.session_id if dispatch_state is not None else None
        dispatch_lease_held = False
        if dispatch_session_id is not None:
            if getattr(self, '_pending_audio_busy_session_id', None) == dispatch_session_id:
                # Dùng lại MỘT lease mà latch observed-busy đã giữ cho cùng session — không tăng đôi.
                dispatch_lease_held = True
            elif self.assistant.session_manager.begin_busy(expected_session_id=dispatch_session_id):
                dispatch_lease_held = True
        try:
            if query == "__greeting__":
                if nav_coord is not None:
                    nav_coord.handle_utterance(query)
                self.assistant.session_manager.ensure_session()
                self.assistant.session_manager.touch(expected_session_id=dispatch_session_id)
                # Lời chào đánh thức Robot khi gọi "Adam ơi" hoặc chạm vào mặt Robot
                self._clarify_streak = 0
                self._clarify_unresolved = False
                try:
                    from src.social_dialogue import get_wake_greeting
                    greeting_text = get_wake_greeting()
                except Exception:
                    greeting_text = "Dạ xin chào! Em là Adam, Robot dịch vụ của Khoa Công nghệ Cơ khí IUH. Em có thể giúp gì cho anh/chị ạ?"
                self.speak_text(greeting_text, emotion_before="WELCOMING", color="#00F3FF")
                self.assistant.session_manager.add_message("assistant", greeting_text)
                self._dispatch_runtime_emotion(
                    AdamEmotion.NORMAL,
                    source="greeting_end",
                    reason="Hoàn tất lời chào đón",
                )
                self.ws_server.send_state(listening=True, conversation_active=True)
            elif query == "__clarify__":
                # Voice Listener phát hiện STT mơ hồ giữa nhiều lựa chọn.
                # Bounded: chỉ hỏi lại một lần liên tiếp; marker lặp lại lần thứ
                # hai không phát TTS thêm mà phát trạng thái an toàn "chưa giải
                # quyết", vẫn giữ nguyên phiên và trạng thái lắng nghe; không tạo
                # lượt người dùng giả và không gọi process_question.
                self.assistant.session_manager.ensure_session()
                self.assistant.session_manager.touch(expected_session_id=dispatch_session_id)
                self._clarify_streak = getattr(self, "_clarify_streak", 0) + 1
                if self._clarify_streak <= 1:
                    self._clarify_unresolved = False
                    clarify_text = "Dạ em chưa nghe rõ ý anh/chị. Anh/chị vui lòng nói lại giúp em được không ạ?"
                    self.speak_text(clarify_text, emotion_before="ATTENTIVE", color="#00F3FF")
                    self.assistant.session_manager.add_message("assistant", clarify_text)
                    self._dispatch_runtime_emotion(
                        AdamEmotion.ATTENTIVE,
                        source="clarify_request",
                        reason="STT mơ hồ, yêu cầu người dùng nói lại",
                    )
                    self.ws_server.send_state(listening=True, conversation_active=True)
                else:
                    # Đã hỏi lại một lần mà STT vẫn mơ hồ: không lặp vô hạn.
                    self._clarify_unresolved = True
                    self.camera_server.set_thinking(False)
                    try:
                        self.ws_server.send_state(
                            listening=True,
                            conversation_active=True,
                            clarify_unresolved=True,
                        )
                    except TypeError:
                        self.ws_server.send_state(listening=True, conversation_active=True)
            else:
                self._clarify_streak = 0
                self._clarify_unresolved = False
                self._last_handled_query = query
                if nav_coord is not None and nav_coord.handle_utterance(query):
                    self.camera_server.set_thinking(False)
                    if self.assistant.session_manager.has_active_session():
                        self.ws_server.send_state(listening=True, conversation_active=True)
                else:
                    if not self._try_fast_goodbye(query, nav_coord=nav_coord):
                        self.process_question(query)
        finally:
            if dispatch_session_id is not None and dispatch_lease_held:
                self.assistant.session_manager.end_busy(expected_session_id=dispatch_session_id)
                # Clear latch chỉ khi vẫn cùng session đã capture; loop sau tự bắt lại busy/audio thật.
                if getattr(self, '_pending_audio_busy_session_id', None) == dispatch_session_id:
                    self._pending_audio_busy_session_id = None

    def run_loop(self):
        """Vòng lặp chính tiếp nhận sự kiện từ WakeWordListener / MQTT / Tablet."""
        global _RUNNING
        while _RUNNING:
            wait_fn = getattr(self.camera_server, "wait_voice_query", None)
            if callable(wait_fn):
                wait_fn(0.15)
            else:
                time.sleep(0.15)
            self.step_run_loop()

    def stop(self):
        """Dừng tất cả các dịch vụ."""
        print("[AI ADAM] Đang dừng các dịch vụ con...")
        self._watcher_running = False
        if getattr(self, "nav_coordinator", None) is not None:
            try:
                self.nav_coordinator.stop()
            except Exception:
                pass
        self.assistant.end_session(reason="backend_stopped")
        self.social_policy.reset()
        self.camera_server.unregister_vision_callback(self.gaze_bridge.handle)
        self.camera_server.unregister_vision_callback(self._on_vision_update)
        try:
            self.wake_listener.stop()
        except Exception:
            pass
        try:
            self.camera_server.stop()
        except Exception:
            pass
        try:
            self.ws_server.stop()
        except Exception:
            pass
        print("[AI ADAM] Đã tắt an toàn.")

if __name__ == "__main__":
    service = RobotBackendService()
    try:
        service.start()
    except KeyboardInterrupt:
        service.stop()
    except Exception as e:
        print(f"[AI ADAM] Lỗi nghiêm trọng: {e}")
        service.stop()
