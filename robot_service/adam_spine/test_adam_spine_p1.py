from __future__ import annotations

import json
import sys
from pathlib import Path

SPINE_DIR = Path(__file__).resolve().parent
if str(SPINE_DIR) not in sys.path:
    sys.path.insert(0, str(SPINE_DIR))

import adam_spine  # noqa: E402
from self_healing_pi import BreakerStore, PiHealFlags  # noqa: E402
from test_adam_spine import FakeSerial  # noqa: E402

GOLDEN_FIXTURE = SPINE_DIR / "tests" / "fixtures" / "p0_golden_dae927d.json"


def _make_p1_daemon(tmp_path: Path, flags: PiHealFlags):
    fake = FakeSerial()
    d = adam_spine.AdamSpineDaemon(
        mock=False,
        require_lidar=False,
        obstacle_stop_enabled=False,
        serial_factory=lambda: fake,
        heal_pi_enable=flags.pi_enable,
        heal_flags=flags,
        heal_state_path=tmp_path / "heal_state.json",
    )
    assert d.connect_serial(now=1000.0) is True
    d.dispatch_line('{"type":"boot","boot_id":"b001","state":"IDLE","fault":0}')
    fake.tx_bytes.clear()
    return d, fake


def test_p1_golden_replay_with_only_pi_enable_matches_dae927d_serial_and_events(tmp_path):
    expected = json.loads(GOLDEN_FIXTURE.read_text(encoding="utf-8"))
    fake = FakeSerial()
    d = adam_spine.AdamSpineDaemon(
        mock=False,
        require_lidar=False,
        obstacle_stop_enabled=False,
        serial_factory=lambda: fake,
        heal_pi_enable=True,
        heal_flags=PiHealFlags(pi_enable=True),
        heal_state_path=tmp_path / "heal_state.json",
    )
    assert d.connect_serial(now=1000.0) is True
    d.dispatch_line('{"type":"boot","boot_id":"b001","state":"IDLE","fault":0}')
    d.handle_tcp_line("CMD,0.0,0.0", now=1000.10)
    d.step_once(now=1000.12, dt=0.02)
    d.handle_tcp_line("CMD,1.2,1.2", now=1000.14)
    d.step_once(now=1000.16, dt=0.02)
    d.handle_tcp_line("ESTOP", now=1000.20)
    d.step_once(now=1000.22, dt=0.02)
    d.handle_tcp_line("RESET_ESTOP", now=1000.30)
    d.step_once(now=1000.32, dt=0.02)
    d.handle_tcp_line("FACE_TURN,7,0.30", now=1000.40)
    d.handle_tcp_line("FACE_CANCEL", now=1000.45)

    assert fake.tx_bytes.decode("utf-8", errors="replace") == expected["serial_tx"]
    assert d.drain_event_lines() == expected["event_lines"]


def test_split_reset_and_ack_and_resume_unlatches_hard_fault_without_deadlock(tmp_path):
    flags = PiHealFlags(pi_enable=True, split_reset=True, block_raw_clear=True)
    d, fake = _make_p1_daemon(tmp_path, flags)

    # Trigger HARD fault (BOTH_PULSES_LOST = 10) + manual ESTOP
    d.esp_state = "FAULT"
    d.esp_fault = 10
    d._heal_fsm.on_esp_fault(10)
    d.handle_tcp_line("ESTOP", now=1001.0)
    fake.tx_bytes.clear()

    # Raw CLEAR must be blocked while manual_estop=True
    d.handle_tcp_line("CLEAR", now=1001.5)
    assert b"CLEAR" not in bytes(fake.tx_bytes)

    # RESET_ESTOP opens manual_estop, does NOT send CLEAR because breaker is OPEN
    d.handle_tcp_line("RESET_ESTOP,c1,CDT14", now=1002.0)
    assert d.manual_estop is False
    assert b"CLEAR" not in bytes(fake.tx_bytes)
    acks = [ln for ln in d.drain_heal_lines() if ln.startswith("HEAL_ACK,c1,")]
    assert len(acks) == 1 and ",0,BREAKER_OPEN_NEED_ACK," in acks[0]

    # Now human sends ACK_AND_RESUME -> breaker HALF_OPEN AND sends CLEAR to ESP32!
    d._standstill_since = 999.0
    d.handle_tcp_line("ACK_AND_RESUME,c2,*,CDT14", now=1003.0)
    assert b"CLEAR\n" in bytes(fake.tx_bytes)
    assert d._heal_fsm.breakers.state("esp:BOTH_PULSES_LOST") == "HALF_OPEN"
    acks2 = [ln for ln in d.drain_heal_lines() if ln.startswith("HEAL_ACK,c2,")]
    assert len(acks2) == 1 and ",1,OK," in acks2[0]


