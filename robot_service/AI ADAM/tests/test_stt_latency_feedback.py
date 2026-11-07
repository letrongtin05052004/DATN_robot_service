"""Regression B1 test-only: STT feedback + session-token guard (không MQTT/network)."""

from __future__ import annotations

import os
import sys
import threading
import time
import types

import pytest

_SRC = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for _p in (_SRC, _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import speech_recognition as sr  # noqa: E402
import voice_listener as vl  # noqa: E402
from voice_listener import WakeWordListener  # noqa: E402
import robot_backend as rb  # noqa: E402

_FRAME = int(16000 * 20 / 1000) * 2  # 20ms @ 16k/16bit

def _audio():
    """4 piece khác kích thước: speech 2.2/2.4/2.6/2.8s xen pause 0.6s (tổng 11.8s)."""
    sp = lambda n: b"\xe8\x03" * ((_FRAME // 2) * n)
    si = lambda n: b"\x00" * (_FRAME * n)
    return sr.AudioData(sp(110) + si(30) + sp(120) + si(30) + sp(130) + si(30) + sp(140), 16000, 2)

class _Tracker:
    def __init__(self):
        self.lock = threading.Lock()
        self.in_flight = self.max_in_flight = 0
        self.three_running, self.release = threading.Event(), threading.Event()

class _SplitRecognizer:
    """size -> index; đo song song; delay đảo thứ tự hoàn tất; size lạ trả chính size."""

    def __init__(self, size_to_index=None, tracker=None, delays=None, error_index=None):
        self.size_to_index, self.tracker = size_to_index, tracker
        self.delays, self.error_index = delays or {}, error_index

    def recognize_google(self, audio, language="vi-VN", show_all=True):
        size = len(audio.get_raw_data())
        if self.size_to_index is None:
            return {"alternative": [{"transcript": str(size)}]}
        idx = self.size_to_index[size]
        tr = self.tracker
        if tr is not None:
            with tr.lock:
                tr.in_flight += 1
                tr.max_in_flight = max(tr.max_in_flight, tr.in_flight)
                if tr.in_flight >= 3:
                    tr.three_running.set()
            try:
                tr.release.wait(5.0)
            finally:
                with tr.lock:
                    tr.in_flight -= 1
        if idx == self.error_index:
            raise sr.UnknownValueError("piece hỏng")
        if self.delays.get(idx):
            time.sleep(self.delays[idx])
        return {"alternative": [{"transcript": f"p{idx}"}]}

def _sizes_and_audio():
    audio = _audio()
    discovery = vl._recognize_google_phrases(_SplitRecognizer(), audio)
    return audio, [seg["end_byte"] - seg["start_byte"] for seg in discovery.get("segments") or []]

def test_phrase_split_three_workers_ordered_and_all_or_nothing():
    audio, sizes = _sizes_and_audio()
    assert len(sizes) >= 3 and len(set(sizes)) == len(sizes)
    tracker = _Tracker()
    index_map = {size: i for i, size in enumerate(sizes)}
    recognizer = _SplitRecognizer(index_map, tracker=tracker, delays={i: 0.30 - 0.02 * i for i in range(len(sizes))})
    box = {}
    worker = threading.Thread(target=lambda: box.update(v=vl._recognize_google_phrases(recognizer, audio)), daemon=True)
    worker.start()
    assert tracker.three_running.wait(5.0), "không quan sát được 3 piece chạy song song"
    tracker.release.set()
    worker.join(10.0)
    assert not worker.is_alive()
    assert tracker.max_in_flight == 3
    assert vl._phrase_alt_text(vl._phrase_alts(box["v"])[0]) == " ".join(f"p{i}" for i in range(len(sizes)))

def test_phrase_piece_error_propagates_without_partial_result():
    audio, sizes = _sizes_and_audio()
    index_map = {size: i for i, size in enumerate(sizes)}
    with pytest.raises(sr.UnknownValueError):
        vl._recognize_google_phrases(_SplitRecognizer(index_map, error_index=1), audio)

def test_recognizer_operation_timeout_is_six_seconds():
    assert WakeWordListener().recognizer.operation_timeout == 6.0

class _FakeCameraServer:
    def __init__(self, result=True):
        self.calls, self.result = [], result
    def publish_voice_query(self, query):
        self.calls.append(query)
        return self.result

def _listener(token_fn=None):
    listener = WakeWordListener.__new__(WakeWordListener)
    if token_fn is not None:
        listener.session_token_callback = token_fn
    return listener

def test_packet_token_a_then_b_rejects_publish_including_clarify():
    current, server = {"token": ("session_id", "A")}, _FakeCameraServer()
    listener = _listener(lambda: current["token"])
    assert listener._capture_packet_session_token() == ("session_id", "A")
    current["token"] = ("session_id", "B")
    assert listener._session_packet_current() is False
    assert listener._publish_voice_query(server, "__clarify__") is False
    assert listener._publish_voice_query(server, "câu hỏi mới") is False
    assert server.calls == []

def test_idle_none_packet_stays_valid_and_wake_still_publishes():
    listener, server = _listener(lambda: None), _FakeCameraServer()
    assert listener._capture_packet_session_token() is None
    assert listener._session_packet_current() is True
    assert listener._publish_voice_query(server, "__greeting__") is True
    assert server.calls == ["__greeting__"]

def test_idle_packet_cannot_leak_into_new_session():
    current, server = {"token": None}, _FakeCameraServer()
    listener = _listener(lambda: current["token"])
    assert listener._capture_packet_session_token() is None
    current["token"] = ("session_id", "S2")
    assert listener._session_packet_current() is False
    assert listener._publish_voice_query(server, "câu hỏi cũ") is False
    assert server.calls == []

def test_legacy_new_instance_without_callback_has_no_guard():
    listener, server = _listener(), _FakeCameraServer()
    assert listener._session_packet_current() is True
    assert listener._publish_voice_query(server, "câu hỏi") is True
    assert server.calls == ["câu hỏi"]

class _StateStub:
    def __init__(self, **overrides):
        self.STATE = {"conversation_active": False, "thinking": False, "speaking": False,
                      "voice_query": "", "voice_query_envelope": None}
        self.STATE.update(overrides)
        self.STATE_LOCK = threading.Lock()

class _WSStub:
    def __init__(self):
        self.subtitles = []
    def send_subtitle(self, text, color=None, typing=False):
        self.subtitles.append({"text": text, "color": color, "typing": typing})

class _ManagerStub:
    def __init__(self, session_id):
        self.session_id = session_id
        self.touched = []
    def get_owner_presence_info(self):
        return {"session_id": self.session_id}
    def touch(self, expected_session_id=None):
        self.touched.append(expected_session_id)

def _backend(overrides=None, session_id="S1"):
    backend = rb.RobotBackendService.__new__(rb.RobotBackendService)
    backend.camera_server = _StateStub(**(overrides or {}))
    backend.ws_server = _WSStub()
    backend.assistant = types.SimpleNamespace(session_manager=_ManagerStub(session_id))
    return backend

def _event(token, text="Xin chào Adam", typing=True):
    return {"kind": "stt_receipt", "text": text, "typing": typing, "session_token": token}

def test_feedback_non_receipt_final_does_not_touch():
    backend = _backend({"conversation_active": True}, session_id="S1")
    backend._on_listener_feedback({"kind": "stt_final", "text": "Xin chào Adam",
                                   "typing": False, "session_token": ("session_id", "S1")})
    assert backend.assistant.session_manager.touched == []
    assert backend.ws_server.subtitles == [{"text": "Xin chào Adam", "color": "#00F3FF", "typing": False}]

def test_feedback_receipt_touches_expected_session_once():
    backend = _backend({"conversation_active": True}, session_id="S1")
    backend._on_listener_feedback(_event(("session_id", "S1")))
    assert backend.assistant.session_manager.touched == ["S1"]

def test_feedback_valid_real_session_id_sends_exactly_one_subtitle():
    backend = _backend({"conversation_active": True}, session_id="S1")
    backend._on_listener_feedback(_event(("session_id", "S1")))
    assert backend.ws_server.subtitles == [{"text": "Xin chào Adam", "color": "#00F3FF", "typing": True}]

@pytest.mark.parametrize("token", [None, ("session_id", ""), ("session_id", "S_OLD"), ("vision_epoch", "5")])
def test_feedback_rejects_missing_stale_or_non_session_token(token):
    backend = _backend({"conversation_active": True}, session_id="S1")
    backend._on_listener_feedback(_event(token))
    assert backend.ws_server.subtitles == []

@pytest.mark.parametrize("overrides", [
    {"conversation_active": False},
    {"conversation_active": True, "thinking": True},
    {"conversation_active": True, "speaking": True},
    {"conversation_active": True, "voice_query": "câu hỏi đang chờ"},
    {"conversation_active": True, "voice_query_envelope": {"text": "chờ"}},
])
def test_feedback_rejects_closed_or_busy_state(overrides):
    backend = _backend(overrides, session_id="S1")
    backend._on_listener_feedback(_event(("session_id", "S1")))
    assert backend.ws_server.subtitles == []

def test_session_token_comes_from_manager_and_active_flag():
    assert _backend({"conversation_active": True}, "  S9  ")._get_listener_session_token() == ("session_id", "S9")
    assert _backend({"conversation_active": False}, "S9")._get_listener_session_token() is None
    assert _backend({"conversation_active": True}, "")._get_listener_session_token() is None
    assert _backend({"conversation_active": True}, None)._get_listener_session_token() is None
