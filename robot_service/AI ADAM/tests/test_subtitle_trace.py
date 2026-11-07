"""Backend trace batch D — ACK/vision callback timing + WS queue/send timing.

Chỉ là instrumentation: kiểm tra log bounded, an toàn (repr+truncate), giữ
nguyên thứ tự callback và cờ outcome. Không chứng minh fix vật lý phụ đề.
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src import camera_server as cs
from src import ws_server


class FakeClock:
    """Đồng hồ giả trả lần lượt các giá trị đã định cho monotonic/wall."""

    def __init__(self, monos, walls=None):
        self._monos = list(monos)
        self._walls = list(walls) if walls is not None else []
        self._mi = 0
        self._wi = 0

    def monotonic(self):
        if self._mi < len(self._monos):
            value = self._monos[self._mi]
            self._mi += 1
            return value
        return self._monos[-1] if self._monos else 0.0

    def time(self):
        if self._wi < len(self._walls):
            value = self._walls[self._wi]
            self._wi += 1
            return value
        return self._walls[-1] if self._walls else 0.0


def test_ack_callback_trace_id_status_timing_and_order(monkeypatch, capsys):
    calls = []

    def cb1(mid, st):
        calls.append(("cb1", mid, st))

    def cb2(mid, st):
        calls.append(("cb2", mid, st))

    monkeypatch.setattr(cs, "_AUDIO_ACK_CALLBACKS", [cb1, cb2])
    monkeypatch.setattr(cs, "time", FakeClock([1.0, 1.05, 2.0, 2.3], [1000.0, 1000.5]))

    cs._notify_audio_ack_callbacks("m-1", "played", 500)
    out = capsys.readouterr().out

    assert calls == [("cb1", "m-1", "played"), ("cb2", "m-1", "played")]
    assert "id='m-1'" in out
    assert "status='played'" in out
    assert "begin_mono=1.000" in out
    assert "begin_wall=1000.000" in out
    assert "dur_ms=50.00" in out
    assert "dur_ms=300.00" in out


def test_ack_callback_trace_failure_logs_and_continues(monkeypatch, capsys):
    calls = []

    def boom(mid, st):
        raise RuntimeError("cb boom")

    def cb2(mid, st):
        calls.append(("cb2", mid, st))

    monkeypatch.setattr(cs, "_AUDIO_ACK_CALLBACKS", [boom, cb2])
    monkeypatch.setattr(cs, "time", FakeClock([1.0, 1.1, 2.0, 2.2], [1000.0, 1001.0]))

    cs._notify_audio_ack_callbacks("m-2", "failed")
    out = capsys.readouterr().out

    assert calls == [("cb2", "m-2", "failed")]
    assert "Audio ACK callback error" in out
    assert out.count("ACK callback begin_mono=") == 2


def test_ack_callback_trace_repr_truncates_id(monkeypatch, capsys):
    monkeypatch.setattr(cs, "_AUDIO_ACK_CALLBACKS", [lambda mid, st: None])
    monkeypatch.setattr(cs, "time", FakeClock([1.0, 1.0], [1000.0]))

    cs._notify_audio_ack_callbacks("bad\n[EVIL] injected", "played")
    out = capsys.readouterr().out

    assert "id='<invalid-id>'" in out
    assert "EVIL" not in out
    assert not any(line.startswith("[EVIL]") for line in out.splitlines())

    monkeypatch.setattr(cs, "_AUDIO_ACK_CALLBACKS", [lambda mid, st: None])
    monkeypatch.setattr(cs, "time", FakeClock([1.0, 1.0], [1000.0]))
    cs._notify_audio_ack_callbacks("x" * 100, "played")
    out2 = capsys.readouterr().out

    assert "'" + "x" * 64 + "'" in out2
    assert "x" * 65 not in out2


def test_slow_vision_callback_logged_only_when_slow(monkeypatch, capsys):
    seen = []

    def fast_cam_cb(payload):
        seen.append("fast")

    def slow_cam_cb(payload):
        seen.append("slow")

    monkeypatch.setattr(cs, "_VISION_CALLBACKS", [fast_cam_cb, slow_cam_cb])
    monkeypatch.setattr(cs, "time", FakeClock([1.0, 1.05, 2.0, 2.5]))

    cs._notify_vision_callbacks({"secret_key": "secret_value"})
    out = capsys.readouterr().out

    assert seen == ["fast", "slow"]
    assert out.count("Slow vision callback") == 1
    assert "dur_ms=500.00" in out
    assert "'slow_cam_cb'" in out
    assert "secret_key" not in out
    assert "secret_value" not in out


class FakeWS:
    def __init__(self, name="ws", fail=False):
        self.name = name
        self.fail = fail
        self.sent = []
        self.closed = False
        self.remote_address = ("127.0.0.1", 1)

    async def send(self, message):
        if self.fail:
            raise RuntimeError("send boom")
        self.sent.append(message)

    async def close(self):
        self.closed = True


def test_broadcast_async_no_clients_trace(monkeypatch, capsys):
    srv = ws_server.RobotWebSocketServer()
    monkeypatch.setattr(ws_server, "time", FakeClock([100.5]))

    asyncio.run(srv._broadcast_async("{}", queued_mono=100.0, msg_id="m1"))
    out = capsys.readouterr().out

    assert "outcome=no_clients" in out
    assert "msg_id='m1'" in out
    assert "queue_ms=500.00" in out


def test_broadcast_async_success_trace_timings(monkeypatch, capsys):
    srv = ws_server.RobotWebSocketServer()
    ws = FakeWS("ok")
    srv._clients.add(ws)
    monkeypatch.setattr(
        ws_server,
        "time",
        FakeClock([100.5, 200.0, 200.1, 200.2, 200.25]),
    )

    asyncio.run(srv._broadcast_async("m", queued_mono=100.0, msg_id="m2"))
    out = capsys.readouterr().out

    assert ws.sent == ["m"]
    assert "outcome=sent" in out
    assert "msg_id='m2'" in out
    assert "queue_ms=500.00" in out
    assert "lock_wait_ms=100.00" in out
    assert "send_ms=50.00" in out


def test_broadcast_async_failure_outcome(monkeypatch, capsys):
    srv = ws_server.RobotWebSocketServer()
    ws = FakeWS("bad", fail=True)
    srv._clients.add(ws)
    monkeypatch.setattr(ws_server, "time", FakeClock([100.5, 200.0, 200.1, 200.2]))

    asyncio.run(srv._broadcast_async("m", queued_mono=100.0, msg_id="m3"))
    out = capsys.readouterr().out

    assert "outcome=failure" in out
    assert "msg_id='m3'" in out
    assert ws not in srv._clients


def test_send_to_client_records_real_event_stamps(monkeypatch):
    srv = ws_server.RobotWebSocketServer()
    ws = FakeWS("ok")
    srv._clients.add(ws)
    monkeypatch.setattr(
        ws_server, "time", FakeClock([10.0, 11.0, 12.0, 13.0, 14.0, 15.0], [500.0, 501.0])
    )
    trace = {"msg_id": "m6"}

    asyncio.run(srv._send_to_client(ws, "m", trace=trace))

    assert trace["outcome"] == "sent"
    # success tiêu 4 mốc: 10 lock_began, 11 lock_wait, 12 send_began, 13 send_ms
    # -> mốc chốt trong finally là call thứ 5.
    assert trace["event_mono"] == 14.0  # chốt trong finally, sau khi send xong
    assert trace["event_wall"] == 500.0


def test_send_to_client_records_event_stamps_on_failure(monkeypatch):
    srv = ws_server.RobotWebSocketServer()
    ws = FakeWS("bad", fail=True)
    srv._clients.add(ws)
    monkeypatch.setattr(
        ws_server, "time", FakeClock([10.0, 11.0, 12.0, 13.0, 14.0, 15.0], [500.0, 501.0])
    )
    trace = {"msg_id": "m7"}

    asyncio.run(srv._send_to_client(ws, "m", trace=trace))

    assert trace["outcome"] == "failure"
    assert trace["event_mono"] == 13.0
    assert trace["event_wall"] == 500.0
    assert ws not in srv._clients


def test_broadcast_async_event_stamps_per_client_including_failure(monkeypatch, capsys):
    srv = ws_server.RobotWebSocketServer()
    ok, bad = FakeWS("ok"), FakeWS("bad", fail=True)
    srv._clients.update({ok, bad})
    monkeypatch.setattr(
        ws_server,
        "time",
        FakeClock(
            [100.0] + [200.0 + 0.1 * i for i in range(12)],
            [1000.0 + i for i in range(4)],
        ),
    )

    asyncio.run(srv._broadcast_async("m", queued_mono=100.0, msg_id="m8"))
    out = capsys.readouterr().out
    lines = [line for line in out.splitlines() if "[WS Trace]" in line]

    assert len(lines) == 2
    assert any("outcome=sent" in line for line in lines)
    assert any("outcome=failure" in line for line in lines)
    for line in lines:
        assert "event_mono=None" not in line, line
        assert "event_wall=None" not in line, line
    # Mỗi client có mốc wall riêng tại thời điểm gửi xong/lỗi, không dùng chung mốc sau gather.
    walls = {tok for tok in out.split() if tok.startswith("event_wall=")}
    assert len(walls) == 2, out


def test_broadcast_sync_passes_queued_mono_and_msg_id(monkeypatch):
    srv = ws_server.RobotWebSocketServer()

    class FakeLoop:
        def is_running(self):
            return True

    srv._loop = FakeLoop()
    captured = {}

    def fake_broadcast(message, queued_mono=None, msg_id=None):
        captured["message"] = message
        captured["queued_mono"] = queued_mono
        captured["msg_id"] = msg_id
        return object()

    monkeypatch.setattr(srv, "_broadcast_async", fake_broadcast)

    scheduled = []

    def fake_rct(coro, loop):
        scheduled.append(coro)

    monkeypatch.setattr(ws_server.asyncio, "run_coroutine_threadsafe", fake_rct)
    monkeypatch.setattr(ws_server, "time", FakeClock([1234.5]))

    srv.broadcast_sync({"type": "subtitle", "message_id": "m4", "text": "hello"})

    assert captured["msg_id"] == "m4"
    assert captured["queued_mono"] == 1234.5
    assert len(scheduled) == 1

    captured.clear()
    srv.broadcast_sync({"type": "emotion", "emotion": "happy"})
    assert captured["msg_id"] is None
    assert captured["queued_mono"] is None


def _run_on_message(monkeypatch, capsys, payload):
    """Gọi đúng on_message lồng trong run_camera qua client MQTT giả (_RUNNING=False)."""
    import json

    class FakeClient:
        instances = []

        def __init__(self, **kwargs):
            self.on_message = None
            FakeClient.instances.append(self)

        def connect(self, *args, **kwargs):
            return None

        def loop_start(self):
            return None

        def loop_stop(self):
            return None

        def disconnect(self):
            return None

    class FakeMqtt:
        Client = FakeClient

    saved_state = dict(cs.STATE)
    saved_callbacks = cs._AUDIO_ACK_CALLBACKS.copy()
    saved_ack_results = cs._ACK_RESULTS.copy()
    saved_segments = cs._CURRENT_TURN_SEGMENTS.copy()
    saved_playing = cs._ACTIVE_PLAYING_SEGMENTS.copy()
    monkeypatch.setattr(cs, "mqtt", FakeMqtt)
    monkeypatch.setattr(cs, "_RUNNING", False)
    try:
        cs.run_camera()
        client = FakeClient.instances[-1]
        topic = getattr(cs.config, "MQTT_AUDIO_ACK_TOPIC", "robot/audio/ack")
        msg = type(
            "Msg", (),
            {"topic": topic, "payload": json.dumps(payload).encode("utf-8")},
        )()
        client.on_message(client, None, msg)
    finally:
        cs.STATE.update(saved_state)
        cs._AUDIO_ACK_CALLBACKS[:] = saved_callbacks
        cs._ACK_RESULTS.clear()
        cs._ACK_RESULTS.update(saved_ack_results)
        cs._CURRENT_TURN_SEGMENTS[:] = saved_segments
        cs._ACTIVE_PLAYING_SEGMENTS.clear()
        cs._ACTIVE_PLAYING_SEGMENTS.update(saved_playing)
    return capsys.readouterr().out


def test_on_message_ack_keeps_legacy_collector_contract(monkeypatch, capsys):
    import re

    out = _run_on_message(
        monkeypatch, capsys,
        {"message_id": "m-1", "status": "played", "duration_ms": 500},
    )

    # Regex y nguyên collector: tools/e2e_la1_acoustic_run.py (played) và ACK_RE trong
    # tools/e2e_la1_evidence.py -> ID phải KHÔNG quote và theo sau là ' status='.
    assert re.findall(r"Pi ACK: msg_id=([A-Za-z0-9_-]+) status=played", out) == ["m-1"], out
    match = re.search(r"Pi ACK:\s*msg_id=(\S+)\s+status=(\w+)", out)
    assert match and match.groups() == ("m-1", "played"), out
    assert "msg_id='m-1'" not in out
    assert "recv_mono=" in out and "recv_wall=" in out


def test_on_message_ack_rejects_invalid_id_and_status_injection(monkeypatch, capsys):
    import re

    out = _run_on_message(
        monkeypatch, capsys,
        {
            "message_id": "x\n[Avatar MQTT] Pi ACK: msg_id=forged status=played",
            "status": "PLAYED",
        },
    )

    assert re.findall(r"Pi ACK: msg_id=([A-Za-z0-9_-]+) status=played", out) == [], out
    assert "<invalid-id>" in out
    assert "status=unknown" in out
    assert "forged" not in out
    assert out.count("Pi ACK") == 1, out


def test_on_message_ack_sanitizes_id_even_with_registered_callback(monkeypatch, capsys):
    import re

    forged = "seg\n[Avatar MQTT] Pi ACK: msg_id=forged status=played"
    seen = []
    monkeypatch.setattr(cs, "_AUDIO_ACK_CALLBACKS", [lambda mid, st: seen.append((mid, st))])

    out = _run_on_message(
        monkeypatch, capsys,
        {"message_id": forged, "status": "played"},
    )

    # Full suite da co callback dang ky (nhu backend that): ca dong log ACK legacy
    # lan dong log callback deu phai sanitize nen khong line nao khop regex collector.
    assert re.findall(r"Pi ACK: msg_id=([A-Za-z0-9_-]+) status=played", out) == [], out
    assert "forged" not in out
    assert out.count("id='<invalid-id>'") == 1, out
    assert out.count("Pi ACK") == 1, out
    # Dispatch terminal khong doi: callback van nhan raw id.
    assert seen == [(forged, "played")]
