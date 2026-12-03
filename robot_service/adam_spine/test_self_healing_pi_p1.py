from __future__ import annotations

import json
import math
import sys
from pathlib import Path

SPINE_DIR = Path(__file__).resolve().parent
if str(SPINE_DIR) not in sys.path:
    sys.path.insert(0, str(SPINE_DIR))

from self_healing_pi import (  # noqa: E402
    BreakerBank,
    BreakerStore,
    CmdIdCache,
    FaultClassifier,
    LidarRecoveryLadder,
    PiHealFlags,
    PiHealFSM,
    SettleVerifier,
    verify_distinct_usb_path,
)


class FakeClock:
    def __init__(self, t: float = 1000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


# ---- Task 1a: FaultClassifier, BreakerBank, BreakerStore ----


def test_fault_classifier_all_11_esp_codes_and_modifiers():
    fc = FaultClassifier()
    assert fc.classify_esp_fault(1) == ("esp:WATCHDOG", "SOFT", None)
    assert fc.classify_esp_fault(2) == ("esp:DEADLINE", "SOFT", None)
    assert fc.classify_esp_fault(3) == ("esp:STALL1", "AMBIGUOUS", None)
    assert fc.classify_esp_fault(4) == ("esp:STALL2", "AMBIGUOUS", None)
    assert fc.classify_esp_fault(5) == ("esp:POLARITY", "HARD", None)
    assert fc.classify_esp_fault(6) == ("esp:DIVERGENCE", "AMBIGUOUS", None)
    assert fc.classify_esp_fault(7) == ("esp:TIMING", "SOFT", None)
    assert fc.classify_esp_fault(8) == ("esp:CONFIG", "SW_DEFECT", None)
    assert fc.classify_esp_fault(9) == ("esp:TIMER", "HARD", None)
    assert fc.classify_esp_fault(10) == ("esp:BOTH_PULSES_LOST", "HARD", None)
    assert fc.classify_esp_fault(11) == ("esp:VEL_REVERSAL", "AMBIGUOUS", None)

    # Undervoltage within +-10s upgrades WATCHDOG/TIMING to HARD
    assert fc.classify_esp_fault(1, undervoltage_recent_s=4.0) == ("esp:WATCHDOG", "HARD", "undervoltage_coincident")
    assert fc.classify_esp_fault(7, undervoltage_recent_s=10.0) == ("esp:TIMING", "HARD", "undervoltage_coincident")
    assert fc.classify_esp_fault(1, undervoltage_recent_s=15.0) == ("esp:WATCHDOG", "SOFT", None)

    # STALL with LiDAR < 0.25m adds collision_suspected note
    assert fc.classify_esp_fault(3, lidar_front_m=0.20) == ("esp:STALL1", "AMBIGUOUS", "collision_suspected")
    assert fc.classify_esp_fault(4, lidar_front_m=0.35) == ("esp:STALL2", "AMBIGUOUS", None)


def test_breaker_bank_budgets_no_auto_half_open_and_backward_clock():
    mono = FakeClock(100.0)
    wall = FakeClock(1_700_000_000.0)
    bb = BreakerBank(clock=mono, wall_clock=wall, boot_id="a1b2c3d4")

    # HARD opens immediately on first hit
    bb.record_fault("esp:BOTH_PULSES_LOST", "HARD")
    assert bb.state("esp:BOTH_PULSES_LOST") == "OPEN"

    # Even after 1 hour, OPEN NEVER auto half-opens (B3)
    mono.advance(3600.0)
    wall.advance(3600.0)
    assert bb.state("esp:BOTH_PULSES_LOST") == "OPEN"

    # ACK rejected if active HARD condition remains (m4)
    ok, code = bb.ack_and_resume("esp:BOTH_PULSES_LOST", hard_active=True)
    assert ok is False and code == "HARD_CONDITION_ACTIVE"
    assert bb.state("esp:BOTH_PULSES_LOST") == "OPEN"

    # ACK transitions OPEN -> HALF_OPEN (NOT CLOSED)
    ok, code = bb.ack_and_resume("esp:BOTH_PULSES_LOST", hard_active=False)
    assert ok is True and code == "OK"
    assert bb.state("esp:BOTH_PULSES_LOST") == "HALF_OPEN"

    # SOFT allows 3 hits in 10 min; 4th opens
    for _ in range(3):
        bb.record_fault("esp:WATCHDOG", "SOFT")
    assert bb.state("esp:WATCHDOG") == "CLOSED"

    # Backward clock jump (no RTC): wall moves backwards 1000s -> events MUST NOT expire early!
    wall.advance(-1000.0)
    bb.record_fault("esp:WATCHDOG", "SOFT")
    assert bb.state("esp:WATCHDOG") == "OPEN"


def test_breaker_bank_global_limit_6_in_30min():
    mono = FakeClock(10.0)
    wall = FakeClock(2_000_000.0)
    bb = BreakerBank(clock=mono, wall_clock=wall, boot_id="11223344")
    keys = ["esp:WATCHDOG", "esp:DEADLINE", "esp:TIMING", "serial:esp", "lidar:stale", "esp:WATCHDOG"]
    for k in keys:
        bb.record_fault(k, "SOFT")
    assert bb.state("global") == "CLOSED"
    bb.record_fault("esp:DEADLINE", "SOFT")  # 7th > 6
    assert bb.state("global") == "OPEN"


def test_breaker_store_atomic_persist_and_corrupt_recovery(tmp_path):
    store_path = tmp_path / "heal_state.json"
    store = BreakerStore(store_path)

    ok, err = store.save({"boot_id": "a1b2c3d4", "epoch_counter": 5, "clean_shutdown": True, "breakers": {}})
    assert ok is True and err is None
    data, corrupt, err2 = store.load()
    assert corrupt is False and err2 is None
    assert data is not None and data["epoch_counter"] == 5

    # Corrupt file -> renamed to .corrupt and flagged
    store_path.write_text("{not valid json!!!", encoding="utf-8")
    data2, corrupt2, _ = store.load()
    assert data2 is None and corrupt2 is True
    assert (tmp_path / "heal_state.json.corrupt").exists()


# ---- Task 1b: SettleVerifier, CmdIdCache, LidarRecoveryLadder ----


def test_settle_verifier_ignores_standstill_and_requires_motion_plus_travel():
    clk = FakeClock(0.0)
    sv = SettleVerifier(clock=clk, min_motion_s=5.0, min_dist_m=0.30, min_yaw_rad=math.radians(30.0))
    sv.start("esp:WATCHDOG", "SOFT")

    # 10s of standstill does NOT pass
    for _ in range(10):
        clk.advance(1.0)
        assert sv.update(moving_cmd=False, d_dist_m=0.0, d_yaw_rad=0.0) == "PENDING"
    assert sv.motion_s == 0.0

    # 5s of motion with only 0.10m travel -> still PENDING
    for _ in range(5):
        clk.advance(1.0)
        assert sv.update(moving_cmd=True, d_dist_m=0.02, d_yaw_rad=0.0) == "PENDING"

    # Reaches >= 0.30m -> PASSED
    clk.advance(1.0)
    assert sv.update(moving_cmd=True, d_dist_m=0.25, d_yaw_rad=0.0) == "PASSED"


def test_settle_verifier_passes_with_in_place_30_deg_rotation():
    clk = FakeClock(0.0)
    sv = SettleVerifier(clock=clk)
    sv.start("esp:WATCHDOG", "SOFT")
    for _ in range(5):
        clk.advance(1.0)
        st = sv.update(moving_cmd=True, d_dist_m=0.0, d_yaw_rad=math.radians(7.0))
    assert st == "PASSED"


def test_cmd_id_cache_evicts_after_64_entries():
    cache = CmdIdCache(maxlen=64)
    for i in range(65):
        cache.put(f"cmd-{i}", (True, "OK", f"boot-{i:04d}"))
    assert cache.get("cmd-0") is None
    assert cache.get("cmd-1") == (True, "OK", "boot-0001")
    assert cache.get("cmd-64") == (True, "OK", "boot-0064")


def test_lidar_recovery_ladder_and_usb_path_distinct_guard():
    clk = FakeClock(0.0)
    lad = LidarRecoveryLadder(clock=clk, reopen_after_s=3.0, usb_reset_after_s=8.0, hw_fail_after_s=20.0, fresh_hold_s=3.0)

    assert lad.step(lidar_down=True, lidar_fresh_s=0.0) == ("STALE", None)
    clk.advance(3.1)
    assert lad.step(lidar_down=True, lidar_fresh_s=0.0) == ("REOPENING", "reopen")
    clk.advance(5.0)  # total 8.1s
    assert lad.step(lidar_down=True, lidar_fresh_s=0.0) == ("USB_RESET", "usb_reset")
    clk.advance(12.0)  # total 20.1s
    assert lad.step(lidar_down=True, lidar_fresh_s=0.0) == ("HW_FAIL", None)

    assert verify_distinct_usb_path("/dev/serial/by-path/pci-0:1.1", "/dev/serial/by-path/pci-0:1.2") is True
    assert verify_distinct_usb_path("/dev/serial/by-path/pci-0:1.1", "/dev/serial/by-path/pci-0:1.1") is False
    assert verify_distinct_usb_path("", "/dev/serial/by-path/pci-0:1.2") is False


# ---- Task 1c: PiHealFSM ----


def test_pi_heal_fsm_try_clear_blocks_manual_estop_and_ambiguous_when_flag_off(tmp_path):
    clk = FakeClock(100.0)
    wall = FakeClock(1_700_000_000.0)
    fsm = PiHealFSM(
        boot_id="a1b2c3d4",
        flags=PiHealFlags(
            pi_enable=True,
            split_reset=True,
            block_raw_clear=True,
            autoclear_soft=True,
            standalone_release=False,
            allow_ambiguous=False,
            power_hard=False,
        ),
        store=BreakerStore(tmp_path / "heal.json"),
        clock=clk,
        wall_clock=wall,
    )
    fsm.on_esp_fault(1)  # WATCHDOG (SOFT)
    clk.advance(3.0)

    # manual_estop blocks auto clear!
    ok, code = fsm.try_clear(
        origin="auto",
        epoch=fsm.recovery_epoch,
        manual_estop=True,
        serial_alive=True,
        standstill_s=2.0,
        final_or_face_active=False,
    )
    assert ok is False and code == "MANUAL_ESTOP_LATCHED"

    # AMBIGUOUS blocked when allow_ambiguous=False
    fsm.on_esp_fault(3)  # STALL1
    ok2, code2 = fsm.try_clear(
        origin="auto",
        epoch=fsm.recovery_epoch,
        manual_estop=False,
        serial_alive=True,
        standstill_s=2.0,
        final_or_face_active=False,
    )
    assert ok2 is False and code2 == "AMBIGUOUS_DISABLED"


def test_pi_heal_fsm_cmd_id_dedup_and_standalone_rejects_recover(tmp_path):
    clk = FakeClock(100.0)
    wall = FakeClock(1_700_000_000.0)
    fsm = PiHealFSM(
        boot_id="a1b2c3d4",
        flags=PiHealFlags(pi_enable=True, standalone_release=False),
        store=BreakerStore(tmp_path / "heal.json"),
        clock=clk,
        wall_clock=wall,
    )
    r1 = fsm.handle_recover_begin("cmd-dup", "new", "nav_aborted")
    r2 = fsm.handle_recover_begin("cmd-dup", "new", "nav_aborted")
    assert r1 == r2
    assert r1[0] is True and r1[2].startswith("a1b2c3d4-")
    assert fsm.epoch_counter == 1  # did NOT mint a second epoch!

    # Standalone mode rejects RECOVER_BEGIN with STANDALONE_MODE
    fsm_sa = PiHealFSM(
        boot_id="a1b2c3d4",
        flags=PiHealFlags(pi_enable=True, standalone_release=True),
        store=BreakerStore(tmp_path / "heal2.json"),
        clock=clk,
        wall_clock=wall,
    )
    ok_sa, code_sa, _ = fsm_sa.handle_recover_begin("cmd-9", "new", "nav_aborted")
    assert ok_sa is False and code_sa == "STANDALONE_MODE"


def test_pi_heal_fsm_corrupt_store_boots_conservative_and_unwritable_store_disables_autoclear(tmp_path):
    p = tmp_path / "heal.json"
    p.write_text("CORRUPT{{{", encoding="utf-8")
    clk = FakeClock(100.0)
    fsm = PiHealFSM(
        boot_id="a1b2c3d4",
        flags=PiHealFlags(pi_enable=True, autoclear_soft=True),
        store=BreakerStore(p),
        clock=clk,
        wall_clock=clk,
    )
    assert fsm.breakers.state("global") == "HALF_OPEN"

    # Unwritable store -> store_error set, auto-clear disabled fail-closed
    class FailingStore(BreakerStore):
        def save(self, data):
            return False, "PermissionError: /var/lib/adam"

    fsm2 = PiHealFSM(
        boot_id="a1b2c3d4",
        flags=PiHealFlags(pi_enable=True, autoclear_soft=True),
        store=FailingStore(tmp_path / "no_perm.json"),
        clock=clk,
        wall_clock=clk,
    )
    fsm2.on_esp_fault(1)
    fsm2.flush_store_unlocked()
    assert fsm2.store_error is not None
    clk.advance(5.0)
    ok, code = fsm2.try_clear(
        origin="auto",
        epoch=fsm2.recovery_epoch,
        manual_estop=False,
        serial_alive=True,
        standstill_s=2.0,
        final_or_face_active=False,
    )
    assert ok is False and code == "STORE_UNWRITABLE"


def test_auto_clear_validates_epoch_and_raw_clear_without_fault_returns_no_fault(tmp_path):
    clk = FakeClock(100.0)
    fsm = PiHealFSM(
        boot_id="a1b2c3d4",
        flags=PiHealFlags(pi_enable=True, block_raw_clear=True, autoclear_soft=True),
        store=BreakerStore(tmp_path / "heal3.json"),
        clock=clk,
        wall_clock=clk,
    )
    # Raw CLEAR when no fault -> NO_FAULT, must NOT touch esp:WATCHDOG breaker
    ok0, code0 = fsm.try_clear(
        origin="raw_legacy",
        epoch=fsm.recovery_epoch,
        manual_estop=False,
        serial_alive=True,
        standstill_s=2.0,
        final_or_face_active=False,
    )
    assert ok0 is False and code0 == "NO_FAULT"
    assert fsm.breakers.snapshot().get("esp:WATCHDOG") is None

    # Trigger WATCHDOG -> epoch a1b2c3d4-0001
    fsm.on_esp_fault(1)
    # Wrong boot_id rejected
    ok1, code1 = fsm.try_clear(
        origin="auto",
        epoch="deadbeef-0001",
        manual_estop=False,
        serial_alive=True,
        standstill_s=2.0,
        final_or_face_active=False,
    )
    assert ok1 is False and code1 == "STALE_BOOT_ID"

    # Older counter rejected
    ok2, code2 = fsm.try_clear(
        origin="auto",
        epoch="a1b2c3d4-0000",
        manual_estop=False,
        serial_alive=True,
        standstill_s=2.0,
        final_or_face_active=False,
    )
    assert ok2 is False and code2 == "STALE_EPOCH"
