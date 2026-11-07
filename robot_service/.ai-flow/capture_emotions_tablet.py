import asyncio
import json
from pathlib import Path
import subprocess

from websockets.asyncio.server import serve


ADB = Path(r"C:\Users\acer\AppData\Local\Android\Sdk\platform-tools\adb.exe")
SERIAL = "5200488e4fd8b481"
OUT_DIR = Path(r"D:\robot_service\artifacts\emotion_screenshots_v1_0_3_9")

EMOTIONS = [
    "DEFAULT", "NORMAL", "THINKING", "FOCUSED", "ATTENTIVE", "EXPLAINING",
    "SCRUTINIZING", "SLEEPY", "WELCOMING", "HAPPY", "BIG_SMILE",
    "ENCOURAGING", "CELEBRATING", "WINKING", "SURPRISED", "EMPATHETIC",
    "REASSURING", "SAD", "CURIOUS", "SPEECHLESS", "SWEATING", "REFUSING",
    "CRYING", "ANGRY", "SUPER_ANGRY", "EYE_ROLL", "DIZZY", "DELIGHTED",
    "PROUD", "GRATEFUL", "HOPEFUL", "AMUSED", "ENTHUSIASTIC", "RELIEVED",
    "INSPIRED", "FRIENDLY", "APPROVING", "SUPPORTIVE", "APOLOGETIC",
    "POLITE", "PLAYFUL", "IMPRESSED", "COMPASSIONATE", "INTERESTED",
    "PUZZLED", "REFLECTIVE", "CONFIDENT", "DETERMINED", "SKEPTICAL",
    "AMAZED",
]

started = False
finished = asyncio.Event()


def adb(*args: str) -> None:
    subprocess.run(
        [str(ADB), "-s", SERIAL, *args],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )


async def capture(websocket) -> None:
    global started
    if started:
        await websocket.wait_closed()
        return
    started = True
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    manifest = []
    try:
        for index, emotion in enumerate(EMOTIONS, start=1):
            await websocket.send(json.dumps({"type": "emotion", "value": emotion}))
            await asyncio.sleep(0.9)
            remote = f"/sdcard/adam_emotion_{index:02d}.png"
            local = OUT_DIR / f"{index:02d}_{emotion.lower()}.png"
            adb("shell", "screencap", "-p", remote)
            adb("pull", remote, str(local))
            manifest.append({"index": index, "emotion": emotion, "file": local.name})

        await websocket.send(json.dumps({"type": "emotion", "value": "NORMAL"}))
        await asyncio.sleep(2.3)
        adb("shell", "screencap", "-p", "/sdcard/adam_emotion_final_normal.png")
        adb("pull", "/sdcard/adam_emotion_final_normal.png", str(OUT_DIR / "51_final_normal.png"))
        (OUT_DIR / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    finally:
        finished.set()


async def main() -> None:
    async with serve(capture, "127.0.0.1", 8765):
        await finished.wait()


if __name__ == "__main__":
    asyncio.run(main())
