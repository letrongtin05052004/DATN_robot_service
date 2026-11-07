import asyncio
import json
from pathlib import Path
import subprocess

from websockets.asyncio.server import serve


ADB = r"C:\Users\acer\AppData\Local\Android\Sdk\platform-tools\adb.exe"
SERIAL = "5200488e4fd8b481"
OUT = Path(r"D:\robot_service\artifacts\emotion_screenshots_v1_0_3_9")
done = asyncio.Event()
started = False


def shot(remote: str, local: str) -> None:
    subprocess.run([ADB, "-s", SERIAL, "shell", "screencap", "-p", remote], check=True)
    subprocess.run([ADB, "-s", SERIAL, "pull", remote, str(OUT / local)], check=True)


async def handler(ws) -> None:
    global started
    if started:
        await ws.wait_closed()
        return
    started = True
    try:
        await ws.send(json.dumps({"type": "emotion", "value": "SWEATING"}))
        await asyncio.sleep(0.8)
        shot("/sdcard/sweating_demo.png", "52_sweating_demo_start.png")
        await asyncio.sleep(2.4)
        shot("/sdcard/sweating_recovered.png", "53_sweating_recovered_after_2s.png")
    finally:
        done.set()


async def main() -> None:
    async with serve(handler, "127.0.0.1", 8765):
        await done.wait()


if __name__ == "__main__":
    asyncio.run(main())
