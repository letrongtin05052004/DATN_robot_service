#!/usr/bin/env python3
"""Script thu dữ liệu tự động cho mục 6.1.5 (T8, T9, T10) — CHỈ ĐỌC, không sửa code robot.

Chạy bằng venv của AI ADAM:
  "robot_service/AI ADAM/.venv/bin/python" docs/acceptance/collect_6_1_5.py t8
  "robot_service/AI ADAM/.venv/bin/python" docs/acceptance/collect_6_1_5.py t9
  "robot_service/AI ADAM/.venv/bin/python" docs/acceptance/collect_6_1_5.py t10
"""

from __future__ import annotations

import asyncio
import csv
import datetime as dt
import json
import os
import statistics
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
ACC_DIR = ROOT / "docs" / "acceptance"
EVIDENCE_DIR = ACC_DIR / "evidence"
STATUS_URL = os.getenv("ADAM_STATUS_URL", "http://127.0.0.1:8008/status")
WS_URL = os.getenv("ADAM_WS_URL", "ws://127.0.0.1:8765")
MQTT_HOST = os.getenv("MQTT_BROKER_IP", "127.0.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))

EMOTIONS_T8 = [
    ("happy", "Vui (cười rõ)"),
    ("surprise", "Ngạc nhiên (mở to mắt/miệng)"),
    ("sad", "Buồn"),
    ("neutral", "Bình thường"),
]


def get_git_commit() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True
        ).strip()
    except Exception:
        return "unknown"


def fetch_status(timeout: float = 1.0) -> dict[str, Any]:
    req = urllib.request.Request(STATUS_URL, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def write_run_meta(test_id: str, extra: dict[str, Any] | None = None) -> Path:
    out_dir = EVIDENCE_DIR / test_id
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"\n=== KHAI BÁO RUN_META CHO {test_id} ===")
    operator = input("Tên người vận hành (VD: Tin): ").strip() or "student"
    v_bat = input("Điện áp pin hiện tại (V, VD: 24.1): ").strip()
    lux = input("Độ rọi ánh sáng đo được (lux, Enter để bỏ qua): ").strip()
    db_a = input("Độ ồn nền đo được (dB(A), Enter để bỏ qua): ").strip()
    meta: dict[str, Any] = {
        "test_id": test_id,
        "timestamp": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "git_commit": get_git_commit(),
        "v_bat_v": float(v_bat) if v_bat else None,
        "operator": operator,
        "ambient_lux": float(lux) if lux else None,
        "ambient_db_a": float(db_a) if db_a else None,
    }
    if extra:
        meta.update(extra)
    meta_path = out_dir / "run_meta.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Đã lưu {meta_path}")
    return out_dir