def test_lease_mirror_persists_immediately_to_store(tmp_path):
    store_path = tmp_path / "heal_state.json"
    flags = PiHealFlags(pi_enable=True)
    d, _fake = _make_p1_daemon(tmp_path, flags)

    d.handle_tcp_line("LEASE_MIRROR,1", now=1001.0)
    data = json.loads(store_path.read_text(encoding="utf-8"))
    assert data["lease_active"] is True

    d.handle_tcp_line("LEASE_MIRROR,0", now=1002.0)
    data2 = json.loads(store_path.read_text(encoding="utf-8"))
    assert data2["lease_active"] is False


def test_step_heal_fsm_autoclears_soft_watchdog_in_standalone_and_blocks_on_open_breaker(tmp_path):
    flags = PiHealFlags(pi_enable=True, autoclear_soft=True, standalone_release=True)
    d, fake = _make_p1_daemon(tmp_path, flags)

    # Inject SOFT WATCHDOG fault (1) with standstill >= 1.0s
    d.esp_state = "FAULT"
    d.esp_fault = 1
    d._standstill_since = 995.0
    sent = d.step_heal_fsm(now=1000.0, dt=0.02)
    assert sent is True
    assert b"CLEAR\n" in bytes(fake.tx_bytes)
    assert d._heal_fsm.heal_state == "CLEARING"

    # Motion is blocked while CLEARING/HOLD
    d.handle_tcp_line("CMD,1.0,1.0", now=1000.01)
    assert d.resolve_command(now=1000.02) == (0.0, 0.0)


def test_e2e_human_reset_after_stall_allows_nonzero_cmd_to_serial(tmp_path):
    """Claude P1 #1 & #2: STALL -> human RESET_ESTOP -> robot MUST move on non-zero CMD (both split_reset=True/False)."""
    for split in (True, False):
        flags = PiHealFlags(
            pi_enable=True,
            split_reset=split,
            autoclear_soft=True,
            standalone_release=True,
        )
        d, fake = _make_p1_daemon(tmp_path / f"split_{split}", flags)
        d.esp_state = "FAULT"
        d.esp_fault = 3  # STALL1 (AMBIGUOUS, 1st hit -> breaker still CLOSED, state=HOLD)
        d._standstill_since = 995.0
        d.step_heal_fsm(now=1000.0, dt=0.02)
        assert d._heal_fsm.heal_state == "HOLD"

        # Human presses RESET_ESTOP
        d.handle_tcp_line("RESET_ESTOP,c-rst,CDT14", now=1001.0)
        assert b"CLEAR\n" in bytes(fake.tx_bytes)
        # Simulate ESP32 reporting IDLE/fault=0 after CLEAR
        d.esp_state = "IDLE"
        d.esp_fault = 0
        d._heal_fsm.on_esp_fault(0)
        assert d._heal_fsm.heal_state == "PROBATION"

        # Non-zero CMD MUST now pass resolve_command and reach serial!
        fake.tx_bytes.clear()
        d.handle_tcp_line("CMD,1.2,1.2", now=1001.1)
        wl, wr = d.resolve_command(now=1001.12)
        assert abs(wl) > 0.5 and abs(wr) > 0.5
        d.step_once(now=1001.12, dt=0.02)
        assert b"VEL" in bytes(fake.tx_bytes)


