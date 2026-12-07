import json
import sys
import types
import unittest

from src.gaze_bridge import GazeBridge

try:
    import websockets.asyncio.server  # noqa: F401
except ImportError:
    # Unit tests only exercise payload creation; keep them runnable in the
    # lightweight system Python even when the runtime venv is unavailable.
    websockets = types.ModuleType("websockets")
    asyncio_module = types.ModuleType("websockets.asyncio")
    server_module = types.ModuleType("websockets.asyncio.server")
    server_module.serve = None
    server_module.Server = object
    sys.modules.update({
        "websockets": websockets,
        "websockets.asyncio": asyncio_module,
        "websockets.asyncio.server": server_module,
    })
from src.ws_server import RobotWebSocketServer


class FakeWebSocketServer:
    def __init__(self):
        self.calls = []

    def send_gaze(self, *args, **kwargs):
        self.calls.append((args, kwargs))


class GazeBridgeTests(unittest.TestCase):
    def test_rate_limits_legacy_payload_and_forwards_timestamp(self):
        ticks = iter([0.0, 0.02, 0.09])
        server = FakeWebSocketServer()
        bridge = GazeBridge(server, send_hz=12.0, clock=lambda: next(ticks))
        payload = {
            "face_detected": True,
            "face_x": 0.2,
            "face_y": -0.3,
            "face_quality": 0.8,
            "captured_at_ms": 1234,
        }
        self.assertTrue(bridge.handle(payload))
        self.assertFalse(bridge.handle(payload))
        self.assertTrue(bridge.handle(payload))
        self.assertEqual(len(server.calls), 2)
        # Verify X is inverted (-0.2) and Y is preserved (-0.3)
        self.assertAlmostEqual(server.calls[0][0][0], -0.2)
        self.assertAlmostEqual(server.calls[0][0][1], -0.3)
        self.assertEqual(server.calls[0][1]["source_timestamp_ms"], 1234)

    def test_mirrors_x_axis_and_preserves_y(self):
        server = FakeWebSocketServer()
        bridge = GazeBridge(server)
        payload = {
            "face_detected": True,
            "face_x": 0.65,
            "face_y": -0.45,
        }
        bridge.handle(payload)
        out_x, out_y, detected = server.calls[0][0][:3]
        self.assertAlmostEqual(out_x, -0.65)
        self.assertAlmostEqual(out_y, -0.45)
        self.assertTrue(detected)

    def test_clamps_gaze_values_at_boundary(self):
        server = FakeWebSocketServer()
        bridge = GazeBridge(server)
        bridge.handle({"face_detected": True, "face_x": -2.5, "face_y": 3.0})
        out_x, out_y = server.calls[0][0][0], server.calls[0][0][1]
        self.assertEqual(out_x, 1.0)
        self.assertEqual(out_y, 1.0)

    def test_forwards_optional_user_emotion(self):
        server = FakeWebSocketServer()
        bridge = GazeBridge(server)
        payload = {
            "face_detected": True,
            "face_x": 0.1,
            "face_y": 0.2,
            "user_emotion": "happy",
        }
        bridge.handle(payload)
        kwargs = server.calls[0][1]
        self.assertEqual(kwargs.get("user_emotion"), "happy")

    def test_face_loss_is_forwarded_immediately(self):
        ticks = iter([0.0, 0.01])
        server = FakeWebSocketServer()
        bridge = GazeBridge(server, clock=lambda: next(ticks))
        bridge.handle({"face_detected": True, "gaze_updated": True})
        self.assertTrue(bridge.handle({"face_detected": False, "gaze_updated": False}))
        self.assertFalse(server.calls[-1][0][2])

    def test_gaze_bridge_session_change_resets_dedup(self):
        server = FakeWebSocketServer()
        bridge = GazeBridge(server)
        p1 = {"face_detected": True, "gesture": "blink", "gesture_seq": 10, "gesture_session_id": "sess_A"}
        self.assertTrue(bridge.handle(p1))
        self.assertEqual(server.calls[-1][1]["gesture"], "blink")
        self.assertEqual(server.calls[-1][1]["gesture_seq"], 10)
        self.assertEqual(server.calls[-1][1]["gesture_session_id"], "sess_A")

        # Session B starts at seq 1: must be forwarded even though 1 < 10
        p2 = {"face_detected": True, "gesture": "blink", "gesture_seq": 1, "gesture_session_id": "sess_B"}
        self.assertTrue(bridge.handle(p2))
        self.assertEqual(server.calls[-1][1]["gesture"], "blink")
        self.assertEqual(server.calls[-1][1]["gesture_seq"], 1)
        self.assertEqual(server.calls[-1][1]["gesture_session_id"], "sess_B")

        # Duplicate seq 1 in Session B must be blocked
        p3 = {"face_detected": True, "gesture": "blink", "gesture_seq": 1, "gesture_session_id": "sess_B"}
        self.assertFalse(bridge.handle(p3))

    def test_gaze_bridge_legacy_sequence_regression_resets_dedup(self):
        server = FakeWebSocketServer()
        bridge = GazeBridge(server)
        p1 = {"face_detected": True, "gesture": "blink", "gesture_seq": 15}
        self.assertTrue(bridge.handle(p1))
        self.assertEqual(server.calls[-1][1]["gesture"], "blink")
        self.assertEqual(server.calls[-1][1]["gesture_seq"], 15)

        # Legacy restart causes seq regression: 1 < 15 -> resets dedup and forwards
        p2 = {"face_detected": True, "gesture": "blink", "gesture_seq": 1}
        self.assertTrue(bridge.handle(p2))
        self.assertEqual(server.calls[-1][1]["gesture"], "blink")
        self.assertEqual(server.calls[-1][1]["gesture_seq"], 1)

        # Duplicate seq 1 is blocked
        p3 = {"face_detected": True, "gesture": "blink", "gesture_seq": 1}
        self.assertFalse(bridge.handle(p3))

    def test_gaze_bridge_forwards_gestures_after_gesture_detector_face_loss_reset(self):
        """Regression: GestureDetector.reset() on face loss must not stall GazeBridge dedup."""
        import importlib.util
        import sys
        from pathlib import Path

        gd_path = Path(__file__).resolve().parents[2] / "Computer_vision_1" / "gesture_detector.py"
        spec = importlib.util.spec_from_file_location("gesture_detector_under_test", gd_path)
        gd_mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = gd_mod
        spec.loader.exec_module(gd_mod)

        detector = gd_mod.GestureDetector(session_id="sess_e2e")
        server = FakeWebSocketServer()
        clock = [100.0]
        bridge = GazeBridge(server, clock=lambda: clock[0])

        def emit_event(ev):
            clock[0] += 0.01  # within rate limit; gesture must bypass rate limit
            return bridge.handle({
                "face_detected": True,
                "face_x": 0.0,
                "face_y": 0.0,
                "gesture": ev.gesture.name.lower(),
                "gesture_seq": ev.seq,
                "gesture_session_id": ev.session_id,
            })

        # Trigger 3 gestures before face loss
        detector.update({"mouthSmileLeft": 1.0, "mouthSmileRight": 1.0}, 0.0)
        detector.update({"mouthSmileLeft": 1.0, "mouthSmileRight": 1.0}, 0.1)
        ev1 = detector.update({"mouthSmileLeft": 1.0, "mouthSmileRight": 1.0}, 0.2)[0]
        self.assertTrue(emit_event(ev1))

        detector.update({"eyeBlinkLeft": 1.0, "eyeBlinkRight": 1.0}, 0.3)
        ev2 = detector.update({"eyeBlinkLeft": 1.0, "eyeBlinkRight": 1.0}, 0.4)[0]
        self.assertTrue(emit_event(ev2))

        detector.update({"eyeBlinkLeft": 1.0, "eyeBlinkRight": 0.0}, 0.5)
        detector.update({"eyeBlinkLeft": 1.0, "eyeBlinkRight": 0.0}, 0.6)
        ev3 = detector.update({"eyeBlinkLeft": 1.0, "eyeBlinkRight": 0.0}, 0.7)[0]
        self.assertTrue(emit_event(ev3))

        # Face loss resets detector without changing session_id
        detector.reset()
        clock[0] += 0.2
        bridge.handle({"face_detected": False, "face_x": 0.0, "face_y": 0.0})

        # Next blink and wink MUST still pass GazeBridge
        detector.update({"eyeBlinkLeft": 1.0, "eyeBlinkRight": 1.0}, 1.0)
        ev4 = detector.update({"eyeBlinkLeft": 1.0, "eyeBlinkRight": 1.0}, 1.1)[0]
        self.assertTrue(emit_event(ev4))
        self.assertEqual(server.calls[-1][1]["gesture"], "blink")
        self.assertEqual(server.calls[-1][1]["gesture_seq"], 4)

        detector.update({"eyeBlinkLeft": 0.0, "eyeBlinkRight": 1.0}, 1.2)
        detector.update({"eyeBlinkLeft": 0.0, "eyeBlinkRight": 1.0}, 1.3)
        ev5 = detector.update({"eyeBlinkLeft": 0.0, "eyeBlinkRight": 1.0}, 1.4)[0]
        self.assertTrue(emit_event(ev5))
        self.assertEqual(server.calls[-1][1]["gesture"], "wink")
        self.assertEqual(server.calls[-1][1]["gesture_seq"], 5)


