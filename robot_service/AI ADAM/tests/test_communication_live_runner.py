"""Unit tests cho communication_live_runner.py.

Kiểm tra:
- Phát hiện __clarify__ và không chờ 150s khi robot đã hoàn tất phát lời nhắc
- Phân biệt answer và clarify, không tính clarify là answer nội dung (complete=False)
- Xác nhận clarify_delivered và đánh dấu needs_repeat khi có ACK played từ Pi
- Thu thập evidence từ ADB cho tablet mà không làm crash runner
"""

import sys
import json
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


# Thêm thư mục deploy chứa communication_live_runner vào sys.path
ROOT = Path(__file__).resolve().parents[2]
DEPLOY_DIR = ROOT / "artifacts" / "deploy_20261008"
if str(DEPLOY_DIR) not in sys.path:
    sys.path.insert(0, str(DEPLOY_DIR))

import communication_live_runner as runner


@pytest.mark.parametrize("branch", ["failed_screencap", "failed_pull", "exec", "fallback"])
def test_capture_fresh_png_and_provenance(monkeypatch, tmp_path, branch):
    dest = tmp_path / "tablet.png"
    old = b"\x89PNG\r\n\x1a\n" + b"old" * 400
    fresh = b"\x89PNG\r\n\x1a\n" + b"new" * 400
    dest.write_bytes(old)
    commands = []
    monkeypatch.setattr(runner, "get_adb_cmd", lambda: "adb")

    def adb_run(command, **kwargs):
        commands.append(command)
        assert command[:3] == ["adb", "-s", "tablet-id"]
        if "exec-out" in command:
            return subprocess.CompletedProcess(command, 0 if branch == "exec" else 1,
                                               fresh if branch == "exec" else b"", b"")
        if "screencap" in command:
            return subprocess.CompletedProcess(command, 1 if branch == "failed_screencap" else 0, b"", b"")
        if "pull" in command:
            # Old remote exists even when screencap fails: pulling it must be forbidden.
            Path(command[-1]).write_bytes(old if branch == "failed_screencap" else fresh)
            return subprocess.CompletedProcess(command, 1 if branch == "failed_pull" else 0, b"", b"")
        return subprocess.CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr(runner.subprocess, "run", adb_run)
    success = branch in ("exec", "fallback")
    assert runner.capture_tablet_screenshot(dest, device_id="tablet-id") is success
    assert dest.read_bytes() == (fresh if success else old)
    if branch == "failed_screencap":
        assert not any("pull" in cmd for cmd in commands)
    for command in commands:
        if "pull" in command:
            assert command[-1] != str(dest)
            assert command[-2] != "/sdcard/tablet_screen_tmp.png"
    provenance = json.loads(dest.with_suffix(".capture.json").read_text())
    assert provenance["device"] == "tablet-id"
    assert provenance["branch"] == ("exec-out" if branch == "exec" else "fallback")
    assert provenance["capture_end_time"] >= provenance["capture_begin_time"]
    assert provenance["returncodes"]["exec-out"] == (0 if branch == "exec" else 1)
    assert bool(provenance["error"]) is not success
    if branch != "exec":
        assert provenance["remote_path"].startswith("/sdcard/tablet_screen_")


def test_capture_invalid_png_preserves_old_destination(monkeypatch, tmp_path):
    dest = tmp_path / "tablet.png"
    dest.write_bytes(b"old user data")
    monkeypatch.setattr(runner, "get_adb_cmd", lambda: "adb")
    def adb_run(command, **kwargs):
        if "pull" in command:
            Path(command[-1]).write_bytes(b"x" * 1200)
        return subprocess.CompletedProcess(command, 0, b"x" * 1200, b"")

    monkeypatch.setattr(runner.subprocess, "run", adb_run)
    assert runner.capture_tablet_screenshot(dest, "tablet-id") is False
    assert dest.read_bytes() == b"old user data"
    assert json.loads(dest.with_suffix(".capture.json").read_text())["error"] == "invalid PNG signature/size"