def run_t8(person_arg: int | None = None) -> None:
    try:
        st = fetch_status()
        print(f"[OK] Kết nối backend {STATUS_URL} thành công (user_emotion={st.get('user_emotion')})")
    except Exception as exc:
        sys.exit(f"[LỖI] Không kết nối được backend {STATUS_URL}: {exc}\nHãy bật robot_backend.py trước!")

    out_dir = EVIDENCE_DIR / "T8"
    csv_path = out_dir / "emotion.csv"
    if not (out_dir / "run_meta.json").exists() or person_arg in (None, 1):
        out_dir = write_run_meta("T8", {"distance_m": "0.4-0.5", "protocol": "2_people_x_4_emotions_x_5_trials"})
    else:
        out_dir.mkdir(parents=True, exist_ok=True)
        print(f"[OK] Dùng lại run_meta.json đã lưu cho Người {person_arg}.")

    existing_rows: list[dict[str, Any]] = []
    if person_arg == 2 and csv_path.exists():
        with csv_path.open("r", encoding="utf-8") as f:
            existing_rows = [
                {
                    **r,
                    "trial": int(r["trial"]),
                    "person": int(r["person"]),
                    "rep": int(r["rep"]),
                    "correct": int(r["correct"]),
                }
                for r in csv.DictReader(f)
                if int(r["person"]) != 2
            ]

    people = [person_arg] if person_arg in (1, 2) else [1, 2]
    new_rows: list[dict[str, Any]] = []
    start_idx = len(existing_rows)

    print(f"\n=== BẮT ĐẦU T8 — NGƯỜI {people} (20 mẫu/người) ===")
    print("Hướng dẫn: Đứng cách robot 0,4–0,5 m. Làm biểu cảm rồi bấm Enter -> giữ 2 giây -> script tự ghi nhãn.\n")

    trial_idx = start_idx
    for person_id in people:
        input(f"\n--- Chuẩn bị NGƯỜI {person_id} (bấm Enter để bắt đầu) ---")
        for rep in range(1, 6):
            for emo_code, emo_vi in EMOTIONS_T8:
                trial_idx += 1
                input(f"[{trial_idx:02d}] Người {person_id} | Lần {rep}/5 | Hãy làm: {emo_vi} -> Bấm Enter và GIỮ 2s...")
                t0 = time.monotonic()
                while time.monotonic() - t0 < 2.0:
                    try:
                        fetch_status(timeout=0.5)
                    except Exception:
                        pass
                    time.sleep(0.1)
                final_st = fetch_status(timeout=1.0)
                pred = str(final_st.get("user_emotion", "neutral")).lower()
                tablet_emo = str(final_st.get("emotion", ""))
                correct = int(pred == emo_code)
                print(f"   -> Nhãn tại t=2s: {pred} (Tablet: {tablet_emo}) | {'ĐÚNG' if correct else 'SAI'}")
                new_rows.append({
                    "trial": trial_idx,
                    "person": person_id,
                    "rep": rep,
                    "target_emotion": emo_code,
                    "predicted_t2s": pred,
                    "tablet_emotion": tablet_emo,
                    "correct": correct,
                    "timestamp": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                })

    all_rows = existing_rows + new_rows
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
        writer.writeheader()
        writer.writerows(all_rows)

    n_all = len(all_rows)
    total_ok = sum(r["correct"] for r in all_rows)
    happy_rows = [r for r in all_rows if r["target_emotion"] == "happy"]
    happy_ok = sum(r["correct"] for r in happy_rows)
    print(f"\n=== KẾT QUẢ T8 HIỆN CÓ ({n_all} mẫu — Đã lưu {csv_path}) ===")
    print(f"- Tổng: {total_ok}/{n_all} ({total_ok/n_all*100:.1f}%) | Ngưỡng >= 70%")
    print(f"- Riêng Vui (happy): {happy_ok}/{len(happy_rows)} ({happy_ok/len(happy_rows)*100:.1f}%) | Ngưỡng >= 80%")
    labels = [e[0] for e in EMOTIONS_T8]
    print("\nMa trận nhầm lẫn (Hàng=Thực tế, Cột=Dự đoán):")
    print(f"{'':10s} " + " ".join(f"{l:>10s}" for l in labels))
    for gt in labels:
        counts = [sum(1 for r in all_rows if r["target_emotion"] == gt and r["predicted_t2s"] == pr) for pr in labels]
        print(f"{gt:10s} " + " ".join(f"{c:10d}" for c in counts))


async def _ws_logger(jsonl_path: Path, stop_event: threading.Event, latest_state: dict[str, Any]) -> None:
    import websockets

    with jsonl_path.open("a", encoding="utf-8") as f:
        while not stop_event.is_set():
            try:
                async with websockets.connect(WS_URL, ping_interval=10) as ws:
                    print(f"[WS] Đã kết nối {WS_URL} để ghi sự kiện Tablet.")
                    while not stop_event.is_set():
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=0.5)
                        except asyncio.TimeoutError:
                            continue
                        now = time.time()
                        try:
                            msg = json.loads(raw)
                        except Exception:
                            msg = {"raw": str(raw)}
                        rec = {"ts": now, "iso": dt.datetime.now().astimezone().isoformat(timespec="milliseconds"), "msg": msg}
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        f.flush()
                        if isinstance(msg, dict):
                            mtype = msg.get("type")
                            if mtype == "emotion" and msg.get("value"):
                                latest_state["tablet_emotion"] = msg["value"]
                            elif "emotion" in msg and not mtype:
                                latest_state["tablet_emotion"] = msg["emotion"]
                            if mtype == "subtitle" and msg.get("text"):
                                sub = str(msg["text"]).strip()
                                if sub and sub != latest_state.get("last_subtitle"):
                                    latest_state["subtitles"].append(sub)
                                    latest_state["last_subtitle"] = sub
                            elif msg.get("subtitle"):
                                sub = str(msg["subtitle"]).strip()
                                if sub and sub != latest_state.get("last_subtitle"):
                                    latest_state["subtitles"].append(sub)
                                    latest_state["last_subtitle"] = sub
            except Exception as exc:
                if not stop_event.is_set():
                    print(f"[WS] Reconnecting ({exc})...")
                    await asyncio.sleep(1.5)


