# ADAM Self-Healing Phase P1 (Tier-1 Pi 5 Core + ACK UI + Supervisor Shadow) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement Phase P1 of ADAM's Self-Healing system — full Tier-1 Pi 5 fault classification, persistent circuit breakers, `SettleVerifier` probation, `try_clear` safety gate, LiDAR recovery ladder, `/adam/heal/cmd` bridge channel, Dashboard ACK UI, and `adam-supervisor` shadow daemon — while preserving 100% byte-identical baseline `dae927d` when all flags are `false`.

**Architecture:** All Tier-1 state machines live as pure, IO-free Python classes in `robot_service/adam_spine/self_healing_pi.py` (with injected clock & atomic `BreakerStore`). `adam_spine.py` wires `PiHealFSM` behind independent P1 flags. `adam_spine_bridge.py` adds `/adam/heal/cmd` → TCP → `/adam/heal/ack` gated by `HEAL,` handshake. `cdt14_dashboard` exposes `POST /api/heal/ack` and a sticky red banner + ACK button for `OPEN` breakers. `cdt14_dashboard/supervisor/` runs as an independent shadow process (`adam-supervisor.service`) logging recommended actions without acting.

**Tech Stack:** Python 3.12 (`pytest`, `FastAPI`, `paho-mqtt`, `rclpy` optional in unit tests), Vanilla JS/HTML (`cdt14_dashboard/static/`), Linux `systemd`.

**Spec:** [docs/superpowers/specs/2026-12-03-adam-self-healing-design.md](../../specs/2026-12-03-adam-self-healing-design.md) (Rev 3 — Claude PASS)

## Global Constraints
- **Pi 5 is the sole authority to send `CLEAR` to ESP32**, always via `PiHealFSM.try_clear(origin, epoch)`.
- `manual_estop == True` blocks EVERY non-human clear path with zero exceptions.
- `OPEN` breakers NEVER auto half-open; ONLY human `ACK_AND_RESUME` transitions `OPEN -> HALF_OPEN` (and rejects if `manual_estop` or any active HARD condition remains).
- **Cross-host mutual exclusion (`STANDALONE_RELEASE` on Pi vs `SUPERVISOR_ACT` on Laptop):** Pi advertises active flags in `HEAL` `"flags": {...}`; Pi rejects `RECOVER_*` with `STANDALONE_MODE` when `standalone_release=true`; Supervisor refuses to ACT and logs error if Pi reports `standalone_release=true`.
- **Power HARD gate (`ADAM_HEAL_POWER_HARD=false`):** Until P0 shadow data calibrates motor-inrush voltage sag on real Pi 5, `power:undervoltage` and `batt:low` only report `would_open` in `HEAL` and do NOT latch HARD interlocks unless `ADAM_HEAL_POWER_HARD=true`.
- **MQTT freshness without RTC:** Evaluate `robot/system/heal` freshness on Laptop by monotonic RX time (`<= 5.0 s`) + increasing `seq` + `robot/system/heal/online == "1"`; treat initial `msg.retain == True` as STALE until a live packet arrives (`ts_wall` is display-only).
- All P1 flags default to `false`: `ADAM_HEAL_SPLIT_RESET`, `ADAM_HEAL_BLOCK_RAW_CLEAR`, `ADAM_HEAL_PI_AUTOCLEAR_SOFT`, `ADAM_HEAL_PI_STANDALONE_RELEASE`, `ADAM_HEAL_AMBIGUOUS`, `ADAM_HEAL_POWER_HARD`, `ADAM_HEAL_LIDAR_RECOVER`, `ADAM_SUPERVISOR_ENABLE`, `ADAM_SUPERVISOR_ACT`.
- **Task 1 split:** 1a (`FaultClassifier`, `BreakerBank`, `BreakerStore`), 1b (`SettleVerifier`, `CmdIdCache`, `LidarRecoveryLadder`), 1c (`PiHealFSM`).
- **Tablet E-STOP origin:** Deferred to P2 (in P1, Dashboard `/adam/estop` stays `human_dash`; `/adam/heal/cmd` supports explicit `origin`).
- Golden Replay (`p0_golden_dae927d.json`) MUST remain 100% identical when all flags are `false`.

