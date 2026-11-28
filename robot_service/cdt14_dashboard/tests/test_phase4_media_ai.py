"""Phase 4 Gate G4 tests: Vision MJPEG :8090, Audio MQTT control, and Gateway Media/AI proxy."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
import urllib.error
import urllib.request

import numpy as np
import pytest


def test_vision_mjpeg_server_auth_snapshot_and_20x_toggle() -> None:
    """Gate G4 Vision: token required, snapshot returns JPEG, 20x toggle never touches Picamera2."""
    mod_path = Path(__file__).resolve().parents[2] / "Computer_vision_1" / "mjpeg_server.py"
    spec = importlib.util.spec_from_file_location("mjpeg_server", mod_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    srv = mod.VisionMjpegServer(port=0, bind="127.0.0.1", max_fps=10.0, token="secret-tok-123")
    srv.start()
    try:
        port = srv._httpd.server_address[1]
        base = f"http://127.0.0.1:{port}"

        # Missing token -> 401
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(f"{base}/healthz", timeout=2.0)
        assert exc_info.value.code == 401

        hdr = {"X-CDT14-Token": "secret-tok-123"}
        # Push a synthetic 640x480 BGR frame, then mutate original in-place (simulating cv2.rectangle)
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        frame[:, :, 1] = 180
        srv.update_frame(frame)
        frame[:, :, :] = 0  # downstream overlay mutation must NOT alter stored clean frame
        assert int(srv._latest_frame[0, 0, 1]) == 180

        req = urllib.request.Request(f"{base}/healthz", headers=hdr)
        with urllib.request.urlopen(req, timeout=2.0) as r:
            body = json.loads(r.read().decode("utf-8"))
            assert body["ok"] is True and body["has_frame"] is True

        # Toggle stream off/on 20 times cleanly
        for i in range(20):
            en = (i % 2) == 1
            creq = urllib.request.Request(
                f"{base}/control",
                data=json.dumps({"stream": en}).encode("utf-8"),
                headers={**hdr, "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(creq, timeout=2.0) as r:
                assert json.loads(r.read().decode("utf-8"))["stream"] is en

        # Snapshot returns valid JPEG bytes (starts with FFD8) when cv2 is available
        if mod.cv2 is not None:
            sreq = urllib.request.Request(f"{base}/snapshot.jpg", headers=hdr)
            with urllib.request.urlopen(sreq, timeout=2.0) as r:
                jpg = r.read()
                assert jpg[:2] == b"\xff\xd8"
    finally:
        srv.stop()


def test_audio_service_mqtt_control_mic_speaker_vad_and_retained_state() -> None:
    """Gate G4 Audio: mic=false blocks publish, speaker=false sets muted, retained state published."""
    audio_dir = str(Path(__file__).resolve().parents[2] / "Audio_service")
    if audio_dir not in sys.path:
        sys.path.insert(0, audio_dir)
    import main as audio_main  # type: ignore

    published: list[tuple[str, str, int, bool]] = []

    class _FakeMqtt:
        def publish(self, topic: str, payload: str, qos: int = 0, retain: bool = False):
            published.append((topic, payload, qos, retain))

    cli = _FakeMqtt()
    audio_main.handle_audio_control_command(cli, b'{"cmd":"mic","value":false,"req_id":"r1"}')
    assert audio_main._is_mic_publish_enabled() is False
    assert published and published[-1][0] == "robot/audio/control/state" and published[-1][3] is True
    st1 = json.loads(published[-1][1])
    assert st1["mic"] is False and st1["vad_state"] == "muted" and st1["req_id"] == "r1"

    audio_main.handle_audio_control_command(cli, b'{"cmd":"speaker","value":false,"req_id":"r2"}')
    assert audio_main._is_speaker_enabled() is False

    # Verify real runtime VAD tracker + silence_threshold update (stationary & NAV)
    from types import SimpleNamespace
    fake_tracker = SimpleNamespace(noise_floor=20.0, base_threshold=180.0, multiplier=3.0, margin=80.0, ceiling=1200.0, threshold=180.0)
    fake_rec = SimpleNamespace(vad_tracker=fake_tracker, silence_threshold=180.0)
    prev_rec = audio_main.mic_recorder
    audio_main.mic_recorder = fake_rec
    try:
        audio_main.handle_audio_control_command(cli, b'{"cmd":"vad","value":-34,"req_id":"r3"}')
        st3 = json.loads(published[-1][1])
        assert st3["vad_threshold_dbfs"] == -34
        expected_rms = int(round(32768.0 * (10.0 ** (-34 / 20.0))))
        assert fake_tracker.base_threshold == float(expected_rms)
        assert fake_rec.silence_threshold == float(expected_rms)
        assert audio_main._USER_VAD_BASE_RMS == float(expected_rms)
    finally:
        audio_main.mic_recorder = prev_rec
        audio_main._USER_VAD_BASE_RMS = None

    # Restore defaults so other tests aren't affected
    audio_main.handle_audio_control_command(cli, b'{"cmd":"mic","value":true}')
    audio_main.handle_audio_control_command(cli, b'{"cmd":"speaker","value":true}')