def run_t9() -> None:
    out_dir = write_run_meta("T9", {"distance_m": "0.4-0.5"})
    ws_log = out_dir / "ws_events.jsonl"
    csv_path = out_dir / "affect_map.csv"
    stop_event = threading.Event()
    latest: dict[str, Any] = {"tablet_emotion": "", "subtitles": []}

    t = threading.Thread(target=lambda: asyncio.run(_ws_logger(ws_log, stop_event, latest)), daemon=True)
    t.start()
    time.sleep(1.0)

    print("\n=== BẮT ĐẦU T9: 20 SỰ KIỆN ĐỒNG BỘ + FACE-ORIENT 3 GÓC ===")
    print("Bật quay video 60 fps lấy cả mặt người + màn hình Tablet để sau đo 10 lần độ trễ.")
    rows: list[dict[str, Any]] = []
    for i in range(1, 21):
        cmd = input(f"[Sự kiện {i:02d}/20] Tạo cảm xúc/câu nói -> bấm Enter để chụp trạng thái (gõ 'q' để dừng sớm): ").strip().lower()
        if cmd == "q":
            break
        try:
            st = fetch_status(timeout=1.0)
        except Exception:
            st = {}
        user_emo = st.get("user_emotion", "")
        tab_emo = latest.get("tablet_emotion") or st.get("emotion", "")
        ok = input(f"   user_emotion={user_emo} | tablet={tab_emo} -> Đúng bảng ánh xạ & giọng TTS? (y/n): ").strip().lower()
        rows.append({
            "event_id": i,
            "timestamp": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "user_emotion": user_emo,
            "tablet_emotion": tab_emo,
            "match_table": 1 if ok in ("", "y", "1") else 0,
        })

    stop_event.set()
    t.join(timeout=2.0)

    if rows:
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        ok_cnt = sum(r["match_table"] for r in rows)
        print(f"\n[OK] Đã lưu {csv_path}: {ok_cnt}/{len(rows)} sự kiện đúng (ngưỡng >= 18/20).")

    print("\n--- Nhập nhanh sai số đo thước sàn cho Face-Orient (Enter để bỏ qua) ---")
    fo = {}
    for deg in (30, 60, 90):
        val = input(f"Sai số góc lệch tại {deg}° (độ, VD: 4.5): ").strip()
        if val:
            fo[f"err_{deg}_deg"] = float(val)
    if fo:
        (out_dir / "face_orient.json").write_text(json.dumps(fo, indent=2), encoding="utf-8")
        print(f"[OK] Đã lưu {out_dir / 'face_orient.json'}")


