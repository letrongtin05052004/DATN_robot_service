import asyncio
import json
from pathlib import Path
import subprocess

from websockets.asyncio.server import serve


ADB = Path(r"C:\Users\acer\AppData\Local\Android\Sdk\platform-tools\adb.exe")
SERIAL = "5200488e4fd8b481"
OUT_DIR = Path(r"D:\robot_service\artifacts\tablet_emotion_catalog_v2_test")
EMOTIONS = [
    "CALM",
    "LISTENING",
    "ACKNOWLEDGING",
    "EUREKA",
    "PROCESSING",
    "SHY",
    "EMBARRASSED",
    "FEARFUL",
    "DISGUSTED",
    "BORED",
    "MISCHIEVOUS",
    "LAUGHING",
    "CAUTIOUS",
    "OVERLOADED",
]

finished = asyncio.Event()
started = False


def adb(*args: str) -> None:
    subprocess.run(
        [str(ADB), "-s", SERIAL, *args],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )


def capture(name: str) -> str:
    remote = f"/sdcard/{name}.png"
    local = OUT_DIR / f"{name}.png"
    adb("shell", "screencap", "-p", remote)
    adb("pull", remote, str(local))
    adb("shell", "rm", remote)
    return local.name


async def handle(websocket) -> None:
    global started
    if started:
        await websocket.wait_closed()
        return
    started = True
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = []
    try:
        await websocket.send(json.dumps({"type": "state", "conversation_active": True}))
        await websocket.send(json.dumps({"type": "mouth", "active": False}))
        for index, emotion in enumerate(EMOTIONS, start=1):
            await websocket.send(json.dumps({"type": "emotion", "value": emotion}))
            await asyncio.sleep(0.85)
            file_name = capture(f"{index:02d}_{emotion.lower()}")
            manifest.append({"emotion": emotion, "file": file_name})

        await websocket.send(json.dumps({"type": "emotion", "value": "OVERLOADED"}))
        await websocket.send(json.dumps({"type": "mouth", "active": True}))
        await asyncio.sleep(0.35)
        speaking_file = capture("15_overloaded_lipsync_active")
        await websocket.send(json.dumps({"type": "mouth", "active": False}))
        await websocket.send(json.dumps({"type": "reset"}))
        manifest.append({"emotion": "OVERLOADED_LIPSYNC", "file": speaking_file})
        (OUT_DIR / "runtime_manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    finally:
        finished.set()


async def main() -> None:
    async with serve(handle, "0.0.0.0", 8765):
        await asyncio.wait_for(finished.wait(), timeout=120)


if __name__ == "__main__":
    asyncio.run(main())
