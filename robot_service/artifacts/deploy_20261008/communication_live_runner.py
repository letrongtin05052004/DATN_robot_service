"""Phát kịch bản mới qua loa Pi và thu bằng chứng runtime thật."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from uuid import uuid4
from urllib.request import urlopen

from gtts import gTTS


# Thiết lập UTF-8 trên Windows console và output streams để chống UnicodeEncodeError
if sys.platform == "win32":
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if hasattr(sys.stderr, "reconfigure"):
        try:
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ROUND = os.environ.get("ADAM_LIVE_ROUND", "v2")
RESULTS = Path(os.environ.get("ADAM_LIVE_RESULTS", HERE / f"communication_{ROUND}_live_results.json"))
PI = os.environ.get("ADAM_PI", "pi5@192.168.1.121")
REMOTE = f"/tmp/adam_communication_{ROUND}"
SPEAKER = "plughw:CARD=sndrpigooglevoi,DEV=0"
BACKEND_LOG = Path(os.environ.get("ADAM_BACKEND_LOG", ROOT / "log/backend_stdout_current.log"))
VOICE_LOG = ROOT / "log/voice_listener.log"

# Cua so cho accepted truoc khi coi la fail; 20.0 tai lap nguong cu (~buoc 19) bang elapsed that.
DEFAULT_ACCEPT_TIMEOUT = 20.0


def load_prompts(round_name=None):
    r = round_name or ROUND
    path = HERE / f"communication_{r}_prompts.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return []


def run(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True, encoding="utf-8", errors="replace")


def status():
    with urlopen("http://127.0.0.1:8008/status", timeout=5) as response:
        return json.load(response)


def appended(path, offset):
    if not path.exists():
        return ""
    with path.open("rb") as stream:
        stream.seek(offset)
        return stream.read().decode("utf-8", errors="replace")


def synthesize(text, name):
    output = HERE / f"communication_{ROUND}_audio"
    output.mkdir(exist_ok=True)
    mp3 = output / f"{name}.mp3"
    if not mp3.exists():
        gTTS(text, lang="vi").save(str(mp3))
    return mp3


def play(mp3):
    wav = f"{REMOTE}/{mp3.stem}.wav"
    run("scp", "-q", str(mp3), f"{PI}:{REMOTE}/{mp3.name}")
    run("ssh", "-o", "BatchMode=yes", PI,
        f"ffmpeg -loglevel error -y -i '{REMOTE}/{mp3.name}' -af volume=0.7 -ar 16000 -ac 1 '{wav}' && aplay -q -D '{SPEAKER}' '{wav}'")


def get_adb_cmd():
    adb_env = os.environ.get("ADAM_ADB")
    if adb_env and Path(adb_env).exists():
        return adb_env
    which_adb = shutil.which("adb")
    if which_adb:
        return which_adb
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    candidate = Path(local_app_data) / "Android/Sdk/platform-tools/adb.exe"
    if candidate.exists():
        return str(candidate)
    fallback = Path("C:/Users/acer/AppData/Local/Android/Sdk/platform-tools/adb.exe")
    if fallback.exists():
        return str(fallback)
    return None


def capture_tablet_screenshot(dest_path, device_id=None):
    """Capture mới fail-closed; giữ destination cũ nếu ADB/PNG/provenance lỗi."""
    dest = Path(dest_path)
    token = uuid4().hex
    local_tmp = dest.with_name(f".{dest.name}.{token}.tmp")
    remote_tmp = f"/sdcard/tablet_screen_{token}.png"
    evidence = {"branch": "exec-out", "device": device_id, "remote_path": None,
                "capture_begin_time": time.time(), "capture_end_time": None,
                "returncodes": {}, "error": None}
    try:
        adb = get_adb_cmd()
        if not adb:
            raise RuntimeError("adb unavailable")
        prefix = [adb, "-s", str(device_id)] if device_id else [adb]
        cmd = prefix + ["exec-out", "screencap", "-p"]
        proc = subprocess.run(cmd, capture_output=True, timeout=10)
        evidence["returncodes"]["exec-out"] = proc.returncode
        if proc.returncode == 0 and len(proc.stdout) > 1000 and proc.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
            local_tmp.write_bytes(proc.stdout)
        else:
            evidence.update(branch="fallback", remote_path=remote_tmp)
            proc = subprocess.run(prefix + ["shell", "screencap", "-p", remote_tmp], capture_output=True, timeout=10)
            evidence["returncodes"]["screencap"] = proc.returncode
            if proc.returncode != 0:
                raise RuntimeError(f"screencap failed: {proc.returncode}")
            proc = subprocess.run(prefix + ["pull", remote_tmp, str(local_tmp)], capture_output=True, timeout=10)
            evidence["returncodes"]["pull"] = proc.returncode
            if proc.returncode != 0:
                raise RuntimeError(f"pull failed: {proc.returncode}")
        png = local_tmp.read_bytes()
        if len(png) <= 1000 or not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise RuntimeError("invalid PNG signature/size")
        evidence["capture_end_time"] = time.time()
        dest.with_suffix(".capture.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        local_tmp.replace(dest)
        return True
    except Exception as exc:
        evidence.update(error=str(exc), capture_end_time=time.time())
        try:
            dest.with_suffix(".capture.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        except OSError:
            pass  # Unwritable evidence destination must still return False.
        return False
    finally:
        try:
            local_tmp.unlink(missing_ok=True)
        except OSError:
            pass  # Cleanup cannot break the bool API or touch an older destination.
        if evidence["remote_path"]:
            try:
                subprocess.run(prefix + ["shell", "rm", "-f", remote_tmp], capture_output=True, timeout=5)
            except Exception:
                pass  # Only this call's UUID temp; cleanup failure never validates capture.


def collect_adb_evidence():
    adb = get_adb_cmd()
    if not adb:
        return {"available": False, "reason": "adb_not_found"}
    try:
        proc = subprocess.run([adb, "devices"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
        lines = [line.strip() for line in proc.stdout.splitlines() if line.strip() and not line.startswith("List of devices")]
        if not lines or not any("\tdevice" in line for line in lines):
            return {"available": False, "reason": "no_device_connected"}
        device_id = [l.split("\t")[0] for l in lines if "\tdevice" in l][0]

        focus_proc = subprocess.run([adb, "-s", device_id, "shell", "dumpsys", "window"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
        focus = ""
        for line in focus_proc.stdout.splitlines():
            if "mCurrentFocus" in line:
                focus = line.strip()
                break

        logcat_proc = subprocess.run([adb, "-s", device_id, "logcat", "-d", "-t", "100", "-s", "flutter:V", "RobotSocket:V"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
        socket_logs = [l.strip() for l in logcat_proc.stdout.splitlines() if "RobotSocket" in l][-50:]

        return {
            "available": True,
            "device_id": device_id,
            "current_focus": focus,
            "app_in_foreground": "com.example.apptest" in focus,
            "recent_socket_logs": socket_logs,
        }
    except Exception as exc:
        return {"available": False, "reason": str(exc)}


def extract_and_correlate_audio_ids(backend_text, journal_text):
    """Trích xuất và đối chiếu message IDs âm thanh giữa Backend và Pi 5:
    - Published IDs từ backend log
    - Queued, Playing, Played, Error IDs từ backend log và journalctl Pi
    - Tính số lượng duy nhất (unique IDs) và xác định missing packets
    - Loại trừ hoàn toàn stale ACK từ prior turn bằng cách chỉ lọc theo published IDs của turn này
    """
    pub_pattern = re.compile(r"\[msg_id=([a-zA-Z0-9_\-]+)\]\s+Published")
    published_ids = sorted(list(set(pub_pattern.findall(backend_text))))

    journal_pattern = re.compile(r"Sent ACK status=(\w+)\s+message_id=([a-zA-Z0-9_\-]+)")
    backend_ack_pattern = re.compile(r"Pi ACK:\s+msg_id=([a-zA-Z0-9_\-]+)\s+status=(\w+)")

    raw_queued_ids = set()
    raw_playing_ids = set()
    raw_played_ids = set()
    raw_error_ids = set()

    for status_str, mid in journal_pattern.findall(journal_text):
        st = status_str.lower()
        if st == "queued":
            raw_queued_ids.add(mid)
        elif st == "playing":
            raw_playing_ids.add(mid)
        elif st == "played":
            raw_played_ids.add(mid)
        elif st in ("error", "missing", "failed"):
            raw_error_ids.add(mid)

    for mid, status_str in backend_ack_pattern.findall(backend_text):
        st = status_str.lower()
        if st == "queued":
            raw_queued_ids.add(mid)
        elif st == "playing":
            raw_playing_ids.add(mid)
        elif st == "played":
            raw_played_ids.add(mid)
        elif st in ("error", "missing", "failed"):
            raw_error_ids.add(mid)

    # Loại bỏ stale ACK từ lượt trước: chỉ giữ các ACK thuộc published IDs của turn hiện tại
    published_set = set(published_ids)
    if published_set:
        queued_ids = sorted(list(raw_queued_ids & published_set))
        playing_ids = sorted(list(raw_playing_ids & published_set))
        played_ids = sorted(list(raw_played_ids & published_set))
        error_ids = sorted(list(raw_error_ids & published_set))
        all_message_ids = sorted(list(published_set))
        missing_ids = sorted(list(published_set - set(played_ids) - set(error_ids)))
    else:
        # Không có marker Published trong turn hiện tại -> fail-closed, không gán bừa stale ACK
        queued_ids = []
        playing_ids = []
        played_ids = []
        error_ids = []
        all_message_ids = []
        missing_ids = []

    return {
        "message_ids": all_message_ids,
        "audio_ids": {
            "published": published_ids,
            "queued": queued_ids,
            "playing": playing_ids,
            "played": played_ids,
            "missing": missing_ids,
            "error": error_ids,
        },
        "audio_counts": {
            "played": len(played_ids),
            "missing": len(missing_ids),
            "error": len(error_ids),
        }
    }


def evaluate_subtitle(answer_text, message_ids_or_correlations, tablet_evidence=None):
    """Đánh giá phụ đề dựa trên câu trả lời phát ra và bằng chứng tablet.
    Theo quy tắc kiểm thử:
    Subtitle PASS (exactness == 'correct') yêu cầu:
    1. Same message IDs: Toàn bộ segment theo published IDs của audio turn đều có log Subtitle completed từ tablet
    2. Matching text: Nội dung phụ đề sau khi tổng hợp theo thứ tự published IDs khớp hoàn toàn với answer_text (completed-only, không chấp nhận prefix)
    3. Speaking-window evidence: Có ảnh chụp tablet và/hoặc logcat trong cửa sổ phát (speaking), app ở foreground và đúng thiết bị
    4. Pi played: Toàn bộ audio packet theo published IDs đã nhận ACK played từ Pi
    Nếu thiếu segment, thiếu ACK hoặc thiếu speaking evidence: 'unknown'.
    Nếu có đủ điều kiện trên nhưng xung đột rõ rệt giữa text hiển thị và answer (mismatch thật): 'incorrect'.
    Nếu không có câu trả lời và không có message_id: 'not_applicable'.
    """
    if isinstance(message_ids_or_correlations, dict):
        correlations = message_ids_or_correlations
        message_ids = correlations.get("message_ids", [])
        published_ids = correlations.get("audio_ids", {}).get("published") or message_ids
        played_ids = set(correlations.get("audio_ids", {}).get("played", []))
    else:
        message_ids = list(message_ids_or_correlations or [])
        published_ids = message_ids
        played_ids = set(message_ids)

    if not answer_text and not message_ids:
        return {
            "text": "",
            "message_ids": [],
            "exactness": "not_applicable",
            "tablet_subtitle": None,
        }

    # Completed-only subtitle parser: chỉ trích xuất Subtitle completed theo msg_id, không đọc progress/started
    completed_pattern = re.compile(
        r"\[RobotSocket\] Subtitle completed:\s+msg_id=([a-zA-Z0-9_\-]+).*?text=\"([^\"]+)\""
    )

    completed_by_id = {}
    last_unmatched_sub = None
    if tablet_evidence and isinstance(tablet_evidence, dict):
        logs_to_check = []
        logs_to_check.extend(tablet_evidence.get("speaking_logcat") or [])
        logs_to_check.extend(tablet_evidence.get("recent_socket_logs") or [])

        for line in logs_to_check:
            m = completed_pattern.search(line)
            if m:
                mid = m.group(1).strip()
                item = {
                    "message_id": mid,
                    "text": m.group(2).strip(),
                    "completed": True,
                    "source_line": line,
                }
                completed_by_id[mid] = item
                last_unmatched_sub = item

    # Ràng buộc foreground và thiết bị xác thực (device-bound), không nhận ảnh sai thiết bị
    is_foreground = bool(
        tablet_evidence
        and tablet_evidence.get("app_in_foreground") is True
    )
    evidence_device_id = tablet_evidence.get("device_id") if tablet_evidence else None
    speaking_device_id = tablet_evidence.get("speaking_device_id") if tablet_evidence else None
    has_valid_device = bool(
        tablet_evidence
        and tablet_evidence.get("available")
        and evidence_device_id
        and not tablet_evidence.get("wrong_device")
        and (not speaking_device_id or evidence_device_id == speaking_device_id)
    )

    has_speaking_evidence = bool(
        tablet_evidence
        and tablet_evidence.get("available")
        and is_foreground
        and has_valid_device
        and (tablet_evidence.get("speaking_screenshot") or tablet_evidence.get("speaking_logcat"))
    )

    target_pids = [pid for pid in (published_ids or message_ids) if pid]
    matched_pids = [pid for pid in target_pids if pid in completed_by_id]
    has_all_segments = bool(target_pids and len(matched_pids) == len(target_pids))
    all_pi_played = bool(target_pids and all(pid in played_ids for pid in target_pids))

    tablet_sub = None
    combined_sub_text = ""
    if has_all_segments:
        segment_texts = [completed_by_id[pid]["text"].strip() for pid in target_pids]
        combined_sub_text = " ".join(segment_texts)
        if len(target_pids) == 1:
            pid = target_pids[0]
            tablet_sub = {
                "message_id": pid,
                "text": combined_sub_text,
                "completed": True,
                "source_line": completed_by_id[pid]["source_line"],
            }
        else:
            tablet_sub = {
                "message_id": target_pids[-1],
                "message_ids": target_pids,
                "text": combined_sub_text,
                "completed": True,
                "source_line": completed_by_id[target_pids[-1]]["source_line"],
                "segments": [completed_by_id[pid] for pid in target_pids],
            }
    elif matched_pids:
        partial_texts = [completed_by_id[pid]["text"].strip() for pid in matched_pids]
        combined_sub_text = " ".join(partial_texts)
        if len(matched_pids) == 1:
            pid = matched_pids[0]
            tablet_sub = {
                "message_id": pid,
                "text": combined_sub_text,
                "completed": True,
                "source_line": completed_by_id[pid]["source_line"],
            }
        else:
            tablet_sub = {
                "message_id": matched_pids[-1],
                "message_ids": matched_pids,
                "text": combined_sub_text,
                "completed": True,
                "source_line": completed_by_id[matched_pids[-1]]["source_line"],
                "segments": [completed_by_id[pid] for pid in matched_pids],
            }
    elif last_unmatched_sub:
        tablet_sub = last_unmatched_sub

    norm_ans = re.sub(r"\s+", " ", (answer_text or "").strip().lower())
    exactness = "unknown"

    if has_all_segments and all_pi_played and has_speaking_evidence:
        norm_sub = re.sub(r"\s+", " ", combined_sub_text.strip().lower())
        exact_match = bool(norm_sub and norm_ans and norm_sub == norm_ans)
        if exact_match:
            exactness = "correct"
        else:
            exactness = "incorrect"
    else:
        # Thiếu segment, thiếu ACK (Pi played), hoặc thiếu speaking evidence -> unknown
        exactness = "unknown"

    return {
        "text": answer_text.strip() if answer_text else "",
        "message_ids": message_ids,
        "exactness": exactness,
        "tablet_subtitle": tablet_sub,
    }


REMINDER_COLOR_PINK = "#FF007F"
WAITING_COLOR_ORANGE = "#FFA500"
DEFAULT_REMINDER_TEXT = "Adam vẫn đang lắng nghe bạn..."
DEFAULT_WAITING_TEXT = "Dạ xin chào! Em là Adam, Trợ lý ảo Khoa Công nghệ Cơ khí IUH."


def evaluate_in_session_reminder(logcat_lines=None, tablet_evidence=None, screenshot_path=None, face_detected=None):
    """Phân tích mốc timer, text và màu sắc (#FF007F) của lời nhắc lắng nghe trong phiên.
    - Tìm marker '[RobotSocket] In-session listening reminder activated (#FF007F).'
    - Phân tích màu sắc và nội dung phụ đề.
    - Ràng buộc foreground, thiết bị hợp lệ.
    - Nếu không xác nhận được khuôn mặt/người trước camera (face_detected is None/False), exactness/status là 'unknown'.
    """
    all_logs = []
    if isinstance(logcat_lines, list):
        all_logs.extend(logcat_lines)
    if isinstance(tablet_evidence, dict):
        all_logs.extend(tablet_evidence.get("recent_socket_logs") or [])
        all_logs.extend(tablet_evidence.get("speaking_logcat") or [])
        if tablet_evidence.get("reminder_logcat"):
            all_logs.extend(tablet_evidence.get("reminder_logcat"))

    reminder_pattern = re.compile(r"In-session listening reminder activated\s*\((#FF007F)\)", re.IGNORECASE)
    matched_reminder_lines = [l for l in all_logs if reminder_pattern.search(l)]
    activated = bool(matched_reminder_lines)

    is_foreground = True
    has_valid_device = True
    if tablet_evidence and isinstance(tablet_evidence, dict):
        if tablet_evidence.get("available"):
            is_foreground = tablet_evidence.get("app_in_foreground", True)
            ev_dev = tablet_evidence.get("device_id")
            rem_dev = tablet_evidence.get("reminder_device_id")
            if tablet_evidence.get("wrong_device") or (rem_dev and ev_dev and rem_dev != ev_dev):
                has_valid_device = False

    face_confirmed = bool(face_detected is True)

    color = REMINDER_COLOR_PINK if activated else None
    text = DEFAULT_REMINDER_TEXT if activated else None

    if activated and has_valid_device and is_foreground and face_confirmed:
        exactness = "correct"
    elif activated and (not face_confirmed or not has_valid_device or not is_foreground):
        exactness = "unknown"
    else:
        exactness = "absent"

    return {
        "activated": activated,
        "color": color,
        "text": text,
        "screenshot": str(screenshot_path) if screenshot_path and Path(screenshot_path).exists() else None,
        "face_confirmed": face_confirmed,
        "exactness": exactness,
        "matched_lines": matched_reminder_lines,
    }


def evaluate_stability(voice_chunk, turn, status_dict, backend_chunk=""):
    """Đánh giá điều kiện ổn định của robot sau một lượt phát."""
    answered = "[ROBOT ANSWER]:" in voice_chunk or (turn == "wake" and "voice_query accepted: '__greeting__'" in voice_chunk)
    clarified = "voice_query accepted: '__clarify__'" in voice_chunk
    input_blocked = "[LANGUAGE GUARD][INPUT] blocked" in voice_chunk
    ready = not status_dict.get("thinking") and not status_dict.get("speaking") and not status_dict.get("audio_queue_count")

    # Kiểm tra gap của multi-segment: nếu backend đã published audio mà chưa nhận đủ ACK played
    if backend_chunk:
        pub_ids = set(re.findall(r"\[msg_id=([a-zA-Z0-9_\-]+)\]\s+Published", backend_chunk))
        played_ids = set(re.findall(r"Pi ACK:\s+msg_id=([a-zA-Z0-9_\-]+)\s+status=played", backend_chunk))
        if pub_ids and not pub_ids.issubset(played_ids):
            ready = False

    terminal_event = answered or clarified or input_blocked
    return bool(terminal_event and ready), answered, clarified, input_blocked


def collect(scene, turn, prompt, name, measure_reminder=None, accept_timeout=DEFAULT_ACCEPT_TIMEOUT):
    initial = status()
    backend_offset = BACKEND_LOG.stat().st_size if BACKEND_LOG.exists() else 0
    voice_offset = VOICE_LOG.stat().st_size if VOICE_LOG.exists() else 0
    started = datetime.now().astimezone().isoformat()
    journal_since = int(time.time()) - 1
    play(synthesize(prompt, name))
    stable = 0
    last_answered = False
    last_clarified = False
    last_input_blocked = False
    current = initial
    speaking_captured = None

    # Poll interval giu 1s nhu cu; monotonic chi dung cho early break khi chua accepted.
    accept_deadline = time.monotonic() + float(accept_timeout)
    for _ in range(150):
        time.sleep(1)
        backend = appended(BACKEND_LOG, backend_offset)
        voice = appended(VOICE_LOG, voice_offset)
        current = status()

        # Bắt ảnh tablet và logcat đúng lúc robot đang phát âm thanh/phụ đề (speaking=True)
        if current.get("speaking") and not speaking_captured:
            shot_file = HERE / f"tablet_{scene}_{turn}_speaking.png"
            shot_device_id = None
            adb = get_adb_cmd()
            if adb:
                try:
                    dev_proc = subprocess.run([adb, "devices"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
                    dev_lines = [line.strip() for line in dev_proc.stdout.splitlines() if line.strip() and not line.startswith("List of devices")]
                    dev_matches = [l.split("\t")[0] for l in dev_lines if "\tdevice" in l]
                    if dev_matches:
                        shot_device_id = dev_matches[0]
                except Exception:
                    pass
            try:
                shot_ok = capture_tablet_screenshot(shot_file, device_id=shot_device_id)
            except TypeError:
                shot_ok = capture_tablet_screenshot(shot_file)
            shot_logcat = []
            if adb and shot_device_id:
                try:
                    lp = subprocess.run(
                        [adb, "-s", shot_device_id, "logcat", "-d", "-t", "50", "-s", "flutter:V", "RobotSocket:V"],
                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5
                    )
                    shot_logcat = [l.strip() for l in lp.stdout.splitlines() if l.strip()][-15:]
                except Exception:
                    pass
            speaking_captured = {
                "screenshot": str(shot_file) if shot_ok else None,
                "logcat": shot_logcat,
                "device_id": shot_device_id,
            }

        is_stable, last_answered, last_clarified, last_input_blocked = evaluate_stability(voice, turn, current, backend)
        stable = stable + 1 if is_stable else 0
        if stable >= 4:
            break
        if ("voice_query accepted:" not in voice and not last_input_blocked
                and time.monotonic() >= accept_deadline):
            break

    try:
        journal = run("ssh", "-o", "BatchMode=yes", PI,
            f"journalctl -u audio-service --since '@{journal_since}' --no-pager -o short-iso").stdout
    except Exception as err:
        journal = f"[SSH Error]: {err}"

    backend = appended(BACKEND_LOG, backend_offset)
    voice = appended(VOICE_LOG, voice_offset)

    stt_lines = [line for line in voice.splitlines() if "Heard from MQTT Audio:" in line]
    accepted_lines = [line for line in voice.splitlines() if "voice_query accepted:" in line]
    answer_lines = [line for line in voice.splitlines() if "[ROBOT ANSWER]:" in line]
    clarify_lines = [line for line in voice.splitlines() if "voice_query accepted: '__clarify__'" in line]
    input_guard_lines = [line for line in voice.splitlines() if "[LANGUAGE GUARD][INPUT] blocked" in line]
    raw_ack_played_lines = [line for line in journal.splitlines() if "Sent ACK status=played" in line]

    raw_stt = ""
    for line in stt_lines:
        m = re.search(r"Heard from MQTT Audio:\s*'(.*)'", line)
        if m:
            raw_stt = m.group(1).strip()
            break
    if not raw_stt and stt_lines:
        raw_stt = stt_lines[0]

    normalized_query = ""
    for line in accepted_lines:
        m = re.search(r"voice_query accepted:\s*'(.*)'", line)
        if m:
            normalized_query = m.group(1).strip()
            break
    if not normalized_query and accepted_lines:
        normalized_query = accepted_lines[0]

    tablet_evidence = collect_adb_evidence()
    if speaking_captured:
        tablet_evidence["speaking_screenshot"] = speaking_captured.get("screenshot")
        tablet_evidence["speaking_logcat"] = speaking_captured.get("logcat")
        tablet_evidence["speaking_device_id"] = speaking_captured.get("device_id")

    answer_text = ""
    for line in answer_lines:
        if "[ROBOT ANSWER]:" in line:
            answer_text = line.split("[ROBOT ANSWER]:", 1)[1].strip()
            break
    if not answer_text and clarify_lines:
        answer_text = "__clarify__"

    correlations = extract_and_correlate_audio_ids(backend, journal)

    # Lọc ACK played lines: loại bỏ hoàn toàn stale ACK từ prior turn
    # Không fallback raw_ack_played_lines khi thiếu published IDs (fail-closed)
    if correlations["audio_ids"]["published"]:
        pub_set = set(correlations["audio_ids"]["published"])
        ack_played_lines = [
            line for line in raw_ack_played_lines
            if any(f"message_id={pid}" in line for pid in pub_set)
        ]
    else:
        ack_played_lines = []

    clarify_delivered = bool(clarify_lines and ack_played_lines)
    needs_repeat = bool(clarify_lines and clarify_delivered)

    subtitle_info = evaluate_subtitle(answer_text, correlations, tablet_evidence)
    session_events = [line for line in (voice + "\n" + backend).splitlines() if "[Session]" in line]
    backend_events = [line for line in backend.splitlines() if any(marker in line for marker in
                       ("[Scope Guard]", "[LLM Router]", "[Output Guard]", "[Session]", "[Avatar MQTT]"))]

    # Phân biệt answer và clarify: clarify không phải answer nội dung, không coi là complete.
    is_complete = bool(
        last_answered
        and not last_input_blocked
        and stable >= 4
        and accepted_lines
        and ack_played_lines
    )

    # Đo mốc 8s nhắc nhở lắng nghe trong phiên (In-session Listening Reminder)
    reminder_info = None
    should_measure_reminder = (os.environ.get("ADAM_MEASURE_REMINDER") == "1") if measure_reminder is None else bool(measure_reminder)
    if should_measure_reminder and is_complete and current.get("conversation_active") and str(turn) not in ("wake", "goodbye"):
        wait_s = float(os.environ.get("ADAM_REMINDER_WAIT_SECONDS", "8.5"))
        time.sleep(wait_s)
        rem_shot_file = HERE / f"tablet_{scene}_{turn}_reminder.png"
        adb = get_adb_cmd()
        rem_device_id = None
        rem_logcat = []
        if adb:
            try:
                dev_proc = subprocess.run([adb, "devices"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
                dev_lines = [l.strip() for l in dev_proc.stdout.splitlines() if l.strip() and not l.startswith("List of devices")]
                dev_matches = [l.split("\t")[0] for l in dev_lines if "\tdevice" in l]
                if dev_matches:
                    rem_device_id = dev_matches[0]
                    lp = subprocess.run(
                        [adb, "-s", rem_device_id, "logcat", "-d", "-t", "50", "-s", "flutter:V", "RobotSocket:V"],
                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5
                    )
                    rem_logcat = [l.strip() for l in lp.stdout.splitlines() if l.strip()][-20:]
            except Exception:
                pass
        try:
            rem_shot_ok = capture_tablet_screenshot(rem_shot_file, device_id=rem_device_id)
        except Exception:
            rem_shot_ok = False
        tablet_evidence["reminder_screenshot"] = str(rem_shot_file) if (rem_shot_ok and rem_shot_file.exists()) else None
        tablet_evidence["reminder_logcat"] = rem_logcat
        tablet_evidence["reminder_device_id"] = rem_device_id
        face_det = current.get("face_detected") if isinstance(current, dict) else None
        reminder_info = evaluate_in_session_reminder(rem_logcat, tablet_evidence, screenshot_path=rem_shot_file if rem_shot_ok else None, face_detected=face_det)
    else:
        face_det = current.get("face_detected") if isinstance(current, dict) else None
        reminder_info = evaluate_in_session_reminder([], tablet_evidence, face_detected=face_det)

    return {
        "scene": scene,
        "turn": turn,
        "intended": prompt,
        "raw_stt": raw_stt,
        "normalized_query": normalized_query,
        "prompt": prompt,
        "started": started,
        "gain": 0.7,
        "clip": name,
        "session": {
            "initial_active": initial.get("conversation_active"),
            "final_active": current.get("conversation_active"),
            "events": session_events,
        },
        "initial_active": initial.get("conversation_active"),
        "stt": stt_lines,
        "accepted": accepted_lines,
        "clarify": clarify_lines,
        "clarify_delivered": clarify_delivered,
        "needs_repeat": needs_repeat,
        "answer": answer_lines,
        "answer_text": answer_text,
        "subtitle": subtitle_info,
        "reminder": reminder_info,
        "message_ids": correlations["message_ids"],
        "audio_ids": correlations["audio_ids"],
        "audio_counts": correlations["audio_counts"],
        "input_guard": input_guard_lines,
        "ack_played": ack_played_lines,
        "backend_events": backend_events,
        "tablet_evidence": tablet_evidence,
        "final_status": current,
        "accept_timeout_s": float(accept_timeout),
        "complete": is_complete,
    }


def main():
    parser = argparse.ArgumentParser()
    prompts = load_prompts()
    choices = range(len(prompts)) if prompts else [0]
    parser.add_argument("scene", type=int, choices=choices)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    assert prompts and all(len(scene["turns"]) >= 4 for scene in prompts)
    if args.dry_run:
        print(prompts[args.scene]["scene"], len(prompts[args.scene]["turns"]))
        return
    run("ssh", "-o", "BatchMode=yes", PI, f"mkdir -p '{REMOTE}'")
    scene = prompts[args.scene]
    clips = [synthesize(prompt, f"{scene['scene']}_{index}") for index, prompt in enumerate(scene["turns"], 1)]
    goodbye = synthesize("Tạm biệt Adam, cảm ơn em.", f"{scene['scene']}_goodbye")
    prior = json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else []
    wake = collect(scene["scene"], "wake", "Adam ơi", f"{scene['scene']}_wake_only")
    prior.append(wake)
    RESULTS.write_text(json.dumps(prior, ensure_ascii=False, indent=2), encoding="utf-8")
    if not wake["complete"]:
        raise RuntimeError("Wake riêng không hoàn tất; dừng để tránh kết luận sai")
    for index, (prompt, wav) in enumerate(zip(scene["turns"], clips), 1):
        result = collect(scene["scene"], index, prompt, wav.stem)
        prior.append(result)
        RESULTS.write_text(json.dumps(prior, ensure_ascii=False, indent=2), encoding="utf-8")
        print(scene["scene"], index, result.get("complete"), len(result.get("stt", [])), len(result.get("answer", [])), len(result.get("ack_played", [])), flush=True)
        if result.get("clarify") and not result.get("needs_repeat"):
            print(f"[{scene['scene']}] Turn {index} nhận __clarify__ nhưng không được phát/delivered; dừng runner.", flush=True)
            return
        if not result.get("accepted"):
            if not result.get("needs_repeat"):
                print(f"[{scene['scene']}] Turn {index} không được accepted và không có clarify; dừng runner.", flush=True)
                return
        # Nhắc lại trước timeout nếu lượt này nhận __clarify__ và đã phát (ngân sách repeat tối đa 1 lượt)
        if result.get("needs_repeat"):
            print(f"[{scene['scene']}] Turn {index} nhận __clarify__; nhắc lại trước timeout (budget 1)...", flush=True)
            time.sleep(2)
            repeat_clip = synthesize(prompt, f"{wav.stem}_repeat")
            repeat_result = collect(scene["scene"], f"{index}_repeat", prompt, repeat_clip.stem)
            prior.append(repeat_result)
            RESULTS.write_text(json.dumps(prior, ensure_ascii=False, indent=2), encoding="utf-8")
            print(scene["scene"], f"{index}_repeat", repeat_result.get("complete"), len(repeat_result.get("stt", [])), len(repeat_result.get("answer", [])), len(repeat_result.get("ack_played", [])), flush=True)
            if not repeat_result.get("stt"):
                print(f"[{scene['scene']}] Repeat cho turn {index} không nhận được STT; dừng runner ngay để tránh trôi dạt phiên.", flush=True)
                return
            if not repeat_result.get("accepted"):
                print(f"[{scene['scene']}] Repeat cho turn {index} không được accepted; dừng runner.", flush=True)
                return
            if repeat_result.get("needs_repeat") or repeat_result.get("clarify") or not repeat_result.get("complete"):
                print(f"[{scene['scene']}] Repeat cho turn {index} vẫn chưa giải quyết (unresolved __clarify__); dừng runner theo quy tắc an toàn.", flush=True)
                return
    farewell = collect(scene["scene"], "goodbye", "Tạm biệt Adam, cảm ơn em.", goodbye.stem)
    prior.append(farewell)
    RESULTS.write_text(json.dumps(prior, ensure_ascii=False, indent=2), encoding="utf-8")
    print(scene["scene"], "goodbye", farewell["complete"], flush=True)


if __name__ == "__main__":
    main()
