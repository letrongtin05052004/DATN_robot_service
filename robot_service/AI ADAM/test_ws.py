import asyncio
import json
import sys
import websockets
from src.ws_server import RobotWebSocketServer, safe_print

if sys.platform.startswith('win'):
    try:
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

async def run_test():
    server = RobotWebSocketServer(host="127.0.0.1", port=8766)
    server.start()
    await asyncio.sleep(0.5)

    received_events = []
    actions_received = []

    def on_action(action, data):
        actions_received.append((action, data))

    server.register_action_callback(on_action)

    uri = "ws://127.0.0.1:8766"
    async with websockets.connect(uri) as ws:
        # Nhận tin nhắn khởi tạo
        init_msg = await ws.recv()
        received_events.append(json.loads(init_msg))

        # Test Server broadcast emotion
        server.send_emotion("HAPPY")
        await asyncio.sleep(0.1)
        msg = await ws.recv()
        data = json.loads(msg)
        assert data["type"] == "emotion" and data["value"] == "HAPPY"
        received_events.append(data)

        # Test Server broadcast speaking
        server.send_speaking(True)
        await asyncio.sleep(0.1)
        msg = await ws.recv()
        data = json.loads(msg)
        assert data["type"] == "speaking" and data["value"] is True
        received_events.append(data)

        # Test Server broadcast subtitle
        server.send_subtitle("Xin chào Adam!", color="#00F3FF", typing=True)
        await asyncio.sleep(0.1)
        msg = await ws.recv()
        data = json.loads(msg)
        assert data["type"] == "subtitle" and data["text"] == "Xin chào Adam!"
        received_events.append(data)

        # Test Server broadcast gaze (độc lập với emotion)
        server.send_gaze(0.35, -0.12, True, confidence=0.91, source_timestamp_ms=1234)
        await asyncio.sleep(0.1)
        msg = await ws.recv()
        data = json.loads(msg)
        assert data["type"] == "gaze"
        assert data["x"] == 0.35 and data["y"] == -0.12
        assert data["face_detected"] is True
        assert data["source_timestamp_ms"] == 1234
        received_events.append(data)

        # Test Client gửi action wake_up
        await ws.send(json.dumps({"action": "wake_up"}))
        await asyncio.sleep(0.2)
        assert any(act[0] == "wake_up" for act in actions_received)

    server.stop()
    print("ALL WEBSOCKET TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    asyncio.run(run_test())
