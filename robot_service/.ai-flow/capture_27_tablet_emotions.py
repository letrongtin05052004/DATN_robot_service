"""Manual tablet evidence capture for all 27 production emotion IDs.

This verifies the real WebSocket -> RobotSocketService -> AdamFaceEngine render path.
It intentionally does not use the in-app debug/demo picker.
"""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import time


ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "AI ADAM"))

from src.ws_server import RobotWebSocketServer  # noqa: E402


EMOTIONS = [
    "DEFAULT", "NORMAL", "THINKING", "FOCUSED", "ATTENTIVE",
    "EXPLAINING", "SCRUTINIZING", "SLEEPY", "WELCOMING", "HAPPY",
    "BIG_SMILE", "ENCOURAGING", "CELEBRATING", "WINKING", "SURPRISED",
    "EMPATHETIC", "REASSURING", "SAD", "CURIOUS", "SPEECHLESS",
    "SWEATING", "REFUSING", "CRYING", "ANGRY", "SUPER_ANGRY",
    "EYE_ROLL", "DIZZY",
]


def adb_path() -> pathlib.Path:
    candidates = [
        pathlib.Path(r"C:\Program Files (x86)\Android\android-sdk\platform-tools\adb.exe"),
        pathlib.Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk" / "platform-tools" / "adb.exe",
    ]
    for c in candidates:
        if c.exists():
            return c
    import shutil
    which = shutil.which("adb")
    if which:
        return pathlib.Path(which)
    raise FileNotFoundError(f"Không tìm thấy adb trong các đường dẫn đã kiểm tra")


def run_adb(adb: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(adb), *args],
        check=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: capture_27_tablet_emotions.py OUTPUT_DIR")
        return 2

    output_dir = pathlib.Path(sys.argv[1]).resolve()
    output_dir.mkdir(parents=True, exist_ok=False)
    adb = adb_path()
    server = RobotWebSocketServer(host="0.0.0.0", port=8765)
    server.start()

    try:
        time.sleep(1.0)
        run_adb(adb, "shell", "input", "keyevent", "KEYCODE_WAKEUP")
        run_adb(adb, "shell", "wm", "dismiss-keyguard")
        run_adb(
            adb,
            "shell",
            "am",
            "start",
            "-n",
            "com.example.apptest/.MainActivity",
        )

        deadline = time.time() + 20.0
        while time.time() < deadline:
            with server._clients_lock:
                if server._clients:
                    break
            time.sleep(0.25)
        else:
            raise RuntimeError("Tablet không kết nối WebSocket tới ws://192.168.42.238:8765")

        counts = {emotion: 0 for emotion in EMOTIONS}
        for index, emotion in enumerate(EMOTIONS, start=1):
            counts[emotion] += 1
            server.send_state(listening=False, conversation_active=True)
            server.send_mouth_active(False, message_id=f"visual-{index:02d}")
            server.send_emotion(emotion)
            server.send_subtitle(
                f"RUNTIME {index:02d}/27  •  {emotion}",
                append=False,
                color="#00F3FF",
                typing=False,
            )
            server.send_emotion_runtime(
                current_emotion=emotion,
                counts=counts,
                source="manual_runtime_visual_verification",
                reason="Xác minh đường truyền production WebSocket đến tablet",
            )
            time.sleep(1.6)

            remote = f"/sdcard/adam_emotion_{index:02d}.png"
            local = output_dir / f"{index:02d}_{emotion.lower()}.png"
            run_adb(adb, "shell", "screencap", "-p", remote)
            run_adb(adb, "pull", remote, str(local))
            run_adb(adb, "shell", "rm", remote)
            if not local.exists() or local.stat().st_size < 10_000:
                raise RuntimeError(f"Ảnh chụp không hợp lệ: {local}")
            print(f"CAPTURED {index:02d}/27 {emotion}: {local.name}", flush=True)

            server.send_emotion("NORMAL")
            time.sleep(0.25)

        print(f"CAPTURE_COMPLETE count={len(EMOTIONS)} dir={output_dir}", flush=True)
        make_contact_sheets(output_dir)
        return 0
    finally:
        server.stop()


def make_contact_sheets(output_dir: pathlib.Path):
    from PIL import Image
    files = sorted(list(output_dir.glob("[0-9][0-9]_*.png")))
    if len(files) != 27:
        print(f"Warning: Expected 27 files, got {len(files)}")
        return

    groups = [
        ("contact_sheet_1.jpg", files[0:9]),
        ("contact_sheet_2.jpg", files[9:18]),
        ("contact_sheet_3.jpg", files[18:27]),
    ]
    thumb_w, thumb_h = 400, 250
    margin = 10
    cols, rows = 3, 3
    sheet_w = cols * thumb_w + (cols + 1) * margin
    sheet_h = rows * thumb_h + (rows + 1) * margin

    for sheet_name, sheet_files in groups:
        sheet = Image.new("RGB", (sheet_w, sheet_h), color=(20, 20, 25))
        for idx, f in enumerate(sheet_files):
            r = idx // cols
            c = idx % cols
            x = margin + c * (thumb_w + margin)
            y = margin + r * (thumb_h + margin)
            with Image.open(f) as img:
                thumb = img.convert("RGB").resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
                sheet.paste(thumb, (x, y))
        out_path = output_dir / sheet_name
        sheet.save(out_path, quality=85)
        print(f"CREATED CONTACT SHEET: {out_path.name}", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