## Review Focus
1. **Clock jump backwards on Pi without RTC:** sliding-window breaker MUST NOT expire events early when `now < event_ts` (pinned in Task 1).
2. **Corrupt `/var/lib/adam/heal_state.json` on boot:** MUST rename to `.corrupt` and boot conservatively with `global = HALF_OPEN` (pinned in Task 1).
3. **Retried `RECOVER_BEGIN,<cmd_id>,new,<reason>`:** 64-entry `CmdIdCache` MUST return exact cached `HEAL_ACK` & `epoch` without minting duplicate epochs (pinned in Task 1).
4. **USB unbind/bind safety for LiDAR:** MUST resolve via `by-path` and assert `lidar_usb_dev != esp32_usb_dev` before unbind (pinned in Task 1 & 2).
5. **MQTT retained staleness on Dashboard/Supervisor:** MUST reject `robot/system/heal` if `robot/system/heal/online != "1"` or `now - ts_wall > 5.0 s` (pinned in Task 4).

---

### Task 1: Pure Tier-1 Self-Healing Core in `robot_service/adam_spine/self_healing_pi.py`

**Files:**
- Modify: `robot_service/adam_spine/self_healing_pi.py`
- Test: `robot_service/adam_spine/test_self_healing_pi_p1.py` (create)

**Interfaces:**
- Consumes: P0 `EstopOriginTracker`, `PowerMonitor`, `ESP_FAULT_CLASS_MAP`, `read_system_boot_id`
- Produces:
  - `FaultClassifier.classify_esp_fault(fault: int, *, undervoltage_recent_s: float | None, lidar_front_m: float | None) -> tuple[str, str, str | None]` returning `(key, fault_class, note)`
  - `BreakerBank(clock, wall_clock)` with `record_fault(key, fault_class)`, `can_attempt(key, origin)`, `state(key)`, `ack_and_resume(key, hard_active: bool)`, `mark_probation_pass(key)`, `mark_probation_fail(key, fault_class)`, `to_dict()`, `from_dict()`
  - `BreakerStore(path: Path)` with atomic `save(data)` (`.tmp` + `fsync` + `os.replace` + dir `fsync`) and `load() -> tuple[dict | None, bool]` (`corrupt_detected` flag + `.corrupt` rename)
  - `SettleVerifier(clock, min_motion_s=5.0, min_dist_m=0.30, min_yaw_rad=math.radians(30.0))` with `start(key, fault_class)`, `update(moving_cmd: bool, d_dist_m: float, d_yaw_rad: float) -> str` (`"PENDING" | "PASSED"`)
  - `CmdIdCache(maxlen=64)` with `get(cmd_id)` / `put(cmd_id, ack_tuple)`
  - `LidarRecoveryLadder(clock)` with `step(lidar_down: bool, lidar_fresh_s: float) -> tuple[str, str | None]` (`state`, `action: "reopen" | "usb_reset" | None`) and pure `verify_distinct_usb_path(lidar_by_path: str, esp_by_path: str) -> bool`
  - `PiHealFSM(...)` orchestrating all 8 `try_clear` preconditions, epoch minting & `(boot_id, counter)` comparison, `RECOVER_BEGIN`/`EXTEND`/`END` + 30 s timeout → `HOLD_NO_SUPERVISOR`, `AUTO_CLEAR` (3 s wait + `ALREADY_CLEARED`), `RESET_ESTOP`, `ACK_AND_RESUME`, `PI_STANDALONE_RELEASE`, `LEASE_MIRROR` persist trigger.

- [ ] **Step 1: Write comprehensive failing unit tests in `test_self_healing_pi_p1.py`**
  - All 11 ESP32 fault codes + undervoltage ±10s upgrade + STALL + LiDAR <0.25m `collision_suspected`.
  - All 8 `try_clear` preconditions (especially `manual_estop` blocks every non-human path; `AMBIGUOUS` blocked when `allow_ambiguous=False`).
  - Breaker sliding window, `HARD`/`SW_DEFECT` OPEN on first hit, global 6/30min limit, NO auto half-open, backward clock jump never expires early, `ACK_AND_RESUME` rejected when HARD active or `manual_estop`, `ACK_AND_RESUME` transitions `OPEN -> HALF_OPEN` and clears ESP32.
  - `BreakerStore` atomic save/load across reboot + `.corrupt` rename & conservative `global=HALF_OPEN` boot.
  - `SettleVerifier`: standstill does NOT count; >=5s motion + >=0.30m (or >=30°) PASSES; recurrence in probation opens AMBIGUOUS immediately.
  - `CmdIdCache`: retried `RECOVER_BEGIN,...,new` returns exact cached epoch.
  - `HOLD` retention vs `PI_STANDALONE_RELEASE` (2 s standstill release for SOFT only).
  - `LidarRecoveryLadder` + `verify_distinct_usb_path` rejecting identical USB device to ESP32.

- [ ] **Step 2: Run test to verify Red**
  Run: `python3 -m pytest robot_service/adam_spine/test_self_healing_pi_p1.py -v`

- [ ] **Step 3: Implement P1 pure core in `robot_service/adam_spine/self_healing_pi.py`**