def test_collect_failed_reminder_capture_never_exposes_old_screenshot(monkeypatch, tmp_path):
    old = tmp_path / "tablet_S2_1_reminder.png"
    old.write_bytes(b"old screenshot")
    marker = "[RobotSocket] In-session listening reminder activated (#FF007F)."
    monkeypatch.setattr(runner, "HERE", tmp_path)
    monkeypatch.setattr(runner.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(runner, "status", lambda: {
        "conversation_active": True, "face_detected": True,
        "thinking": False, "speaking": False, "audio_queue_count": 0})
    monkeypatch.setattr(runner, "play", lambda mp3: None)
    monkeypatch.setattr(runner, "synthesize", lambda text, name: tmp_path / "mock.mp3")
    monkeypatch.setattr(runner, "appended", lambda path, offset:
                        "voice_query accepted: 'question'\n[ROBOT ANSWER]: Answer"
                        if path == runner.VOICE_LOG else
                        "[msg_id=reminder_test] Published\nPi ACK: msg_id=reminder_test status=played")
    monkeypatch.setattr(runner, "run", lambda *args: MagicMock(
        stdout="Sent ACK status=played message_id=reminder_test"))
    monkeypatch.setattr(runner, "collect_adb_evidence", lambda: {
        "available": True, "device_id": "tablet-id", "app_in_foreground": True})
    monkeypatch.setattr(runner, "get_adb_cmd", lambda: "adb")
    monkeypatch.setattr(runner.subprocess, "run", lambda command, **kwargs:
                        subprocess.CompletedProcess(command, 0,
                                                    "tablet-id\tdevice\n" if "devices" in command else marker, ""))
    monkeypatch.setattr(runner, "capture_tablet_screenshot", lambda *args, **kwargs: False)
    result = runner.collect("S2", 1, "question", "mock", measure_reminder=True)
    assert result["complete"] is True
    assert result["reminder"]["activated"] is True
    assert result["tablet_evidence"]["reminder_screenshot"] is None
    assert result["reminder"]["screenshot"] is None
    assert old.read_bytes() == b"old screenshot"


def test_evaluate_stability_with_answer():
    voice = "[2026-10-10 23:02:47] 🤖 [ROBOT ANSWER]: Dạ em là Adam."
    status_ready = {"thinking": False, "speaking": False, "audio_queue_count": 0}
    is_stable, answered, clarified, input_blocked = runner.evaluate_stability(voice, 1, status_ready)

    assert is_stable is True
    assert answered is True
    assert clarified is False
    assert input_blocked is False


def test_evaluate_stability_with_clarify():
    # Khi STT mơ hồ, voice_listener chấp nhận __clarify__
    voice = "[2026-10-10 23:06:32] voice_query accepted: '__clarify__'"
    status_ready = {"thinking": False, "speaking": False, "audio_queue_count": 0}
    is_stable, answered, clarified, input_blocked = runner.evaluate_stability(voice, 3, status_ready)

    assert is_stable is True
    assert answered is False
    assert clarified is True
    assert input_blocked is False


def test_evaluate_stability_not_ready():
    voice = "voice_query accepted: '__clarify__'"
    status_busy = {"thinking": False, "speaking": True, "audio_queue_count": 1}
    is_stable, answered, clarified, input_blocked = runner.evaluate_stability(voice, 3, status_busy)

    assert is_stable is False
    assert clarified is True


def test_collect_clarify_distinguished_and_needs_repeat(monkeypatch, tmp_path):
    mock_voice = (
        "[2026-10-10 23:06:32] Heard from MQTT Audio: 'nhảy Adam có chắc chắn'\n"
        "[2026-10-10 23:06:32] voice_query accepted: '__clarify__'\n"
    )
    mock_backend = (
        "[Avatar MQTT] [seq=1] [msg_id=msg_123] Published 25000 bytes audio (PUBACK ok)\n"
        "[Avatar MQTT] Pi ACK: msg_id=msg_123 status=played\n"
    )
    mock_journal = (
        "2026-10-10T23:06:39+07:00 pi5 python3[1630]: [Audio Service] Sent ACK status=played message_id=msg_123\n"
    )

    monkeypatch.setattr(runner, "status", lambda: {"conversation_active": True, "thinking": False, "speaking": False, "audio_queue_count": 0})
    monkeypatch.setattr(runner, "play", lambda mp3: None)
    monkeypatch.setattr(runner, "synthesize", lambda text, name: tmp_path / f"{name}.mp3")
    monkeypatch.setattr(runner, "appended", lambda path, offset: mock_voice if "voice" in str(path) else mock_backend)
    monkeypatch.setattr(runner, "run", lambda *args: MagicMock(stdout=mock_journal))
    monkeypatch.setattr(runner, "collect_adb_evidence", lambda: {"available": True, "device_id": "mock_tablet"})

    res = runner.collect("test_scene", 3, "Nãy Adam có chắc chắn nói...", "test_clip")

    # Clarify được ghi riêng, không tính là answer
    assert len(res["clarify"]) == 1
    assert "__clarify__" in res["clarify"][0]
    assert len(res["answer"]) == 0

    # Pi đã phát ACK played cho msg_id published -> clarify_delivered = True, needs_repeat = True
    assert res["clarify_delivered"] is True
    assert res["needs_repeat"] is True

    # Complete phải là False vì đây là clarify chứ không phải câu trả lời nội dung
    assert res["complete"] is False

    # ADB evidence có mặt
    assert res["tablet_evidence"]["available"] is True


def test_collect_normal_answer_complete(monkeypatch, tmp_path):
    mock_voice = (
        "[2026-10-10 23:02:31] Heard from MQTT Audio: 'Cơ điện tử học gì?'\n"
        "[2026-10-10 23:02:31] voice_query accepted: 'cơ điện tử học gì'\n"
        "[2026-10-10 23:02:47] 🤖 [ROBOT ANSWER]: Ngành Cơ điện tử kết hợp cơ khí và điện tử.\n"
    )
    mock_backend = (
        "[Avatar MQTT] [seq=1] [msg_id=msg_456] Published 28000 bytes audio (PUBACK ok)\n"
        "[Avatar MQTT] Pi ACK: msg_id=msg_456 status=played\n"
    )
    mock_journal = (
        "2026-10-10T23:02:47+07:00 pi5 python3[1630]: [Audio Service] Sent ACK status=played message_id=msg_456\n"
    )

    monkeypatch.setattr(runner, "status", lambda: {"conversation_active": True, "thinking": False, "speaking": False, "audio_queue_count": 0})
    monkeypatch.setattr(runner, "play", lambda mp3: None)
    monkeypatch.setattr(runner, "synthesize", lambda text, name: tmp_path / f"{name}.mp3")
    monkeypatch.setattr(runner, "appended", lambda path, offset: mock_voice if "voice" in str(path) else mock_backend)
    monkeypatch.setattr(runner, "run", lambda *args: MagicMock(stdout=mock_journal))
    monkeypatch.setattr(runner, "collect_adb_evidence", lambda: {"available": True, "device_id": "mock_tablet"})

    res = runner.collect("test_scene", 1, "Cơ điện tử học gì?", "test_clip_1")

    assert len(res["answer"]) == 1
    assert len(res["clarify"]) == 0
    assert res["clarify_delivered"] is False
    assert res["needs_repeat"] is False
    assert res["complete"] is True


def test_collect_adb_evidence_structure():
    # Khi chạy trực tiếp, hàm trả về dict an toàn có trường available
    evidence = runner.collect_adb_evidence()
    assert isinstance(evidence, dict)
    assert "available" in evidence


def test_extract_and_correlate_audio_ids():
    backend_log = (
        "[Avatar MQTT] [seq=1] [msg_id=seg_turn_01_1] Published 35712 bytes audio (PUBACK ok)\n"
        "[Avatar MQTT] Pi ACK: msg_id=seg_turn_01_1 status=queued\n"
        "[Avatar MQTT] [seq=2] [msg_id=seg_turn_01_2] Published 40000 bytes audio (PUBACK ok)\n"
        "[Avatar MQTT] [seq=3] [msg_id=seg_turn_01_3] Published 25000 bytes audio (PUBACK ok)\n"
        "[Avatar MQTT] Pi ACK: msg_id=seg_turn_01_1 status=played\n"
        "[Avatar MQTT] Pi ACK: msg_id=seg_turn_01_2 status=played\n"
    )
    # Journal có lặp lại ACK played cho seg_turn_01_1 (duplicate transmission)
    journal_log = (
        "pi5 python3: Sent ACK status=queued message_id=seg_turn_01_1\n"
        "pi5 python3: Sent ACK status=played message_id=seg_turn_01_1\n"
        "pi5 python3: Sent ACK status=played message_id=seg_turn_01_1\n"
        "pi5 python3: Sent ACK status=played message_id=seg_turn_01_2\n"
    )

    corr = runner.extract_and_correlate_audio_ids(backend_log, journal_log)

    assert corr["audio_ids"]["published"] == ["seg_turn_01_1", "seg_turn_01_2", "seg_turn_01_3"]
    assert corr["audio_ids"]["played"] == ["seg_turn_01_1", "seg_turn_01_2"]
    # seg_turn_01_3 được published nhưng chưa nhận played
    assert corr["audio_ids"]["missing"] == ["seg_turn_01_3"]

    # Đếm theo unique ID thực tế của Pi played, không đếm tổng dòng journal
    assert corr["audio_counts"]["played"] == 2
    assert corr["audio_counts"]["missing"] == 1
    assert corr["audio_counts"]["error"] == 0


def test_evaluate_subtitle_exactness_unknown():
    answer_text = "Dạ, Adam không bịa URL và mã phòng."
    message_ids = ["seg_01_1", "seg_01_2"]

    sub = runner.evaluate_subtitle(answer_text, message_ids)
    assert sub["text"] == answer_text
    assert sub["message_ids"] == message_ids
    # Khi chưa có chứng minh trực quan OCR từ tablet, exactness giữ nguyên là 'unknown'
    assert sub["exactness"] == "unknown"


def test_stop_after_repeat_without_stt(monkeypatch, tmp_path):
    """Kiểm tra runner dừng ngay khi lượt repeat không có STT, không tiếp tục phát goodbye."""
    prompts = [
        {"scene": "test_admission", "turns": ["Turn 1", "Turn 2", "Turn 3", "Turn 4"]}
    ]
    monkeypatch.setattr(runner, "load_prompts", lambda *args: prompts)
    monkeypatch.setattr(runner, "RESULTS", tmp_path / "test_results.json")
    monkeypatch.setattr(runner, "synthesize", lambda text, name: tmp_path / f"{name}.mp3")
    monkeypatch.setattr(runner, "run", lambda *args: MagicMock(stdout=""))

    calls = []

    def mock_collect(scene, turn, prompt, name):
        calls.append((turn, prompt))
        if turn == "wake":
            return {"turn": "wake", "complete": True, "accepted": True, "needs_repeat": False, "stt": ["Adam ơi"], "answer": [], "ack_played": ["ack1"]}
        elif turn == 1:
            # Turn 1 nhận __clarify__ và cần repeat
            return {"turn": 1, "complete": False, "accepted": False, "needs_repeat": True, "stt": ["heard something"], "answer": [], "ack_played": ["ack2"]}
        elif turn == "1_repeat":
            # Turn 1 repeat thất bại hoàn toàn (không có STT)
            return {"turn": "1_repeat", "complete": False, "accepted": False, "needs_repeat": False, "stt": [], "answer": [], "ack_played": []}
        elif turn == "goodbye":
            return {"turn": "goodbye", "complete": True, "stt": ["tạm biệt"], "answer": [], "ack_played": ["ack3"]}
        return {"turn": turn, "complete": False, "accepted": False, "needs_repeat": False, "stt": [], "answer": [], "ack_played": []}

    monkeypatch.setattr(runner, "collect", mock_collect)

    # Chạy main với args: scene 0
    with patch("sys.argv", ["communication_live_runner.py", "0"]):
        runner.main()

    executed_turns = [c[0] for c in calls]
    assert executed_turns == ["wake", 1, "1_repeat"]
    # Goodbye KHÔNG được gọi vì repeat không có STT đã kích hoạt dừng runner
    assert "goodbye" not in executed_turns


def test_collect_with_speech_screenshot_and_logcat(monkeypatch, tmp_path):
    mock_voice = (
        "[2026-10-10 23:02:31] Heard from MQTT Audio: 'Chào em'\n"
        "[2026-10-10 23:02:31] voice_query accepted: 'chào em'\n"
        "[2026-10-10 23:02:47] 🤖 [ROBOT ANSWER]: Dạ em chào anh ạ.\n"
    )
    mock_backend = (
        "[Avatar MQTT] [seq=1] [msg_id=seg_turn_01] Published 20000 bytes audio (PUBACK ok)\n"
        "[Avatar MQTT] Pi ACK: msg_id=seg_turn_01 status=played\n"
    )
    mock_journal = (
        "2026-10-10T23:02:47+07:00 pi5 python3[1630]: [Audio Service] Sent ACK status=played message_id=seg_turn_01\n"
    )

    statuses = [
        # initial status
        {"conversation_active": True, "thinking": False, "speaking": False, "audio_queue_count": 0},
        # status during first loop: robot is speaking
        {"conversation_active": True, "thinking": False, "speaking": True, "audio_queue_count": 1},
        # subsequent statuses: robot finished speaking and ready
        {"conversation_active": True, "thinking": False, "speaking": False, "audio_queue_count": 0},
        {"conversation_active": True, "thinking": False, "speaking": False, "audio_queue_count": 0},
        {"conversation_active": True, "thinking": False, "speaking": False, "audio_queue_count": 0},
        {"conversation_active": True, "thinking": False, "speaking": False, "audio_queue_count": 0},
    ]

    monkeypatch.setattr(runner, "status", lambda: statuses.pop(0) if statuses else statuses[-1])
    monkeypatch.setattr(runner, "play", lambda mp3: None)
    monkeypatch.setattr(runner, "synthesize", lambda text, name: tmp_path / f"{name}.mp3")
    monkeypatch.setattr(runner, "appended", lambda path, offset: mock_voice if "voice" in str(path) else mock_backend)
    monkeypatch.setattr(runner, "run", lambda *args: MagicMock(stdout=mock_journal))
    monkeypatch.setattr(runner, "capture_tablet_screenshot", lambda path: True)
    monkeypatch.setattr(runner, "get_adb_cmd", lambda: None)
    monkeypatch.setattr(runner, "collect_adb_evidence", lambda: {"available": True, "device_id": "mock_tablet"})

    res = runner.collect("test_scene", 1, "Chào em", "test_clip_greeting")

    # Bằng chứng tablet có chứa ảnh chụp và log lúc đang phát
    assert "speaking_screenshot" in res["tablet_evidence"]
    assert "speaking_logcat" in res["tablet_evidence"]
    assert res["intended"] == "Chào em"
    assert res["subtitle"]["exactness"] == "unknown"
    assert res["audio_counts"]["played"] == 1


def test_windows_utf8_configuration(capsys):
    """Kiểm tra in chuỗi tiếng Việt có dấu và ký tự đặc biệt không ném UnicodeEncodeError."""
    sample_text = "🤖 [ROBOT ANSWER]: Dạ, em là Adam, trợ lý ảo Khoa Cơ khí IUH! ▌"
    print(sample_text)
    captured = capsys.readouterr()
    assert "Adam" in captured.out
    assert "IUH" in captured.out


def test_extract_and_correlate_audio_ids_filters_stale_ack():
    """Xác nhận các ACK của message_id từ turn trước bị loại trừ hoàn toàn."""
    backend_log = (
        "[Avatar MQTT] [seq=1] [msg_id=turn_02_1] Published 28000 bytes audio (PUBACK ok)\n"
        "[Avatar MQTT] Pi ACK: msg_id=turn_01_stale status=played\n"
        "[Avatar MQTT] Pi ACK: msg_id=turn_02_1 status=played\n"
    )
    journal_log = (
        "pi5 python3: Sent ACK status=played message_id=turn_01_stale\n"
        "pi5 python3: Sent ACK status=played message_id=turn_02_1\n"
    )

    corr = runner.extract_and_correlate_audio_ids(backend_log, journal_log)

    # turn_01_stale không nằm trong published của turn này nên bị lọc bỏ hoàn toàn
    assert corr["audio_ids"]["published"] == ["turn_02_1"]
    assert corr["audio_ids"]["played"] == ["turn_02_1"]
    assert "turn_01_stale" not in corr["audio_ids"]["played"]
    assert corr["message_ids"] == ["turn_02_1"]
    assert corr["audio_counts"]["played"] == 1


def test_evaluate_subtitle_pass_conditions():
    """Subtitle PASS khi có đủ 4 điều kiện: same message ID, matching text, speaking evidence, Pi played."""
    answer_text = "Dạ, em là Adam trợ lý ảo."
    correlations = {
        "message_ids": ["turn_01_1"],
        "audio_ids": {
            "published": ["turn_01_1"],
            "queued": ["turn_01_1"],
            "playing": ["turn_01_1"],
            "played": ["turn_01_1"],
            "missing": [],
            "error": [],
        },
        "audio_counts": {"played": 1, "missing": 0, "error": 0},
    }
    tablet_evidence = {
        "available": True,
        "app_in_foreground": True,
        "device_id": "tablet_01",
        "speaking_screenshot": "tablet_turn_01_speaking.png",
        "speaking_logcat": [
            '[RobotSocket] Subtitle completed: msg_id=turn_01_1 text="Dạ, em là Adam trợ lý ảo."'
        ],
    }

    sub = runner.evaluate_subtitle(answer_text, correlations, tablet_evidence)
    assert sub["exactness"] == "correct"
    assert sub["tablet_subtitle"]["message_id"] == "turn_01_1"


def test_evaluate_subtitle_incorrect_when_mismatched():
    """Subtitle đánh giá 'incorrect' khi message_id khớp và Pi played nhưng text sai lệch rõ rệt."""
    answer_text = "Ngành Cơ điện tử kết hợp cơ khí và điện tử."
    correlations = {
        "message_ids": ["turn_02_1"],
        "audio_ids": {
            "published": ["turn_02_1"],
            "played": ["turn_02_1"],
            "missing": [],
            "error": [],
        },
    }
    tablet_evidence = {
        "available": True,
        "app_in_foreground": True,
        "device_id": "tablet_01",
        "speaking_screenshot": "tablet_turn_02_speaking.png",
        "speaking_logcat": [
            '[RobotSocket] Subtitle completed: msg_id=turn_02_1 text="Dạ xin chào! Em là Adam, Trợ lý ảo Khoa Công nghệ Cơ khí IUH."'
        ],
    }

    sub = runner.evaluate_subtitle(answer_text, correlations, tablet_evidence)
    assert sub["exactness"] == "incorrect"


def test_stop_after_unresolved_clarify_repeat(monkeypatch, tmp_path):
    """Kiểm tra runner dừng ngay khi repeat vẫn nhận __clarify__ (unresolved clarify), không tiếp tục."""
    prompts = [
        {"scene": "test_admission", "turns": ["Turn 1", "Turn 2", "Turn 3", "Turn 4"]}
    ]
    monkeypatch.setattr(runner, "load_prompts", lambda *args: prompts)
    monkeypatch.setattr(runner, "RESULTS", tmp_path / "test_results.json")
    monkeypatch.setattr(runner, "synthesize", lambda text, name: tmp_path / f"{name}.mp3")
    monkeypatch.setattr(runner, "run", lambda *args: MagicMock(stdout=""))

    calls = []

    def mock_collect(scene, turn, prompt, name):
        calls.append((turn, prompt))
        if turn == "wake":
            return {"turn": "wake", "complete": True, "accepted": True, "needs_repeat": False, "stt": ["Adam ơi"], "answer": [], "ack_played": ["ack1"]}
        elif turn == 1:
            # Turn 1 nhận __clarify__ và cần repeat
            return {"turn": 1, "complete": False, "accepted": False, "needs_repeat": True, "clarify": ["__clarify__"], "stt": ["heard something"], "answer": [], "ack_played": ["ack2"]}
        elif turn == "1_repeat":
            # Turn 1 repeat vẫn nhận __clarify__ (unresolved clarify)
            return {"turn": "1_repeat", "complete": False, "accepted": False, "needs_repeat": True, "clarify": ["__clarify__"], "stt": ["heard ambiguous"], "answer": [], "ack_played": ["ack3"]}
        elif turn == 2:
            return {"turn": 2, "complete": True, "accepted": True, "stt": ["hỏi ngành"], "answer": ["trả lời"], "ack_played": ["ack4"]}
        elif turn == "goodbye":
            return {"turn": "goodbye", "complete": True, "stt": ["tạm biệt"], "answer": [], "ack_played": ["ack5"]}
        return {"turn": turn, "complete": False, "accepted": False, "needs_repeat": False, "stt": [], "answer": [], "ack_played": []}

    monkeypatch.setattr(runner, "collect", mock_collect)

    with patch("sys.argv", ["communication_live_runner.py", "0"]):
        runner.main()

    executed_turns = [c[0] for c in calls]
    # Phải dừng ngay sau 1_repeat do unresolved clarify, KHÔNG chạy turn 2 hay goodbye
    assert executed_turns == ["wake", 1, "1_repeat"]
    assert 2 not in executed_turns
    assert "goodbye" not in executed_turns


def test_collect_records_raw_stt_and_normalized_query(monkeypatch, tmp_path):
    """Kiểm tra collect ghi lại đầy đủ raw_stt và normalized_query."""
    mock_voice = (
        "[2026-10-10 23:02:31] Heard from MQTT Audio: 'Robot ơi cho hỏi ngành cơ điện tử'\n"
        "[2026-10-10 23:02:31] voice_query accepted: 'cho hỏi ngành cơ điện tử'\n"
        "[2026-10-10 23:02:47] 🤖 [ROBOT ANSWER]: Ngành cơ điện tử tuyển sinh khối A00, A01.\n"
    )
    mock_backend = (
        "[Avatar MQTT] [seq=1] [msg_id=turn_01_1] Published 30000 bytes audio (PUBACK ok)\n"
        "[Avatar MQTT] Pi ACK: msg_id=turn_01_1 status=played\n"
    )
    mock_journal = (
        "2026-10-10T23:02:47+07:00 pi5 python3: Sent ACK status=played message_id=turn_01_1\n"
    )

    monkeypatch.setattr(runner, "status", lambda: {"conversation_active": True, "thinking": False, "speaking": False, "audio_queue_count": 0})
    monkeypatch.setattr(runner, "play", lambda mp3: None)
    monkeypatch.setattr(runner, "synthesize", lambda text, name: tmp_path / f"{name}.mp3")
    monkeypatch.setattr(runner, "appended", lambda path, offset: mock_voice if "voice" in str(path) else mock_backend)
    monkeypatch.setattr(runner, "run", lambda *args: MagicMock(stdout=mock_journal))
    monkeypatch.setattr(runner, "collect_adb_evidence", lambda: {"available": True, "device_id": "mock_tablet"})

    res = runner.collect("test_scene", 1, "Cho hỏi ngành cơ điện tử", "test_clip")

    assert res["raw_stt"] == "Robot ơi cho hỏi ngành cơ điện tử"
    assert res["normalized_query"] == "cho hỏi ngành cơ điện tử"
    assert res["intended"] == "Cho hỏi ngành cơ điện tử"
    assert res["complete"] is True


def test_evaluate_subtitle_rejects_prefix_as_pass():
    """Subtitle prefix (progress/started/buffered) hoặc chỉ khớp một phần KHÔNG được đánh giá PASS (correct)."""
    answer_text = "Dạ, em là Adam, Trợ lý ảo của Khoa Công nghệ Cơ khí IUH."
    correlations = {
        "message_ids": ["turn_prefix_1"],
        "audio_ids": {
            "published": ["turn_prefix_1"],
            "played": ["turn_prefix_1"],
            "missing": [],
            "error": [],
        },
        "audio_counts": {"played": 1, "missing": 0, "error": 0},
    }
    # Logcat chỉ có Subtitle progress (prefix "Dạ, em là Adam")
    tablet_evidence = {
        "available": True,
        "app_in_foreground": True,
        "device_id": "tablet_device_01",
        "speaking_screenshot": "tablet_turn_prefix_speaking.png",
        "speaking_logcat": [
            '[RobotSocket] Subtitle progress: msg_id=turn_prefix_1 text="Dạ, em là Adam"'
        ],
    }

    sub = runner.evaluate_subtitle(answer_text, correlations, tablet_evidence)
    # Parser completed-only không nhận progress/started nên tablet_subtitle là None, exactness là unknown
    assert sub["exactness"] == "unknown"
    assert sub["tablet_subtitle"] is None


def test_evaluate_subtitle_rejects_wrong_device():
    """Ảnh chụp hoặc logcat từ thiết bị khác (ảnh sai thiết bị) KHÔNG được tính là PASS."""
    answer_text = "Dạ, em là Adam trợ lý ảo."
    correlations = {
        "message_ids": ["turn_01_1"],
        "audio_ids": {
            "published": ["turn_01_1"],
            "played": ["turn_01_1"],
            "missing": [],
            "error": [],
        },
        "audio_counts": {"played": 1, "missing": 0, "error": 0},
    }
    # Tablet device là tablet_01 nhưng ảnh speaking_device_id lại từ phone_02
    tablet_evidence = {
        "available": True,
        "app_in_foreground": True,
        "device_id": "tablet_01",
        "speaking_device_id": "phone_02",
        "speaking_screenshot": "phone_screenshot.png",
        "speaking_logcat": [
            '[RobotSocket] Subtitle completed: msg_id=turn_01_1 text="Dạ, em là Adam trợ lý ảo."'
        ],
    }

    sub = runner.evaluate_subtitle(answer_text, correlations, tablet_evidence)
    # Bằng chứng sai thiết bị -> exactness phải là unknown, không được correct
    assert sub["exactness"] == "unknown"


def test_evaluate_subtitle_rejects_background_app():
    """Ứng dụng tablet không ở foreground (app_in_foreground=False) KHÔNG được tính là PASS."""
    answer_text = "Dạ, em là Adam trợ lý ảo."
    correlations = {
        "message_ids": ["turn_01_1"],
        "audio_ids": {
            "published": ["turn_01_1"],
            "played": ["turn_01_1"],
            "missing": [],
            "error": [],
        },
        "audio_counts": {"played": 1, "missing": 0, "error": 0},
    }
    tablet_evidence = {
        "available": True,
        "app_in_foreground": False,
        "device_id": "tablet_01",
        "speaking_screenshot": "tablet_background.png",
        "speaking_logcat": [
            '[RobotSocket] Subtitle completed: msg_id=turn_01_1 text="Dạ, em là Adam trợ lý ảo."'
        ],
    }

    sub = runner.evaluate_subtitle(answer_text, correlations, tablet_evidence)
    # Không ở foreground -> exactness phải là unknown
    assert sub["exactness"] == "unknown"


def test_collect_clarify_not_delivered_when_only_stale_ack(monkeypatch, tmp_path):
    """Khi turn nhận __clarify__ có published ID nhưng journal chỉ có stale ACK từ prior turn, clarify_delivered phải là False."""
    mock_voice = (
        "[2026-10-10 23:06:32] Heard from MQTT Audio: 'nhảy Adam có chắc chắn'\n"
        "[2026-10-10 23:06:32] voice_query accepted: '__clarify__'\n"
    )
    mock_backend = (
        "[Avatar MQTT] [seq=1] [msg_id=clarify_turn_new] Published 25000 bytes audio (PUBACK ok)\n"
    )
    # Journal chỉ có ACK của message_id từ turn cũ trước đó
    mock_journal = (
        "2026-10-10T23:06:39+07:00 pi5 python3[1630]: [Audio Service] Sent ACK status=played message_id=stale_turn_old\n"
    )

    monkeypatch.setattr(runner, "status", lambda: {"conversation_active": True, "thinking": False, "speaking": False, "audio_queue_count": 0})
    monkeypatch.setattr(runner, "play", lambda mp3: None)
    monkeypatch.setattr(runner, "synthesize", lambda text, name: tmp_path / f"{name}.mp3")
    monkeypatch.setattr(runner, "appended", lambda path, offset: mock_voice if "voice" in str(path) else mock_backend)
    monkeypatch.setattr(runner, "run", lambda *args: MagicMock(stdout=mock_journal))
    monkeypatch.setattr(runner, "collect_adb_evidence", lambda: {"available": True, "device_id": "mock_tablet", "app_in_foreground": True})
    monkeypatch.setattr(runner.time, "sleep", lambda s: None)

    res = runner.collect("test_scene", 3, "Nãy Adam có chắc chắn nói...", "test_clip")

    # clarify_turn_new chưa nhận ACK played, stale_turn_old bị lọc bỏ hoàn toàn
    assert len(res["ack_played"]) == 0
    assert res["clarify_delivered"] is False
    assert res["needs_repeat"] is False
    assert res["complete"] is False


def test_evaluate_subtitle_rejects_missing_current_turn_identity():
    """Subtitle exactness phải là unknown khi không có current-turn identity (message_ids rỗng hoặc lệch ID)."""
    answer_text = "Dạ, em là Adam trợ lý ảo."
    # Case 1: message_ids rỗng (không xác định được ID của lượt này)
    correlations_empty = {
        "message_ids": [],
        "audio_ids": {"published": [], "played": ["turn_01_1"]},
    }
    tablet_evidence = {
        "available": True,
        "app_in_foreground": True,
        "device_id": "tablet_01",
        "speaking_screenshot": "tablet_speaking.png",
        "speaking_logcat": [
            '[RobotSocket] Subtitle completed: msg_id=turn_01_1 text="Dạ, em là Adam trợ lý ảo."'
        ],
    }
    sub1 = runner.evaluate_subtitle(answer_text, correlations_empty, tablet_evidence)
    assert sub1["exactness"] == "unknown"

    # Case 2: Subtitle message_id khác với turn message_ids (sai identity lượt)
    correlations_diff = {
        "message_ids": ["turn_02_1"],
        "audio_ids": {"published": ["turn_02_1"], "played": ["turn_02_1"]},
    }
    sub2 = runner.evaluate_subtitle(answer_text, correlations_diff, tablet_evidence)
    assert sub2["exactness"] == "unknown"


def test_evaluate_subtitle_rejects_missing_speaking_evidence():
    """Subtitle exactness phải là unknown khi không có bằng chứng speaking-window (không có ảnh hoặc logcat khi speaking)."""
    answer_text = "Dạ, em là Adam trợ lý ảo."
    correlations = {
        "message_ids": ["turn_01_1"],
        "audio_ids": {"published": ["turn_01_1"], "played": ["turn_01_1"]},
    }
    tablet_evidence_no_speaking = {
        "available": True,
        "app_in_foreground": True,
        "device_id": "tablet_01",
        "speaking_screenshot": None,
        "speaking_logcat": None,
        "recent_socket_logs": [
            '[RobotSocket] Subtitle completed: msg_id=turn_01_1 text="Dạ, em là Adam trợ lý ảo."'
        ],
    }
    sub = runner.evaluate_subtitle(answer_text, correlations, tablet_evidence_no_speaking)
    assert sub["exactness"] == "unknown"


def test_extract_and_correlate_audio_ids_no_fallback_without_published():
    """Khi backend_log không chứa marker Published, hàm phải trả về rỗng (fail-closed), không nhận stale ACK từ journal."""
    backend_log = "Một số log khác không có marker Published"
    journal_log = "pi5 python3: Sent ACK status=played message_id=stale_old_msg"

    corr = runner.extract_and_correlate_audio_ids(backend_log, journal_log)
    assert corr["message_ids"] == []
    assert corr["audio_ids"]["published"] == []
    assert corr["audio_ids"]["played"] == []
    assert corr["audio_counts"]["played"] == 0


def test_collect_clarify_not_delivered_without_published_marker(monkeypatch, tmp_path):
    """Khi backend log thiếu marker Published, clarify delivery không được fallback stale ACK từ journalctl."""
    mock_voice = (
        "[2026-10-10 23:06:32] Heard from MQTT Audio: 'nhảy Adam có chắc chắn'\n"
        "[2026-10-10 23:06:32] voice_query accepted: '__clarify__'\n"
    )
    # Backend log hoàn toàn không có Published marker
    mock_backend = "[Avatar MQTT] Connection opened\n"
    # Journal có ACK status=played của tin nhắn cũ
    mock_journal = (
        "2026-10-10T23:06:39+07:00 pi5 python3[1630]: [Audio Service] Sent ACK status=played message_id=stale_old\n"
    )

    monkeypatch.setattr(runner, "status", lambda: {"conversation_active": True, "thinking": False, "speaking": False, "audio_queue_count": 0})
    monkeypatch.setattr(runner, "play", lambda mp3: None)
    monkeypatch.setattr(runner, "synthesize", lambda text, name: tmp_path / f"{name}.mp3")
    monkeypatch.setattr(runner, "appended", lambda path, offset: mock_voice if "voice" in str(path) else mock_backend)
    monkeypatch.setattr(runner, "run", lambda *args: MagicMock(stdout=mock_journal))
    monkeypatch.setattr(runner, "collect_adb_evidence", lambda: {"available": True, "device_id": "mock_tablet", "app_in_foreground": True})

    res = runner.collect("test_scene", 3, "Nãy Adam có chắc chắn nói...", "test_clip")

    # Không có Published marker -> ack_played rỗng -> clarify_delivered = False
    assert len(res["ack_played"]) == 0
    assert res["clarify_delivered"] is False
    assert res["needs_repeat"] is False
    assert res["complete"] is False


def test_evaluate_stability_multi_segment_gap():
    """Kiểm tra evaluate_stability không coi là stable khi có segment đã published nhưng chưa nhận Pi ACK played."""
    voice = "[2026-10-10 23:02:47] 🤖 [ROBOT ANSWER]: Câu trả lời dài chia 2 đoạn."
    status_ready = {"thinking": False, "speaking": False, "audio_queue_count": 0}
    backend_gap = (
        "[Avatar MQTT] [seq=1] [msg_id=seg_01] Published 20000 bytes audio (PUBACK ok)\n"
        "[Avatar MQTT] Pi ACK: msg_id=seg_01 status=played\n"
        "[Avatar MQTT] [seq=2] [msg_id=seg_02] Published 22000 bytes audio (PUBACK ok)\n"
    )
    # seg_02 đã published nhưng chưa nhận ACK played -> chưa ổn định
    is_stable, answered, clarified, input_blocked = runner.evaluate_stability(voice, 1, status_ready, backend_chunk=backend_gap)
    assert is_stable is False
    assert answered is True

    # Khi cả seg_01 và seg_02 đều đã nhận ACK played -> ổn định
    backend_complete = backend_gap + "[Avatar MQTT] Pi ACK: msg_id=seg_02 status=played\n"
    is_stable_done, _, _, _ = runner.evaluate_stability(voice, 1, status_ready, backend_chunk=backend_complete)
    assert is_stable_done is True


def test_evaluate_in_session_reminder_pass(tmp_path):
    """Reminder PASS (correct) khi logcat có marker #FF007F, app ở foreground, đúng device, và face_detected=True."""
    logcat = [
        '[RobotSocket] In-session listening reminder activated (#FF007F).',
        '[RobotSocket] Subtitle updated: typing=false text="Adam vẫn đang lắng nghe bạn..."',
    ]
    tablet_evidence = {
        "available": True,
        "app_in_foreground": True,
        "device_id": "tablet_device_01",
    }
    shot_path = tmp_path / "tablet_test_reminder.png"
    shot_path.write_text("fake_png")

    reminder = runner.evaluate_in_session_reminder(
        logcat_lines=logcat,
        tablet_evidence=tablet_evidence,
        screenshot_path=shot_path,
        face_detected=True,
    )
    assert reminder["activated"] is True
    assert reminder["color"] == "#FF007F"
    assert reminder["text"] == "Adam vẫn đang lắng nghe bạn..."
    assert reminder["face_confirmed"] is True
    assert reminder["exactness"] == "correct"
    assert reminder["screenshot"] == str(shot_path)


def test_evaluate_in_session_reminder_unknown_when_no_face_confirmed():
    """Reminder phải trả về exactness 'unknown' khi không thể xác nhận người/mặt trước camera."""
    logcat = [
        '[RobotSocket] In-session listening reminder activated (#FF007F).',
    ]
    tablet_evidence = {
        "available": True,
        "app_in_foreground": True,
        "device_id": "tablet_device_01",
    }
    # face_detected=None (không xác nhận được mặt)
    reminder = runner.evaluate_in_session_reminder(
        logcat_lines=logcat,
        tablet_evidence=tablet_evidence,
        face_detected=None,
    )
    assert reminder["activated"] is True
    assert reminder["color"] == "#FF007F"
    assert reminder["face_confirmed"] is False
    assert reminder["exactness"] == "unknown"


def test_evaluate_in_session_reminder_unknown_when_wrong_device_or_background():
    """Reminder phải trả về exactness 'unknown' khi app không ở foreground hoặc sai thiết bị."""
    logcat = [
        '[RobotSocket] In-session listening reminder activated (#FF007F).',
    ]
    # Case 1: background
    tablet_evidence_bg = {
        "available": True,
        "app_in_foreground": False,
        "device_id": "tablet_device_01",
    }
    rem_bg = runner.evaluate_in_session_reminder(
        logcat_lines=logcat,
        tablet_evidence=tablet_evidence_bg,
        face_detected=True,
    )
    assert rem_bg["exactness"] == "unknown"

    # Case 2: wrong device
    tablet_evidence_wrong = {
        "available": True,
        "app_in_foreground": True,
        "device_id": "tablet_device_01",
        "wrong_device": True,
    }
    rem_wrong = runner.evaluate_in_session_reminder(
        logcat_lines=logcat,
        tablet_evidence=tablet_evidence_wrong,
        face_detected=True,
    )
    assert rem_wrong["exactness"] == "unknown"


def test_evaluate_in_session_reminder_absent_out_of_session():
    """Reminder exactness là 'absent' khi ngoài phiên và chỉ hiển thị trạng thái chờ màu cam #FFA500."""
    logcat = [
        '[RobotSocket] Subtitle reset: text="Dạ xin chào! Em là Adam, Trợ lý ảo Khoa Công nghệ Cơ khí IUH."',
    ]
    tablet_evidence = {
        "available": True,
        "app_in_foreground": True,
        "device_id": "tablet_device_01",
    }
    rem = runner.evaluate_in_session_reminder(
        logcat_lines=logcat,
        tablet_evidence=tablet_evidence,
        face_detected=True,
    )
    assert rem["activated"] is False
    assert rem["color"] is None
    assert rem["text"] is None
    assert rem["exactness"] == "absent"


def test_evaluate_subtitle_multi_segment_correct():
    """Khi câu trả lời gồm nhiều segment, evaluate_subtitle tổng hợp đúng thứ tự published IDs và trả về correct."""
    answer_text = "Cần rõ trước. Robot gồm cánh tay và điều khiển. Hãy cho Adam biết yêu cầu cụ thể."
    published_ids = ["seg_01", "seg_02", "seg_03"]
    correlations = {
        "message_ids": published_ids,
        "audio_ids": {
            "published": published_ids,
            "played": published_ids,
            "missing": [],
            "error": [],
        },
        "audio_counts": {"played": 3, "missing": 0, "error": 0},
    }
    tablet_evidence = {
        "available": True,
        "app_in_foreground": True,
        "device_id": "tablet_01",
        "speaking_screenshot": "tablet_speaking.png",
        "speaking_logcat": [
            '[RobotSocket] Subtitle completed: msg_id=seg_01 text="Cần rõ trước."',
            '[RobotSocket] Subtitle completed: msg_id=seg_02 text="Robot gồm cánh tay và điều khiển."',
            '[RobotSocket] Subtitle completed: msg_id=seg_03 text="Hãy cho Adam biết yêu cầu cụ thể."',
        ],
    }

    sub = runner.evaluate_subtitle(answer_text, correlations, tablet_evidence)
    assert sub["exactness"] == "correct"
    assert sub["tablet_subtitle"]["completed"] is True
    assert sub["tablet_subtitle"]["message_ids"] == published_ids
    assert sub["tablet_subtitle"]["text"] == answer_text


    assert len(sub["tablet_subtitle"]["segments"]) == 3


def test_evaluate_subtitle_multi_segment_missing_segment_returns_unknown():
    """Khi thiếu một hoặc nhiều segment trong logcat, exactness phải là 'unknown' thay vì 'incorrect'."""
    answer_text = "Cần rõ trước. Robot gồm cánh tay và điều khiển. Hãy cho Adam biết yêu cầu cụ thể."
    published_ids = ["seg_01", "seg_02", "seg_03"]
    correlations = {
        "message_ids": published_ids,
        "audio_ids": {
            "published": published_ids,
            "played": published_ids,
            "missing": [],
            "error": [],
        },
        "audio_counts": {"played": 3, "missing": 0, "error": 0},
    }
    # Chỉ có seg_01 và seg_02, thiếu seg_03 trong logcat
    tablet_evidence = {
        "available": True,
        "app_in_foreground": True,
        "device_id": "tablet_01",
        "speaking_screenshot": "tablet_speaking.png",
        "speaking_logcat": [
            '[RobotSocket] Subtitle completed: msg_id=seg_01 text="Cần rõ trước."',
            '[RobotSocket] Subtitle completed: msg_id=seg_02 text="Robot gồm cánh tay và điều khiển."',
        ],
    }

    sub = runner.evaluate_subtitle(answer_text, correlations, tablet_evidence)
    assert sub["exactness"] == "unknown"


def test_evaluate_subtitle_multi_segment_missing_ack_returns_unknown():
    """Khi logcat có đủ các segment nhưng một segment chưa nhận Pi ACK played, exactness phải là 'unknown'."""
    answer_text = "Cần rõ trước. Robot gồm cánh tay và điều khiển."
    published_ids = ["seg_01", "seg_02"]
    correlations = {
        "message_ids": published_ids,
        "audio_ids": {
            "published": published_ids,
            "played": ["seg_01"],  # seg_02 chưa nhận ACK played
            "missing": ["seg_02"],
            "error": [],
        },
        "audio_counts": {"played": 1, "missing": 1, "error": 0},
    }
    tablet_evidence = {
        "available": True,
        "app_in_foreground": True,
        "device_id": "tablet_01",
        "speaking_screenshot": "tablet_speaking.png",
        "speaking_logcat": [
            '[RobotSocket] Subtitle completed: msg_id=seg_01 text="Cần rõ trước."',
            '[RobotSocket] Subtitle completed: msg_id=seg_02 text="Robot gồm cánh tay và điều khiển."',
        ],
    }

    sub = runner.evaluate_subtitle(answer_text, correlations, tablet_evidence)
    assert sub["exactness"] == "unknown"


def test_evaluate_subtitle_multi_segment_missing_speaking_returns_unknown():
    """Khi logcat đủ segment và Pi đã ACK nhưng thiếu evidence trong lúc speaking (app background hoặc thiếu screenshot/log), trả về 'unknown'."""
    answer_text = "Cần rõ trước. Robot gồm cánh tay và điều khiển."
    published_ids = ["seg_01", "seg_02"]
    correlations = {
        "message_ids": published_ids,
        "audio_ids": {
            "published": published_ids,
            "played": published_ids,
            "missing": [],
            "error": [],
        },
    }
    # App ở background
    tablet_evidence = {
        "available": True,
        "app_in_foreground": False,
        "device_id": "tablet_01",
        "speaking_screenshot": "tablet_speaking.png",
        "speaking_logcat": [
            '[RobotSocket] Subtitle completed: msg_id=seg_01 text="Cần rõ trước."',
            '[RobotSocket] Subtitle completed: msg_id=seg_02 text="Robot gồm cánh tay và điều khiển."',
        ],
    }

    sub = runner.evaluate_subtitle(answer_text, correlations, tablet_evidence)
    assert sub["exactness"] == "unknown"


def test_evaluate_subtitle_multi_segment_mismatch_returns_incorrect():
    """Khi có đủ segment, đủ Pi ACK played và đủ speaking evidence nhưng nội dung tổng hợp sai lệch thật, exactness là 'incorrect'."""
    answer_text = "Cần rõ trước. Robot gồm cánh tay và điều khiển."
    published_ids = ["seg_01", "seg_02"]
    correlations = {
        "message_ids": published_ids,
        "audio_ids": {
            "published": published_ids,
            "played": published_ids,
            "missing": [],
            "error": [],
        },
    }
    tablet_evidence = {
        "available": True,
        "app_in_foreground": True,
        "device_id": "tablet_01",
        "speaking_screenshot": "tablet_speaking.png",
        "speaking_logcat": [
            '[RobotSocket] Subtitle completed: msg_id=seg_01 text="Nội dung khác hoàn toàn."',
            '[RobotSocket] Subtitle completed: msg_id=seg_02 text="Không khớp với câu trả lời."',
        ],
    }

    sub = runner.evaluate_subtitle(answer_text, correlations, tablet_evidence)
    assert sub["exactness"] == "incorrect"


def test_evaluate_subtitle_real_admission_evidence_case():
    """Kiểm chứng trường hợp thực tế từ no_denoise_ab_20261011_result.json gồm 3 segments."""
    answer_text = (
        "Cần rõ trước. Robot lắp ráp công nghiệp gồm: cơ cấu chấp hành (tay gắp, hút chân không), "
        "hệ dẫn động (servo, khí nén), cảm biến (encoder, vision), và bộ điều khiển quỹ đạo. "
        "Để chọn đúng phương án, cho Adam biết: chi tiết cần lắp, kích thước, khối lượng, và chu kỳ mỗi sản phẩm."
    )
    published_ids = [
        "seg_turn_1791706118794_1_1791706135667",
        "seg_turn_1791706118794_2_1791706138055",
        "seg_turn_1791706118794_3_1791706139333",
    ]
    correlations = {
        "message_ids": published_ids,
        "audio_ids": {
            "published": published_ids,
            "queued": published_ids,
            "playing": published_ids,
            "played": published_ids,
            "missing": [],
            "error": [],
        },
        "audio_counts": {"played": 3, "missing": 0, "error": 0},
    }
    tablet_evidence = {
        "available": True,
        "device_id": "5200488e4fd8b481",
        "app_in_foreground": True,
        "speaking_screenshot": "tablet_speaking.png",
        "recent_socket_logs": [
            '10-11 15:09:00.080 I flutter : [RobotSocket] Subtitle completed: msg_id=seg_turn_1791706118794_1_1791706135667 text="Cần rõ trước."',
            '10-11 15:09:08.500 I flutter : [RobotSocket] Subtitle completed: msg_id=seg_turn_1791706118794_2_1791706138055 text="Robot lắp ráp công nghiệp gồm: cơ cấu chấp hành (tay gắp, hút chân không), hệ dẫn động (servo, khí nén), cảm biến (encoder, vision), và bộ điều khiển quỹ đạo."',
            '10-11 15:09:17.506 I flutter : [RobotSocket] Subtitle completed: msg_id=seg_turn_1791706118794_3_1791706139333 text="Để chọn đúng phương án, cho Adam biết: chi tiết cần lắp, kích thước, khối lượng, và chu kỳ mỗi sản phẩm."',
        ],
    }

    sub = runner.evaluate_subtitle(answer_text, correlations, tablet_evidence)
    assert sub["exactness"] == "correct"
    assert sub["tablet_subtitle"]["completed"] is True
    assert sub["tablet_subtitle"]["message_ids"] == published_ids
    assert sub["tablet_subtitle"]["text"] == answer_text


def test_collect_accept_timeout_default_keeps_legacy_window():
    """Mac dinh 20s tai lap nguong cu (~buoc 19) cho caller khong truyen tham so."""
    assert runner.DEFAULT_ACCEPT_TIMEOUT == 20.0


def test_collect_accept_timeout_stops_when_no_accepted(monkeypatch, tmp_path):
    """Het accept_timeout ma chua co accepted thi ngat theo elapsed that (monotonic), khong chay du 150 vong."""
    clock = {"t": 0.0}
    monkeypatch.setattr(runner.time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(runner.time, "sleep", lambda seconds: clock.__setitem__("t", clock["t"] + 1))
    calls = {"n": 0}

    def fake_status():
        calls["n"] += 1
        return {"conversation_active": True, "thinking": False, "speaking": False, "audio_queue_count": 0}

    monkeypatch.setattr(runner, "status", fake_status)
    monkeypatch.setattr(runner, "play", lambda mp3: None)
    monkeypatch.setattr(runner, "synthesize", lambda text, name: tmp_path / f"{name}.mp3")
    monkeypatch.setattr(runner, "appended", lambda path, offset: "")
    monkeypatch.setattr(runner, "run", lambda *args: MagicMock(stdout=""))
    monkeypatch.setattr(runner, "collect_adb_evidence", lambda: {"available": False})

    res = runner.collect("test_scene", 1, "prompt", "clip", accept_timeout=5)

    assert res["accept_timeout_s"] == 5
    assert res["complete"] is False
    # 1 lan status dau + ~5 vong poll 1s; khong phai 150 vong khi STT khong den
    assert calls["n"] <= 8


def test_collect_accept_timeout_keeps_late_accepted(monkeypatch, tmp_path):
    """Accepted den sau moc 20s cu (clock gia) van duoc cho toi accept_timeout, khong ngat som thanh 0 ACK."""
    clock = {"t": 0.0}
    monkeypatch.setattr(runner.time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(runner.time, "sleep", lambda seconds: clock.__setitem__("t", clock["t"] + 1))
    late_voice = (
        "[2026-10-13 13:10:00] Heard from MQTT Audio: 'cau hoi muon'\n"
        "[2026-10-13 13:10:22] voice_query accepted: 'cau hoi muon'\n"
        "[2026-10-13 13:10:30] \U0001f916 [ROBOT ANSWER]: cau tra loi muon.\n"
    )
    late_backend = (
        "[Avatar MQTT] [seq=1] [msg_id=late_turn_01] Published 20000 bytes audio (PUBACK ok)\n"
        "[Avatar MQTT] Pi ACK: msg_id=late_turn_01 status=played\n"
    )
    mock_journal = "2026-10-13T13:10:30+07:00 pi5 python3: Sent ACK status=played message_id=late_turn_01\n"

    def fake_appended(path, offset):
        if clock["t"] < 21:
            return ""
        return late_voice if "voice" in str(path) else late_backend

    monkeypatch.setattr(runner, "status", lambda: {"conversation_active": True, "thinking": False, "speaking": False, "audio_queue_count": 0})
    monkeypatch.setattr(runner, "play", lambda mp3: None)
    monkeypatch.setattr(runner, "synthesize", lambda text, name: tmp_path / f"{name}.mp3")
    monkeypatch.setattr(runner, "appended", fake_appended)
    monkeypatch.setattr(runner, "run", lambda *args: MagicMock(stdout=mock_journal))
    monkeypatch.setattr(runner, "collect_adb_evidence", lambda: {"available": True, "device_id": "mock_tablet"})

    res = runner.collect("test_scene", 1, "cau hoi muon", "clip", accept_timeout=90)

    assert clock["t"] > 20  # vuot nguong 20s cu ma khong bi ngat som
    assert len(res["accepted"]) == 1
    assert len(res["ack_played"]) == 1
    assert res["complete"] is True


def _load_acoustic_wrapper():
    import importlib.util

    path = ROOT / "tools" / "e2e_la1_acoustic_run.py"
    spec = importlib.util.spec_from_file_location("e2e_la1_acoustic_wrapper", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_acoustic_wrapper_cli_defaults_and_validation(tmp_path):
    """Wrapper: mac dinh giu HERE/log cu; --backend-log phai ton tai, --output-dir trong workspace, timeout huu han <=150."""
    wrapper = _load_acoustic_wrapper()

    assert wrapper.SOURCE_DIR == wrapper.HERE == ROOT / "artifacts" / "e2e_la1_acoustic_20261013_1210"
    assert wrapper.ACCEPT_TIMEOUT == 90.0
    assert wrapper.parse_accept_timeout(None) == 90.0
    assert wrapper.parse_accept_timeout("30") == 30.0
    assert wrapper.parse_accept_timeout(150.0) == 150.0
    assert wrapper.resolve_output_dir(str(ROOT / "artifacts" / "e2e_la1_live_x")) == ROOT / "artifacts" / "e2e_la1_live_x"

    for bad in (0.0, -1.0, 150.5, float("inf"), float("nan"), "abc"):
        with pytest.raises(SystemExit):
            wrapper.parse_accept_timeout(bad)

    with pytest.raises(SystemExit):
        wrapper.resolve_output_dir(str(ROOT.parent))

    with pytest.raises(SystemExit):
        wrapper.resolve_backend_log(str(ROOT / "log" / "khong_ton_tai_xyz.log"))

    real_log = tmp_path / "backend.log"
    real_log.write_text("x", encoding="utf-8")
    assert wrapper.resolve_backend_log(str(real_log)) == real_log.resolve()
