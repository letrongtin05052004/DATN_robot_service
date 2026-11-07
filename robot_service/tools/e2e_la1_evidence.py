#!/usr/bin/env python3
"""Offline read-only parser cho E2E LA1 voice/backend logs.

Chỉ là trích xuất bằng chứng lịch sử (historical). Không tự kết luận E2E PASS,
không đại diện người nói thật, không sửa runtime/network/config/app.
Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

SCHEMA = "e2e_la1_evidence/v1"
HISTORICAL_NOTE = (
    "Bằng chứng log lịch sử, KHÔNG phải verdict E2E PASS và không phải người nói thật. "
    "Chỉ dùng để đối chiếu session/turn/ACK, không dùng làm acceptance."
)
UNKNOWN_TS = "unknown"
DEFAULT_MAX_BYTES = 32 * 1024 * 1024
ALLOWED_SUFFIXES = {".log", ".jsonl"}
ALLOWED_DIRS = ("log", "artifacts")

TS_RE = re.compile(r"^\[(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})\]\s*")
RECEIVED_RE = re.compile(r"Received (\d+) bytes of audio via MQTT")
TURN_RE = re.compile(
    r"\[TURN EVIDENCE\]\s+session_id=(\S+)\s+turn_id=(\S+)\s+raw_stt='(.*?)'\s+"
    r"alternatives=\[.*?\]\s+confidence=([\d.]+)\s+normalized='(.*?)'\s+reason='(.*?)'"
    r"(?:\s+needs_clarification=(\w+))?"
)
ANSWER_RE = re.compile(
    r"\[ANSWER EVIDENCE\]\s+session_id=(\S+)\s+turn_id=(\S+)\s+raw_stt='(.*?)'\s+"
    r"alternatives=\[.*?\]\s+confidence=([\d.]+)\s+normalized='(.*?)'\s+reason='(.*?)'"
    r"\s+needs_clarification=(\w+)\s+answer_len=(\d+)"
)
ROBOT_ANSWER_RE = re.compile(r"\[ROBOT ANSWER\]:\s*(.*)$")
ACCEPTED_RE = re.compile(r"voice_query accepted:\s*'(.*)'\s*$")
REJECTED_RE = re.compile(r"voice_query rejected \(busy/pending\):\s*'(.*)'\s*$")
GUARD_RE = re.compile(r"\[Output Guard\]\s+provider=(\S+);\s*passed=(\w+)(?:;\s*(.*))?$")
PUBLISHED_RE = re.compile(r"\[seq=(\d+)\]\s+\[msg_id=([^\]]+)\]\s+Published\s+(\d+) bytes")
ACK_RE = re.compile(r"Pi ACK:\s*msg_id=(\S+)\s+status=(\w+)")
PLAYED_RE = re.compile(r"Toàn bộ (\d+) segment trong turn đã phát thành công \(played\)")


def parse_ts(value: str):
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return None


def validate_log_path(raw: str, root: Path) -> Path:
    """Chặn path ngoài log/artifacts hoặc đuôi lạ (trust boundary)."""
    p = Path(raw)
    ap = (p if p.is_absolute() else (Path.cwd() / p)).resolve()
    if ap.suffix.lower() not in ALLOWED_SUFFIXES:
        raise ValueError(f"chỉ nhận .log/.jsonl, bị từ chối: {raw}")
    allowed = [root / d for d in ALLOWED_DIRS]
    if not any(a == ap or a in ap.parents for a in allowed):
        raise ValueError(f"ngoài {ALLOWED_DIRS} trong workspace, bị từ chối: {ap}")
    if not ap.is_file():
        raise ValueError(f"không phải file: {ap}")
    return ap


def iter_log_lines(path: Path, max_bytes: int, stats: dict):
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            stats["bytes_read"] += len(line.encode("utf-8", "replace"))
            if stats["bytes_read"] > max_bytes:
                stats["truncated"] = True
                return
            yield line


def parse_voice_lines(lines) -> dict:
    out = {"received": [], "turns": [], "answers": [], "robot_answers": [],
           "accepted": [], "rejected": []}
    for raw_line in lines:
        line = raw_line.rstrip("\n").rstrip("\r")
        m = TS_RE.match(line)
        ts = m.group(1) if m else UNKNOWN_TS
        if (r := RECEIVED_RE.search(line)):
            out["received"].append({"timestamp": ts, "bytes": int(r.group(1))})
        if (t := TURN_RE.search(line)):
            out["turns"].append({
                "timestamp": ts, "session_id": t.group(1), "turn_id": t.group(2),
                "raw_stt": t.group(3), "confidence": float(t.group(4)),
                "normalized": t.group(5), "reason": t.group(6),
                "needs_clarification": t.group(7),
            })
        elif (a := ANSWER_RE.search(line)):
            out["answers"].append({
                "timestamp": ts, "session_id": a.group(1), "turn_id": a.group(2),
                "raw_stt": a.group(3), "confidence": float(a.group(4)),
                "normalized": a.group(5), "answer_len": int(a.group(8)),
            })
        if (ra := ROBOT_ANSWER_RE.search(line)):
            out["robot_answers"].append({"timestamp": ts, "text": ra.group(1).strip()})
        if (rj := REJECTED_RE.search(line)):
            out["rejected"].append({"timestamp": ts, "text": rj.group(1)})
        elif (ac := ACCEPTED_RE.search(line)):
            out["accepted"].append({"timestamp": ts, "text": ac.group(1)})
    return out


def parse_backend_lines(lines) -> dict:
    out = {"guard": [], "published": [], "ack": [], "playback_complete": []}
    for raw_line in lines:
        line = raw_line.rstrip("\n").rstrip("\r")
        m = TS_RE.match(line)
        ts = m.group(1) if m else UNKNOWN_TS
        if (g := GUARD_RE.search(line)):
            out["guard"].append({
                "timestamp": ts, "provider": g.group(1), "passed": g.group(2) == "True",
                "detail": (g.group(3) or "").strip(),
            })
        if (pb := PUBLISHED_RE.search(line)):
            out["published"].append({
                "timestamp": ts, "seq": int(pb.group(1)), "msg_id": pb.group(2),
                "bytes": int(pb.group(3)),
            })
        if (ack := ACK_RE.search(line)):
            out["ack"].append({"timestamp": ts, "msg_id": ack.group(1), "status": ack.group(2)})
        if (pl := PLAYED_RE.search(line)):
            out["playback_complete"].append({"timestamp": ts, "segments": int(pl.group(1))})
    return out


def build_tail_split(turns: list, rejected: list, window_seconds: float) -> dict:
    events = []
    for rej in rejected:
        rts = parse_ts(rej["timestamp"])
        owner = None
        for turn in turns:
            tts = parse_ts(turn["timestamp"])
            if rts and tts and tts <= rts:
                owner = (turn, tts, rts)
        gap = None
        turn_id = None
        if owner:
            gap = round((owner[2] - owner[1]).total_seconds(), 3)
            turn_id = owner[0]["turn_id"]
        events.append({"text": rej["text"], "timestamp": rej["timestamp"],
                       "turn_id": turn_id, "gap_seconds": gap})
    detected = any(e["gap_seconds"] is not None and e["gap_seconds"] <= window_seconds
                   for e in events)
    return {"detected": detected, "window_seconds": window_seconds, "events": events}


def build_document(voice: dict, backend: dict, sources: dict, window_seconds: float) -> dict:
    return {
        "schema": SCHEMA,
        "note": HISTORICAL_NOTE,
        "evidence_kind": "historical_log_parse",
        "claims_e2e_pass": False,
        "verdict": None,
        "sources": sources,
        "voice": {**voice, "tail_split": build_tail_split(voice["turns"], voice["rejected"], window_seconds)},
        "backend": backend,
    }


def run_self_check() -> None:
    root = Path(__file__).resolve().parent.parent
    # main turn 10:27:17, đuôi "và vì sao" bị busy/pending lúc 10:27:20 => cách 3s
    sample = [
        "[2026-10-13 10:27:17] Received 484396 bytes of audio via MQTT. Recognizing speech...",
        "Received 42 bytes of audio via MQTT. Recognizing speech...",  # thiếu timestamp
        "[2026-10-13 10:27:17] \U0001F4CB [TURN EVIDENCE] session_id=session_x turn_id=turn_main "
        "raw_stt='main question' alternatives=[{'transcript': 'main question', 'confidence': 0.945}] "
        "confidence=0.945 normalized='main question' reason='clean_transcript' needs_clarification=False",
        "[2026-10-13 10:27:20] STT result: transcript='và vì sao' confidence=0.94535118",
        "[2026-10-13 10:27:20] voice_query rejected (busy/pending): 'và vì sao'",
        "[2026-10-13 10:27:21] \U0001F4AC [ANSWER EVIDENCE] session_id=session_x turn_id=turn_main "
        "raw_stt='main question' alternatives=[{'transcript': 'main question', 'confidence': 0.945}] "
        "confidence=0.945 normalized='main question' reason='clean_transcript' "
        "needs_clarification=False answer_len=246",
        "[2026-10-13 10:27:21] \U0001F916 [ROBOT ANSWER]: trả lời chính",
        "[2026-10-13 10:27:22] voice_query accepted: 'câu kế'"
    ]
    voice = parse_voice_lines(iter(sample))
    assert len(voice["turns"]) == 1
    assert voice["turns"][0]["turn_id"] == "turn_main"
    assert voice["received"][0]["bytes"] == 484396
    assert voice["received"][1]["timestamp"] == UNKNOWN_TS  # giữ nguyên unknown
    assert len(voice["answers"]) == 1 and voice["answers"][0]["answer_len"] == 246
    assert len(voice["rejected"]) == 1 and voice["accepted"][0]["text"] == "câu kế"

    tail = build_tail_split(voice["turns"], voice["rejected"], 10.0)
    assert tail["detected"] is True
    assert tail["events"][0]["gap_seconds"] == 3.0
    assert tail["events"][0]["turn_id"] == "turn_main"

    sample_backend = [
        "[Knowledge Route] mode=domain_synthesis; internal_context_sent=false; sources_cleared=true",
        "[Output Guard] provider=deepseek; passed=False; unsupported_institutional_claim:unsupported_sentence:Ba ngành IUH xác minh:",
        "[Avatar MQTT] [seq=10] [msg_id=seg_turn_x_1_1] Published 97344 bytes audio (PUBACK ok). Chờ ACK queued từ Pi...",
        "[Avatar MQTT] Pi ACK: msg_id=seg_turn_x_1_1 status=queued",
        "[Avatar MQTT] Pi ACK: msg_id=seg_turn_x_1_1 status=played",
    ]
    backend = parse_backend_lines(iter(sample_backend))
    assert backend["guard"][0]["passed"] is False
    assert backend["guard"][0]["timestamp"] == UNKNOWN_TS
    assert "unsupported_institutional_claim" in backend["guard"][0]["detail"]
    assert backend["published"][0]["msg_id"] == "seg_turn_x_1_1"
    assert [a["status"] for a in backend["ack"]] == ["queued", "played"]

    doc = build_document(voice, backend, {"voice_log": None, "backend_log": None}, 10.0)
    assert doc["claims_e2e_pass"] is False and doc["verdict"] is None
    assert doc["evidence_kind"] == "historical_log_parse"

    for bad in ["README.txt", "AI ADAM/src/assistant.py", "log/../secret.log",
                r"C:\\Windows\\secret.log"]:
        try:
            validate_log_path(bad, root)
        except ValueError:
            pass
        else:
            raise AssertionError(f"phải từ chối: {bad}")
    existing = root / "log" / "voice_listener.log"
    if existing.is_file():
        assert validate_log_path(str(existing), root) == existing.resolve()

    print("self-check OK")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Offline read-only E2E LA1 evidence parser (không kết luận PASS).")
    parser.add_argument("--voice", help="file log voice_listener (.log/.jsonl trong log/ hoặc artifacts/)")
    parser.add_argument("--backend", help="file log backend (.log/.jsonl trong log/ hoặc artifacts/)")
    parser.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES,
                        help=f"trần byte đọc mỗi file (mặc định {DEFAULT_MAX_BYTES})")
    parser.add_argument("--tail-window", type=float, default=10.0,
                        help="cửa sổ giây coi là đuôi câu bị tách (mặc định 10)")
    parser.add_argument("--self-check", action="store_true", help="chạy assert sample rồi thoát")
    args = parser.parse_args(argv)

    if args.self_check:
        run_self_check()
        return 0
    if not args.voice and not args.backend:
        parser.error("cần ít nhất --voice hoặc --backend (hoặc --self-check)")
    if args.max_bytes <= 0:
        parser.error("--max-bytes phải > 0")

    root = Path(__file__).resolve().parent.parent
    sources, stats = {}, {}
    try:
        voice_path = validate_log_path(args.voice, root) if args.voice else None
        backend_path = validate_log_path(args.backend, root) if args.backend else None
    except ValueError as exc:
        parser.error(str(exc))

    voice = {"received": [], "turns": [], "answers": [], "robot_answers": [],
             "accepted": [], "rejected": []}
    backend = {"guard": [], "published": [], "ack": [], "playback_complete": []}
    if voice_path:
        st = {"bytes_read": 0, "truncated": False}
        voice = parse_voice_lines(iter_log_lines(voice_path, args.max_bytes, st))
        stats["voice"] = st
        sources["voice_log"] = str(voice_path)
    if backend_path:
        st = {"bytes_read": 0, "truncated": False}
        backend = parse_backend_lines(iter_log_lines(backend_path, args.max_bytes, st))
        stats["backend"] = st
        sources["backend_log"] = str(backend_path)

    doc = build_document(voice, backend, sources, args.tail_window)
    doc["read_stats"] = stats
    try:  # stdout console Windows có thể là cp1252; JSON có tiếng Việt
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    json.dump(doc, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