def test_slow_store_fsync_never_blocks_estop(tmp_path):
    """Claude P1 #3: 0.5s disk save must run outside self._lock so ESTOP completes in < 50ms."""
    import threading
    import time

    started = threading.Event()

    class SlowStore(BreakerStore):
        def save(self, data):
            started.set()
            time.sleep(0.5)
            return super().save(data)

    flags = PiHealFlags(pi_enable=True, split_reset=True)
    d, _fake = _make_p1_daemon(tmp_path, flags)
    d._heal_fsm._store = SlowStore(tmp_path / "slow.json")
    d._heal_fsm.mark_dirty()

    t_flush = threading.Thread(target=d.flush_heal_store, kwargs={"force": True}, daemon=True)
    t_flush.start()
    assert started.wait(timeout=1.0)

    t0 = time.monotonic()
    d.handle_tcp_line("ESTOP", now=1005.0)
    elapsed_ms = (time.monotonic() - t0) * 1000.0
    assert d.manual_estop is True
    assert elapsed_ms < 50.0, f"ESTOP took {elapsed_ms:.1f}ms while store save was running!"
    t_flush.join(timeout=2.0)


def test_power_hard_and_lidar_recover_flags_wired_into_daemon(tmp_path):
    """Claude P1 #4: both ADAM_HEAL_POWER_HARD and ADAM_HEAL_LIDAR_RECOVER are live-wired."""
    flags = PiHealFlags(pi_enable=True, power_hard=True, lidar_recover=True)
    d, _fake = _make_p1_daemon(tmp_path, flags)

    # Wire check 1: power_hard via tick_heal_telemetry
    d._latest_power_raw = {"undervoltage_now": True, "throttled_hex": "0x50001", "undervoltage_occurred": True}
    d._power_monitor._uv_since = -10.0  # already > 1.0s
    d.tick_heal_telemetry(now=1010.0)
    assert d._heal_fsm.breakers.state("power:undervoltage") == "OPEN"

    # Wire check 2: lidar_recover via step_heal_fsm (L1/L3: down 3.5s -> healthy 60s -> brief blip 0.3s MUST be STALE, not HW_FAIL)
    d.lidar_down = True
    d._heal_fsm.lidar_ladder._down_since = d._heal_fsm._clock() - 3.5
    d.step_heal_fsm(now=1011.0, dt=0.02)
    assert d._lidar_reopen_requested.is_set() is True
    assert d._heal_fsm.lidar_ladder.state == "REOPENING"

    # Healthy continuously for 60s -> ladder resets cleanly to OK
    d.lidar_down = False
    d.step_heal_fsm(now=1012.0, dt=0.02)
    d.step_heal_fsm(now=1072.0, dt=0.02)
    assert d._heal_fsm.lidar_ladder.state == "OK"

    # Brief 0.3s blip -> must be STALE, NOT HW_FAIL!
    d.lidar_down = True
    d.step_heal_fsm(now=1072.3, dt=0.02)
    assert d._heal_fsm.lidar_ladder.state == "STALE"
    assert d._heal_fsm.breakers.state("lidar:hw_fail") == "CLOSED"


def test_recover_begin_new_sync_flush_slow_store_never_blocks_estop(tmp_path):
    """Claude P2 note: RECOVER_BEGIN,new flushes epoch_counter outside self._lock so ESTOP stays < 50ms."""
    import threading
    import time

    started = threading.Event()

    class SlowStore(BreakerStore):
        def save(self, data):
            started.set()
            time.sleep(0.5)
            return super().save(data)

    flags = PiHealFlags(pi_enable=True, split_reset=True)
    d, _fake = _make_p1_daemon(tmp_path, flags)
    d._heal_fsm._store = SlowStore(tmp_path / "slow_ep.json")

    t_rb = threading.Thread(
        target=d.handle_tcp_line,
        args=("RECOVER_BEGIN,c-ep,new,nav_aborted",),
        kwargs={"now": 1005.0},
        daemon=True,
    )
    t_rb.start()
    assert started.wait(timeout=1.0)

    t0 = time.monotonic()
    d.handle_tcp_line("ESTOP", now=1005.1)
    elapsed_ms = (time.monotonic() - t0) * 1000.0
    assert d.manual_estop is True
    assert elapsed_ms < 50.0, f"ESTOP took {elapsed_ms:.1f}ms during RECOVER_BEGIN,new flush!"
    t_rb.join(timeout=2.0)
