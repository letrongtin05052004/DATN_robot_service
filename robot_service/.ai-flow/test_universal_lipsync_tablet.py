import asyncio
import json
from pathlib import Path
import subprocess

from websockets.asyncio.server import serve


ADB = Path(r"C:\Users\acer\AppData\Local\Android\Sdk\platform-tools\adb.exe")
SERIAL = "5200488e4fd8b481"
OUT_DIR = Path(r"D:\robot_service\artifacts\universal_lipsync_tablet_test")
EMOTIONS = ["NORMAL", "LAUGHING", "FEARFUL", "PROCESSING", "OVERLOADED"]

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
        # Regression condition: no mouth.active=true event is sent anywhere.
        await websocket.send(json.dumps({"type": "mouth", "active": False}))
        await websocket.send(json.dumps({"type": "speaking", "value": True}))
        for index, emotion in enumerate(EMOTIONS, start=1):
            await websocket.send(json.dumps({"type": "emotion", "value": emotion}))
            await asyncio.sleep(0.22)
            first = capture(f"{index:02d}_{emotion.lower()}_speech_a")
            await asyncio.sleep(0.18)
            second = capture(f"{index:02d}_{emotion.lower()}_speech_b")
            manifest.append({"emotion": emotion, "frames": [first, second]})
        await websocket.send(json.dumps({"type": "speaking", "value": False}))
        await asyncio.sleep(0.25)
        closed = capture("06_after_speaking_false")
        manifest.append({"state": "speaking_false", "frame": closed})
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