class WebSocketGazeEventTests(unittest.TestCase):
    def test_event_is_bounded_and_has_latency_timestamps(self):
        server = RobotWebSocketServer()
        captured = []
        server.broadcast_sync = captured.append
        server.send_gaze(4.0, -3.0, True, confidence=2.0, source_timestamp_ms=1000)
        event = captured[0]
        self.assertEqual(event["type"], "gaze")
        self.assertEqual((event["x"], event["y"]), (1.0, -1.0))
        self.assertEqual(event["confidence"], 1.0)
        self.assertEqual(event["source_timestamp_ms"], 1000)
        self.assertGreater(event["sent_at_ms"], 1000)
        self.assertNotIn("user_emotion", event)
        json.dumps(event)

    def test_event_includes_canonical_user_emotion_when_provided(self):
        server = RobotWebSocketServer()
        captured = []
        server.broadcast_sync = captured.append
        server.send_gaze(0.2, -0.1, True, user_emotion="HAPPY")
        event = captured[0]
        self.assertEqual(event["user_emotion"], "happy")
        json.dumps(event)

    def test_event_includes_gesture_and_session_id(self):
        server = RobotWebSocketServer()
        captured = []
        server.broadcast_sync = captured.append
        server.send_gaze(
            0.1, -0.2, True,
            gesture="blink", gesture_seq=4, gesture_session_id="sess_live_123"
        )
        event = captured[0]
        self.assertEqual(event["gesture"], "blink")
        self.assertEqual(event["gesture_seq"], 4)
        self.assertEqual(event["gesture_session_id"], "sess_live_123")
        json.dumps(event)


if __name__ == "__main__":
    unittest.main()