def run_t10() -> None:
    import paho.mqtt.client as mqtt

    q_path = ACC_DIR / "T10_questions_38.csv"
    with q_path.open("r", encoding="utf-8") as f:
        questions = list(csv.DictReader(f))

    out_dir = write_run_meta("T10", {"questions_file": "docs/acceptance/T10_questions_38.csv", "total_questions": len(questions)})
    qa_out = out_dir / "qa.csv"
    ws_log = out_dir / "ws_events.jsonl"

    stop_event = threading.Event()
    latest: dict[str, Any] = {"tablet_emotion": "", "subtitles": [], "last_subtitle": ""}
    timing: dict[str, float | None] = {"t_input": None, "t_playing": None}

    def on_message(_client, _userdata, msg):
        now = time.monotonic()
        if msg.topic == "robot/audio/input":
            timing["t_input"] = now
            timing["t_playing"] = None
            print("   [MQTT] Đã nhận audio đầu vào từ Pi 5...")
        elif msg.topic == "robot/audio/ack":
            try:
                p = json.loads(msg.payload.decode("utf-8", errors="ignore"))
                if p.get("status") == "playing" and timing["t_playing"] is None:
                    timing["t_playing"] = now
                    if timing["t_input"] is not None:
                        print(f"   [MQTT] Loa bắt đầu phát! Độ trễ = {now - timing['t_input']:.2f} s")
            except Exception:
                pass

    mclient = mqtt.Client()
    mclient.on_message = on_message
    try:
        mclient.connect(MQTT_HOST, MQTT_PORT, 60)
        mclient.subscribe("robot/audio/input")
        mclient.subscribe("robot/audio/ack")
        mclient.loop_start()
        print(f"[MQTT] Đã kết nối {MQTT_HOST}:{MQTT_PORT}")
    except Exception as exc:
        print(f"[CẢNH BÁO] Không kết nối được MQTT {MQTT_HOST}:{MQTT_PORT} ({exc}) — vẫn ghi được câu trả lời qua WS/tay.")

    t = threading.Thread(target=lambda: asyncio.run(_ws_logger(ws_log, stop_event, latest)), daemon=True)
    t.start()
    time.sleep(1.0)

    print("\n=== BẮT ĐẦU T10: 38 CÂU HỎI VẤN ĐÁP ===")
    print("Đọc câu hỏi cho robot -> đợi robot trả lời xong -> bấm Enter để chốt lượt (gõ 'q' để dừng & lưu).\n")

    results: list[dict[str, Any]] = []
    latencies: list[float] = []

    for q in questions:
        if q["id"] == "Q36":
            input("\n*** LƯU Ý: NGẮT KẾT NỐI DEEPSEEK (chặn firewall / tắt cloud) rồi bấm Enter để hỏi Q36–Q38! ***")
        latest["subtitles"].clear()
        latest["last_subtitle"] = ""
        timing["t_input"] = None
        timing["t_playing"] = None

        print(f"\n[{q['id']} | {q['group']}] HỎI: {q['question']}")
        print(f"   (Đáp án tham chiếu: {q['expected_reference_fme']})")
        cmd = input("   -> Đọc hỏi robot, đợi trả lời xong bấm Enter (hoặc gõ 'q' dừng): ").strip().lower()
        if cmd == "q":
            break

        reply = " ".join(latest["subtitles"]).strip()
        lat = (
            round(timing["t_playing"] - timing["t_input"], 2)
            if (timing["t_input"] is not None and timing["t_playing"] is not None and timing["t_playing"] >= timing["t_input"])
            else ""
        )
        if isinstance(lat, float):
            latencies.append(lat)
        print(f"   -> Robot đáp (WS): {reply or '(không bắt được subtitle, ghi tay nếu cần)'}")
        print(f"   -> Độ trễ đo được: {lat} s")
        lbl = input("   -> Chấm nhanh [1=Đúng, 2=Sai, 3=Từ chối đúng, Enter=để trống]: ").strip()
        lbl_map = {"1": "Đúng", "2": "Sai", "3": "Từ chối"}
        q_out = dict(q)
        q_out["robot_reply"] = reply
        q_out["latency_s"] = lat
        q_out["label"] = lbl_map.get(lbl, lbl)
        results.append(q_out)

    stop_event.set()
    t.join(timeout=2.0)
    try:
        mclient.loop_stop()
        mclient.disconnect()
    except Exception:
        pass

    if results:
        with qa_out.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
            writer.writeheader()
            writer.writerows(results)
        print(f"\n[OK] Đã lưu {len(results)} câu vào {qa_out}")
        if latencies:
            print(f"- Độ trễ trung vị: {statistics.median(latencies):.2f} s | Lớn nhất: {max(latencies):.2f} s")


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1].lower() not in ("t8", "t9", "t10"):
        print("Cách dùng: python docs/acceptance/collect_6_1_5.py [t8 [1|2] | t9 | t10]")
        sys.exit(1)
    mode = sys.argv[1].lower()
    if mode == "t8":
        person_arg = int(sys.argv[2]) if len(sys.argv) >= 3 and sys.argv[2] in ("1", "2") else None
        run_t8(person_arg)
    elif mode == "t9":
        run_t9()
    elif mode == "t10":
        run_t10()


if __name__ == "__main__":
    main()