- [ ] **Step 4: Run test to verify Green**
  Run: `python3 -m pytest robot_service/adam_spine/test_self_healing_pi_p1.py -v`

- [ ] **Step 5: Commit**

---

### Task 2: Wire Tier-1 `PiHealFSM` into `adam_spine.py` + Preserve Golden Replay

**Files:**
- Modify: `robot_service/adam_spine/adam_spine.py`
- Test: `robot_service/adam_spine/test_adam_spine_p1.py` (create)

**Interfaces:**
- Consumes: `PiHealFSM`, `BreakerStore`, `format_heal_ack_tcp_line` from `self_healing_pi.py`
- Produces:
  - P1 env flags (all default `false`): `ADAM_HEAL_SPLIT_RESET`, `ADAM_HEAL_BLOCK_RAW_CLEAR`, `ADAM_HEAL_PI_AUTOCLEAR_SOFT`, `ADAM_HEAL_PI_STANDALONE_RELEASE`, `ADAM_HEAL_AMBIGUOUS`, `ADAM_HEAL_LIDAR_RECOVER`, `ADAM_HEAL_STATE_PATH` (default `/var/lib/adam/heal_state.json`).
  - Thread-safe `_payload_lock` around `HealMqttPublisher._last_payload`.
  - TCP commands in `handle_tcp_line`: `RESET_ESTOP,<cmd_id>,<op>`, `ACK_AND_RESUME,<cmd_id>,<key|*>,<op>`, `RECOVER_BEGIN,<cmd_id>,<epoch|new>,<reason>`, `RECOVER_EXTEND,<cmd_id>,<epoch>`, `RECOVER_END,<cmd_id>,<epoch>,<ok|fail>`, `AUTO_CLEAR,<cmd_id>,<epoch>,<fault>`, `LEASE_MIRROR,<0|1>`, plus gated raw `CLEAR`.
  - Motion interlocks in `step_once()` for `recovering`, `breaker_open`, `undervoltage`, `hold_no_supervisor` (only active when P1 flags enabled).
  - `clean_shutdown=True` written on normal daemon stop.

- [ ] **Step 1: Write failing tests in `test_adam_spine_p1.py`**
  - Split `RESET_ESTOP`: with breaker OPEN, releases `manual_estop` but does NOT send `CLEAR` (`BREAKER_OPEN_NEED_ACK`), then `ACK_AND_RESUME` transitions `HALF_OPEN` and sends `CLEAR`.
  - Raw `CLEAR` blocked when `manual_estop=True` and `ADAM_HEAL_BLOCK_RAW_CLEAR=true`.
  - SOFT `D2_WATCHDOG` auto-clears in `PI_STANDALONE_RELEASE` mode after standstill + backoff, transitions `HOLD -> PROBATION`, and clears Probation after 5s + 0.3m motion.
  - `AMBIGUOUS` (`D2_STALL1`) does NOT auto-clear when `ADAM_HEAL_AMBIGUOUS=false`.
  - `LEASE_MIRROR,1` persists `lease_active=True` immediately to store file.
  - Golden Replay (`test_adam_spine_p0_golden.py`) remains 100% PASS with all flags `false`.

- [ ] **Step 2: Run tests (expect Red)**
- [ ] **Step 3: Wire P1 hooks into `adam_spine.py`**
- [ ] **Step 4: Run all `adam_spine` tests (expect ALL PASS)**
- [ ] **Step 5: Commit**

---

### Task 3: `adam_spine_bridge.py` P1 Command Channel (`/adam/heal/cmd` → TCP → `/adam/heal/ack`)

**Files:**
- Modify: `robot_service/ROS2/scripts/adam_spine_bridge.py`
- Test: `robot_service/ROS2/tests/test_spine_bridge_p1_heal.py` (create)

**Interfaces:**
- Consumes: `/adam/heal/cmd` (`std_msgs/String`, JSON, QoS `RELIABLE`)
- Produces:
  - Pure `format_heal_cmd_to_tcp(cmd_obj: dict[str, Any], pi_heal_supported: bool) -> tuple[list[str] | None, str | None]` (returns `(tcp_lines, error_code)`; returns `(None, "PI_HEAL_UNSUPPORTED")` before handshake; for `cmd == "ESTOP"` always emits `ESTOP\n` first + `ESTOP_ORIGIN,<origin>\n` after handshake!)
  - ROS 2 subscriber `/adam/heal/cmd` and publisher `/adam/heal/ack` (`std_msgs/String`, JSON, QoS `RELIABLE`) wired into `AdamSpineBridge`.

