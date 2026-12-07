from __future__ import annotations

import base64
import json
import sys
import threading
import time
from pathlib import Path

SPINE_DIR = Path(__file__).resolve().parent
if str(SPINE_DIR) not in sys.path:
    sys.path.insert(0, str(SPINE_DIR))

import adam_spine  # noqa: E402
from offline_wav_alert import OfflineWavAlertSender, build_audio_output_packet  # noqa: E402
from self_healing_pi import BreakerStore, PiHealFlags, PiHealFSM  # noqa: E402
from test_adam_spine import FakeSerial  # noqa: E402


class FakeClock:
    def __init__(self, t: float = 1000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def test_p3_final_linkloss_abort_stops_within_1s_and_requires_2s_stable_link(tmp_path):
    fake = FakeSerial()
    flags = PiHealFlags(pi_enable=True, final_linkloss_abort=True, linkloss_hold=True)
    d = adam_spine.AdamSpineDaemon(
        mock=False,
        require_lidar=False,
        obstacle_stop_enabled=False,
        serial_factory=lambda: fake,
        heal_pi_enable=True,
        heal_flags=flags,
        heal_state_path=tmp_path / "heal.json",
    )
    assert d.connect_serial(now=1000.0) is True
    d.dispatch_line('{"type":"boot","boot_id":"b001","state":"IDLE","fault":0}')
    d.status_flags = adam_spine.IMU_VALID_FLAG
    d.require_zero_cmd_after_boot = False

    # Start an active FINAL goal via exact TCP verb "FINAL,<seq>,<gx>,<gy>,<gyaw>" (within 0.50m)
    d.handle_tcp_line("FINAL,5,0.20,0.0,0.0", now=1001.0)
    assert d.final_ctrl.active is True
    fake.tx_bytes.clear()

    # Simulate Laptop TCP link dropped 1.1s ago -> MUST abort FINAL and send "!"
    d._tcp_client_connected = False
    d._tcp_disconnected_since = 1001.0
    d.step_heal_fsm(now=1002.1, dt=0.02)
    assert d.final_ctrl.active is False
    assert b"!" in bytes(fake.tx_bytes)
    assert d._heal_fsm.final_status_label == "ABORTED_LINK_LOSS"
    ev_lines = d.drain_event_lines()
    assert any("FINAL_FAIL,5,link_loss," in ln for ln in ev_lines)

    # Link lost > 3.1s -> HOLD_NO_SUPERVISOR
    d.step_heal_fsm(now=1004.2, dt=0.02)
    assert d._heal_fsm.heal_state == "HOLD_NO_SUPERVISOR"

    # Reconnect: RECOVER_BEGIN keeps HOLD_NO_SUPERVISOR, and RECOVER_END(ok) rejected until >= 2.0s healthy!
    d._tcp_client_connected = True
    d._tcp_disconnected_since = None
    d.step_heal_fsm(now=1005.0, dt=0.02)
    ok_b, _, ep = d._heal_fsm.handle_recover_begin("rb-1", "new", "link_restore")
    assert ok_b is True
    assert d._heal_fsm.heal_state == "HOLD_NO_SUPERVISOR"

    ok_early, code_early, _ = d._heal_fsm.handle_recover_end("re-early", ep, "ok", now=1006.0)
    assert ok_early is False and code_early == "LINK_NOT_STABLE_2S"
    assert d._heal_fsm.heal_state == "HOLD_NO_SUPERVISOR"
    # Transient LINK_NOT_STABLE_2S MUST NOT be cached in cmd_cache (Claude P3 #1)
    assert d._heal_fsm.cmd_cache.get("re-early") is None

    # After >= 2.0s continuous healthy link, RECOVER_END(ok) releases HOLD_NO_SUPERVISOR
    ok_late, code_late, _ = d._heal_fsm.handle_recover_end("re-late", ep, "ok", now=1007.2)
    assert ok_late is True and code_late == "OK"
    assert d._heal_fsm.heal_state == "NORMAL"


def test_p3_face_turn_linkloss_abort_stops_within_1s(tmp_path):
    fake = FakeSerial()
    flags = PiHealFlags(pi_enable=True, final_linkloss_abort=True, linkloss_hold=True)
    d = adam_spine.AdamSpineDaemon(
        mock=False,
        require_lidar=False,
        obstacle_stop_enabled=False,
        serial_factory=lambda: fake,
        heal_pi_enable=True,
        heal_flags=flags,
        heal_state_path=tmp_path / "heal.json",
    )
    assert d.connect_serial(now=1000.0) is True
    d.dispatch_line('{"type":"boot","boot_id":"b001","state":"IDLE","fault":0}')
    d.status_flags = adam_spine.IMU_VALID_FLAG
    d.require_zero_cmd_after_boot = False
    d.update_reflex(1.50, now=1001.0)
    d.handle_tcp_line("FACE_TURN,7,0.35", now=1001.0)
    assert d.face_ctrl.active is True
    fake.tx_bytes.clear()

    d._tcp_client_connected = False
    d._tcp_disconnected_since = 1001.0
    d.step_heal_fsm(now=1002.2, dt=0.02)
    assert d.face_ctrl.active is False
    assert b"!" in bytes(fake.tx_bytes)
    assert d._heal_fsm.final_status_label == "ABORTED_LINK_LOSS"


def test_p3_unexpected_reboot_detected_on_recent_motion_but_not_after_120s_idle_unplug(tmp_path):
    # Case A: power cut within 30s of motion -> HARD_STOP + pi:unexpected_reboot OPEN
    store_a = BreakerStore(tmp_path / "heal_a.json")
    clk_a = FakeClock(1000.0)
    wall_a = FakeClock(2000.0)
    fsm_a = PiHealFSM(boot_id="bootA1", flags=PiHealFlags(pi_enable=True), store=store_a, clock=clk_a, wall_clock=wall_a)
    fsm_a.step_timers(moving_cmd=True, d_dist_m=0.1, d_yaw_rad=0.0, standstill_s=0.0)
    assert fsm_a.flush_store_unlocked() is True
    # 20s later power cut (alive_ts - had_motion_ts <= 60s)
    clk_a.advance(20.0)
    wall_a.advance(20.0)
    fsm_a.step_timers(moving_cmd=False, d_dist_m=0.0, d_yaw_rad=0.0, standstill_s=20.0)
    assert fsm_a.flush_store_unlocked() is True
    fsm_a_reboot = PiHealFSM(boot_id="bootA2", flags=PiHealFlags(pi_enable=True), store=store_a)
    assert fsm_a_reboot.heal_state == "HARD_STOP"
    assert fsm_a_reboot.breakers.state("pi:unexpected_reboot") == "OPEN"

    # Case B (Claude P3 #2): robot moves, then stands still 120s, then user unplugs Pi -> MUST NOT trip HARD!
    store_b = BreakerStore(tmp_path / "heal_b.json")
    clk_b = FakeClock(1000.0)
    wall_b = FakeClock(2000.0)
    fsm_b = PiHealFSM(boot_id="bootB1", flags=PiHealFlags(pi_enable=True), store=store_b, clock=clk_b, wall_clock=wall_b)
    fsm_b.step_timers(moving_cmd=True, d_dist_m=0.2, d_yaw_rad=0.0, standstill_s=0.0)
    fsm_b.flush_store_unlocked()
    # Stop moving and stay idle for 120s (periodic alive_ts flushes every 15s)
    for _ in range(8):
        clk_b.advance(15.0)
        wall_b.advance(15.0)
        fsm_b.step_timers(moving_cmd=False, d_dist_m=0.0, d_yaw_rad=0.0, standstill_s=15.0)
        fsm_b.flush_store_unlocked()
    fsm_b_reboot = PiHealFSM(boot_id="bootB2", flags=PiHealFlags(pi_enable=True), store=store_b)
    assert fsm_b_reboot.heal_state == "NORMAL"
    assert fsm_b_reboot.breakers.state("pi:unexpected_reboot") == "CLOSED"


def test_p3_offline_wav_packet_matches_audio_service_contract_and_retries_same_msg_id():
    wav_bytes = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 32
    sent_packets: list[tuple[str, bytes]] = []
    clk = FakeClock(200.0)

    sender: OfflineWavAlertSender | None = None

    def _pub(topic: str, payload: bytes) -> bool:
        sent_packets.append((topic, payload))
        # Verify exact Audio_service/main.py:850-873 JSON contract
        obj = json.loads(payload.decode("utf-8"))
        assert isinstance(obj.get("message_id"), str) and obj["message_id"]
        assert str(obj.get("format", "")).strip().lower() == "wav"
        assert int(obj.get("seq", 0)) >= 1
        assert isinstance(obj.get("timestamp"), (int, float))
        decoded = base64.b64decode(obj["audio_b64"], validate=True)
        assert decoded == wav_bytes and decoded.startswith(b"RIFF")

        # Simulate ACK 'queued' arriving on 2nd retry
        if len(sent_packets) == 2 and sender is not None:
            threading.Timer(
                0.01,
                lambda: sender.on_ack_message(
                    json.dumps({"message_id": obj["message_id"], "status": "queued"}).encode("utf-8")
                ),
            ).start()
        return True

    sender = OfflineWavAlertSender(_pub, clock=clk, ack_timeout_s=0.05, max_retries=3, min_interval_s=60.0)
    ok, code, msg_id = sender.send_wav_bytes(wav_bytes)
    assert ok is True and code == "QUEUED" and msg_id
    assert len(sent_packets) == 2
    # Retry MUST reuse the EXACT same message_id (Audio_service dedup contract!)
    id1 = json.loads(sent_packets[0][1].decode("utf-8"))["message_id"]
    id2 = json.loads(sent_packets[1][1].decode("utf-8"))["message_id"]
    assert id1 == id2 == msg_id

    # Rate-limited within 60s
    assert sender.send_wav_bytes(wav_bytes)[0:2] == (False, "RATE_LIMITED")


def test_p3_offline_wav_never_fires_on_cold_boot_and_backs_off_30s_5m_30m(tmp_path):
    wav_file = tmp_path / "offline_alert.wav"
    wav_file.write_bytes(b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 32)
    called = threading.Event()
    calls: list[str] = []

    class FakeSender:
        def send_wav_file(self, path):
            calls.append(str(path))
            called.set()
            return True, "QUEUED", "m1"

    flags = PiHealFlags(pi_enable=True, linkloss_hold=True)
    d = adam_spine.AdamSpineDaemon(
        mock=True,
        require_lidar=False,
        obstacle_stop_enabled=False,
        heal_pi_enable=True,
        heal_flags=flags,
        heal_state_path=tmp_path / "heal.json",
        offline_wav_path=wav_file,
        offline_wav_sender=FakeSender(),
    )

    # 1. Cold boot with Laptop NEVER connected -> must NOT fire even after 120s (Claude P3 #3)
    d._tcp_client_connected = False
    d._tcp_disconnected_since = 1000.0
    d.step_heal_fsm(now=1120.0, dt=0.02)
    time.sleep(0.05)
    assert len(calls) == 0

    # 2. Laptop connects once with active trip, then disconnects -> fires once at 31s, NOT at 95s/150s, 2nd at 301s
    d._tcp_client_connected = True
    d._tcp_disconnected_since = None
    d._heal_fsm.lease_active = True
    d.step_heal_fsm(now=1125.0, dt=0.02)

    d._tcp_client_connected = False
    d._tcp_disconnected_since = 1130.0
    d.step_heal_fsm(now=1161.0, dt=0.02)
    assert called.wait(timeout=1.0)
    assert len(calls) == 1

    # At +95s and +150s -> still before 300s backoff, must NOT fire again
    d.step_heal_fsm(now=1225.0, dt=0.02)
    d.step_heal_fsm(now=1280.0, dt=0.02)
    time.sleep(0.05)
    assert len(calls) == 1

    # At +331s (30s + 5 min) -> fires 2nd time
    called.clear()
    d.step_heal_fsm(now=1461.0, dt=0.02)
    assert called.wait(timeout=1.0)
    assert len(calls) == 2


def test_tcp_disconnect_marks_aborted_link_loss_when_final_active(tmp_path):
    """Live hardware regression: _on_tcp_client_disconnected() must latch ABORTED_LINK_LOSS."""
    fake = FakeSerial()
    flags = PiHealFlags(pi_enable=True, final_linkloss_abort=True, linkloss_hold=True)
    d = adam_spine.AdamSpineDaemon(
        mock=False,
        require_lidar=False,
        obstacle_stop_enabled=False,
        serial_factory=lambda: fake,
        heal_pi_enable=True,
        heal_flags=flags,
        heal_state_path=tmp_path / "heal.json",
    )
    assert d.connect_serial(now=1000.0) is True
    d.final_ctrl.start(seq=99, gx=0.0, gy=0.0, gyaw=2.5, cur_x=0.0, cur_y=0.0, cur_yaw=0.0, now=1000.0)
    assert d.final_ctrl.active is True

    d._on_tcp_client_disconnected()

    assert d.final_ctrl.active is False
    assert d._heal_fsm.final_status_label == "ABORTED_LINK_LOSS"
    assert d.target_w_l == 0.0 and d.target_w_r == 0.0
    assert d._last_heal_emit_time == -1e9