- [ ] **Step 1: Write failing tests in `test_spine_bridge_p1_heal.py`**
  - All P1 command encodings (`AUTO_CLEAR`, `RECOVER_BEGIN`, `RECOVER_EXTEND`, `RECOVER_END`, `ACK_AND_RESUME`, `RESET_ESTOP`, `LEASE_MIRROR`, `ESTOP` with explicit `human_tablet` origin).
  - Pre-handshake rejection returns `PI_HEAL_UNSUPPORTED` (except `ESTOP` which still emits `["ESTOP\n"]`).
  - `HEAL_ACK,` TCP line parsed and dispatched to `/adam/heal/ack`.

- [ ] **Step 2–4: Red → Implement → Green (including `test_adam_spine_bridge.py`)**
- [ ] **Step 5: Commit**

---

### Task 4: Dashboard Heal Status, Staleness Guard & ACK UI (`cdt14_dashboard`)

**Files:**
- Modify: `robot_service/cdt14_dashboard/state.py` (add `self.heal` section + staleness evaluation)
- Modify: `robot_service/cdt14_dashboard/mqtt_client.py` (subscribe `robot/system/heal` + `robot/system/heal/online` LWT; reject stale retained if `online != "1"` or `age > 5.0 s`)
- Modify: `robot_service/cdt14_dashboard/ros_node.py` (subscribe `/adam/heal/status`, publish `/adam/heal/cmd` for `send_heal_ack_sync`)
- Modify: `robot_service/cdt14_dashboard/app.py` (add `POST /api/heal/ack` requiring `OPERATOR` + `ControlLease` + audit log)
- Modify: `robot_service/cdt14_dashboard/static/index.html` & `static/app.js` (sticky red banner when any breaker `OPEN` / `NEEDS_HUMAN` + button **Xác nhận & Tiếp tục (ACK)**)
- Test: `robot_service/cdt14_dashboard/tests/test_heal_ack_api.py` (create)

**Interfaces:**
- Consumes: MQTT `robot/system/heal` + `robot/system/heal/online`, ROS `/adam/heal/status` & `/adam/heal/cmd`
- Produces: `POST /api/heal/ack` (`{"key": "*" | "esp:STALL1"}`) → `{"ok": true, "cmd_id": ..., "code": ...}`; `state.heal` in telemetry frame.

- [ ] **Step 1: Write failing tests in `test_heal_ack_api.py`**
  - MQTT `robot/system/heal` rejected as `stale` when `robot/system/heal/online == "0"` or `ts_wall` older than `5.0 s`.
  - `POST /api/heal/ack` requires `OPERATOR` role and active `ControlLease` (VIEWER -> 403, no lease -> 403), records audit entry, dispatches `ACK_AND_RESUME`.
- [ ] **Step 2–4: Red → Implement → Green**
- [ ] **Step 5: Commit**

---

### Task 5: `adam-supervisor` Shadow Package & Systemd Unit (`robot_service/cdt14_dashboard/supervisor/`)

**Files:**
- Create: `robot_service/cdt14_dashboard/supervisor/__init__.py`
- Create: `robot_service/cdt14_dashboard/supervisor/config.py` (flag validation + fail-fast mutual exclusion between `ADAM_HEAL_PI_STANDALONE_RELEASE` and `ADAM_SUPERVISOR_ACT`)
- Create: `robot_service/cdt14_dashboard/supervisor/shadow_supervisor.py` (pure decision logger: evaluates `StateStore`/heal snapshot and emits structured `"SHADOW: would ..."` recommendations without sending commands)
- Create: `robot_service/cdt14_dashboard/supervisor/__main__.py` (standalone entrypoint)
- Create: `robot_service/cdt14_dashboard/deploy/adam-supervisor.service` (`[Unit] StartLimitIntervalSec=300`, `StartLimitBurst=5`; `[Service] Restart=on-failure`, `RestartSec=5`)
- Modify: `robot_service/cdt14_dashboard/tests/test_systemd_units.py` (validate `adam-supervisor.service` too)
- Test: `robot_service/cdt14_dashboard/tests/test_supervisor_shadow.py` (create)

- [ ] **Step 1: Write failing tests in `test_supervisor_shadow.py`**
  - Mutual exclusion: `ADAM_HEAL_PI_STANDALONE_RELEASE=true` + `ADAM_SUPERVISOR_ACT=true` raises `ConfigConflictError` at startup (Claude R3 #2).
  - Shadow supervisor logs exact recommended action (`would_auto_clear`, `would_clear_costmap`, `would_escalate_hard`, `passive_human_active`) and NEVER calls any actuator/command callback when `act=False`.
  - `adam-supervisor.service` has `[Unit] StartLimitIntervalSec=300` & `StartLimitBurst=5`.
- [ ] **Step 2–4: Red → Implement → Green + full regression run**
- [ ] **Step 5: Commit**
