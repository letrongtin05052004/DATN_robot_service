# ADAM Self-Healing Phase P0 (Telemetry & Baseline Safety) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement Phase P0 of ADAM's 2-tier Self-Healing system — read-only power/undervoltage telemetry, `HEAL,` TCP + MQTT retained/LWT status stream, backward-compatible `ESTOP` + `ESTOP_ORIGIN` protocol with handshake, and systemd `[Unit]` `StartLimit` protection — with **zero byte changes** when all feature flags remain at their default (`false`/`off`).

**Architecture:** Pure, IO-free logic lives in `robot_service/adam_spine/self_healing_pi.py` (with injected clock) and is hooked into `adam_spine.py` strictly behind `ADAM_HEAL_PI_ENABLE` (default `false`). `adam_spine_bridge.py` adds pure parsing/handshake helpers so new bridges always send legacy `ESTOP\n` first before any `ESTOP_ORIGIN,<origin>\n` metadata, guaranteeing mixed-version safety and byte-identical Golden Replay against baseline `dae927d`.

**Tech Stack:** Python 3.12 (`pytest`, `paho-mqtt`, `rclpy` optional in unit tests), Linux `systemd` units, Raspberry Pi 5 hwmon (`rpi_volt`) / `vcgencmd get_throttled`.

**Spec:** [docs/superpowers/specs/2026-12-03-adam-self-healing-design.md](../../specs/2026-12-03-adam-self-healing-design.md) (Rev 3 — Claude PASS)

## Global Constraints
- Baseline commit `dae927d` MUST remain untouched in behavior when all new flags are `false`/`off`: **0 new TCP bytes**, **0 new MQTT publishes**.
- Do NOT modify `robot_service/firmware_esp32/*`, `robot_service/Audio_service/*`, or `robot_service/Adam_face_tablet/*`.
- All new flags default to `false` / `off`: `ADAM_HEAL_PI_ENABLE=false`, `ADAM_HEAL_BRIDGE_ENABLE=false`.
- `ESTOP` compatibility: bridge ALWAYS sends legacy `ESTOP\n` first; `ESTOP_ORIGIN,<origin>\n` is only sent after `HEAL,` handshake and when heal is enabled.
- `ESTOP_ORIGIN` may ONLY relabel a `manual_estop` latch that occurred `<= 1.0 s` earlier; it must NEVER latch or clear `manual_estop` by itself.
- Never run `vcgencmd` or any subprocess inside the 50 Hz serial loop in `adam_spine.py`; power polling MUST run on a separate 1 Hz background thread.
- `StartLimitIntervalSec=300` and `StartLimitBurst=5` MUST be placed in the `[Unit]` section (never `[Service]`) of `adam-base.service`, `adam-ai.service`, `cdt14-dashboard.service`.

## Review Focus
1. **Orphan `ESTOP_ORIGIN,<origin>` without prior `ESTOP` (or > 1.0 s after `ESTOP`):** must be ignored and must NEVER set `manual_estop=True` or overwrite an older origin (pinned in Task 2).
2. **Malformed / missing `vcgencmd` or unreadable hwmon sysfs path:** must fail soft returning `undervoltage_now=None` / `throttled_hex=None` without raising or blocking the serial loop (pinned in Task 1).
3. **Mixed-version safety (`new bridge + old spine` and `old bridge + new spine`):** new bridge MUST stop old spine on `ESTOP` (legacy line sent first), and old bridge MUST safely ignore `HEAL,` / `HEAL_ACK,` lines (pinned in Task 4).
4. **Golden Replay byte-identity with `ADAM_HEAL_PI_ENABLE=false`:** replaying recorded serial + TCP sequences must emit exact byte-for-byte identical TCP frames and zero MQTT heal publishes compared to `dae927d` (pinned in Task 3).
5. **MQTT retained staleness on Pi crash:** `robot/system/heal` MUST include `ts_wall` and `ts_mono` and configure LWT `robot/system/heal/online = "0"` so crash leaves stale payload detectably offline (pinned in Task 3).

---

### Task 1: Pi 5 Power & Undervoltage Telemetry in `pi_health_publisher.py`

**Files:**
- Modify: `robot_service/adam_spine/pi_health_publisher.py:24-98`
- Test: `robot_service/adam_spine/test_pi_health_publisher.py` (create)

**Interfaces:**
- Consumes: standard `pathlib.Path`, `subprocess.run`
- Produces:
  - `parse_throttled_hex(raw: str) -> dict[str, Any]` returning `{"throttled_hex": str, "undervoltage_now": bool, "undervoltage_occurred": bool}`
  - `read_power_throttled(hwmon_root: str = "/sys/class/hwmon", vcgencmd_runner: Callable[..., Any] | None = None) -> dict[str, Any]` (selects ONLY the `hwmon*` directory whose `name` file equals `"rpi_volt"`, returns `undervoltage_occurred=None` when hwmon-only since hwmon reports instantaneous alarm only; falls back to `vcgencmd get_throttled` timeout `0.5 s` if no `rpi_volt` hwmon found)
  - Updated `build_payload(cpu_pct, temp_c, mem_pct, uptime_s, power: dict[str, Any] | None = None) -> dict`

- [ ] **Step 1: Write the failing unit tests**

Create `robot_service/adam_spine/test_pi_health_publisher.py` with tests:
```python
def test_parse_throttled_hex_normal():
    res = parse_throttled_hex("throttled=0x0\n")
    assert res == {"throttled_hex": "0x0", "undervoltage_now": False, "undervoltage_occurred": False}

def test_parse_throttled_hex_undervoltage_now_and_occurred():
    res = parse_throttled_hex("throttled=0x50005")
    assert res == {"throttled_hex": "0x50005", "undervoltage_now": True, "undervoltage_occurred": True}

def test_parse_throttled_hex_occurred_only():
    res = parse_throttled_hex("throttled=0x50000")
    assert res == {"throttled_hex": "0x50000", "undervoltage_now": False, "undervoltage_occurred": True}

def test_read_power_throttled_prefers_hwmon_then_falls_back_to_vcgencmd(tmp_path):
    alarm = tmp_path / "in0_lcrit_alarm"
    alarm.write_text("1\n", encoding="utf-8")
    res = read_power_throttled(hwmon_glob=str(alarm), vcgencmd_runner=lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not call vcgencmd")))
    assert res["undervoltage_now"] is True

def test_read_power_throttled_handles_missing_hwmon_and_failing_vcgencmd():
    def _boom(*args, **kwargs):
        raise FileNotFoundError("vcgencmd missing")
    res = read_power_throttled(hwmon_glob="/nonexistent/hwmon*/in0_lcrit_alarm", vcgencmd_runner=_boom)
    assert res == {"throttled_hex": None, "undervoltage_now": None, "undervoltage_occurred": None}

def test_build_payload_includes_power_fields_when_present():
    p = build_payload(20.0, 50.0, 40.0, 100, power={"throttled_hex": "0x0", "undervoltage_now": False, "undervoltage_occurred": False})
    assert p["throttled_hex"] == "0x0"
    assert p["undervoltage_now"] is False
    assert p["undervoltage_occurred"] is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest robot_service/adam_spine/test_pi_health_publisher.py -v`
Expected: FAIL (`ImportError` for `parse_throttled_hex` / `read_power_throttled`)

- [ ] **Step 3: Implement `parse_throttled_hex`, `read_power_throttled`, and wire into `build_payload` + `main` loop in `robot_service/adam_spine/pi_health_publisher.py`**

Implementation rules:
- Bit `0x1` = `undervoltage_now`, bit `0x10000` = `undervoltage_occurred`.
- `read_power_throttled`: first check `glob.glob(hwmon_glob)`; if readable integer (`0` or `1`), set `undervoltage_now = (val != 0)` and still allow optional `throttled_hex` if needed or return `throttled_hex: None, undervoltage_occurred: (val != 0)` without spawning a subprocess. If no hwmon alarm file exists, fallback to `vcgencmd get_throttled` with `timeout=0.5`. Catch all exceptions and return all-`None` dict.
- Preserve backward compatibility of `build_payload(cpu_pct, temp_c, mem_pct, uptime_s)` when `power=None`.

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m pytest robot_service/adam_spine/test_pi_health_publisher.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add robot_service/adam_spine/pi_health_publisher.py robot_service/adam_spine/test_pi_health_publisher.py
git commit -m "feat(pi-health): add hwmon/vcgencmd undervoltage telemetry (P0)"
```

---

### Task 2: Pure P0 Telemetry Module (`self_healing_pi.py`) — PowerMonitor, EstopOriginTracker, HealSnapshotBuilder

**Files:**
- Create: `robot_service/adam_spine/self_healing_pi.py`
- Test: `robot_service/adam_spine/test_self_healing_pi_p0.py` (create)

**Interfaces:**
- Consumes: nothing external (pure Python stdlib, injected `clock: Callable[[], float]`)
- Produces:
  - `ALLOWED_ESTOP_ORIGINS = frozenset({"human_dash", "human_tablet", "human_legacy"})`
  - `EstopOriginTracker(clock=time.monotonic, relabel_window_s=1.0)` with:
    - `on_estop(origin: str = "human_legacy") -> str`
    - `on_estop_origin(origin: str) -> bool` (returns `True` iff relabeled within `<= 1.0 s` of active latch; orphan/late/invalid returns `False` and NEVER mutates latch!)
    - `on_reset_estop() -> None`
    - Properties: `latched: bool`, `origin: str | None`
  - `PowerMonitor(clock=time.monotonic, undervoltage_debounce_s=1.0, batt_low_v=20.0, batt_low_debounce_s=3.0)` with:
    - `update(undervoltage_now: bool | None, throttled_hex: str | None, batt_v: float | None, batt_warn: int | None, charging: bool = False) -> dict[str, Any]`
    - Returns snapshot `{"undervoltage_now": bool, "undervoltage_s": float, "undervoltage_hard": bool, "undervoltage_recent_s": float | None, "throttled_hex": str | None, "batt_v": float | None, "batt_warn": int | None, "batt_low_hard": bool}`
  - `format_heal_tcp_line(payload: dict[str, Any]) -> str` (`"HEAL," + json.dumps(payload, separators=(",", ":")) + "\n"`)
  - `format_heal_ack_tcp_line(cmd_id: str, ok: bool, code: str, epoch: str) -> str` (`f"HEAL_ACK,{cmd_id},{1 if ok else 0},{code},{epoch}\n"`)
  - `build_p0_heal_payload(*, boot_id: str, seq: int, ts_wall: float, ts_mono: float, estop_origin: str | None, manual_estop: bool, esp_state: str, esp_fault: int, power: dict[str, Any], lidar_down: bool, laptop_link_ok: bool, laptop_lost_s: float, final_active: bool) -> dict[str, Any]`

- [ ] **Step 1: Write the failing unit tests**

Create `robot_service/adam_spine/test_self_healing_pi_p0.py` covering:
- `test_estop_legacy_defaults_to_human_legacy`
- `test_estop_origin_relabels_within_1s_window`
- `test_estop_origin_orphan_without_estop_does_not_latch` (Claude R3 #1)
- `test_estop_origin_late_after_1s_ignored` (Claude R3 #1)
- `test_estop_origin_rejects_voice_and_supervisor` (B6)
- `test_power_monitor_debounces_undervoltage_1s_and_tracks_recent` (B10)
- `test_power_monitor_batt_low_requires_3s_when_not_charging_or_warning_2` (B10)
- `test_format_heal_tcp_line_is_single_csv_prefixed_line` (B1)

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest robot_service/adam_spine/test_self_healing_pi_p0.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'self_healing_pi'`)

- [ ] **Step 3: Implement `robot_service/adam_spine/self_healing_pi.py`**

Pure Python, zero IO, zero subprocesses, strict type hints, matching every signature in `Interfaces` above.

- [ ] **Step 4: Run tests to verify pass**

Run: `python3 -m pytest robot_service/adam_spine/test_self_healing_pi_p0.py -v`
Expected: 8 passed

- [ ] **Step 5: Commit**

```bash
git add robot_service/adam_spine/self_healing_pi.py robot_service/adam_spine/test_self_healing_pi_p0.py
git commit -m "feat(spine): add pure P0 self-healing telemetry & estop-origin module"
```

---

### Task 3: Hook P0 Telemetry into `adam_spine.py` + Byte-Identical Golden Replay Gate

**Files:**
- Modify: `robot_service/adam_spine/adam_spine.py` (init flags, `trigger_estop`, `reset_estop`, `handle_tcp_line`, 1 Hz power poll thread, 2 Hz `HEAL,` TCP emit + MQTT `robot/system/heal` retained with LWT `robot/system/heal/online`)
- Test: `robot_service/adam_spine/test_adam_spine_p0_golden.py` (create)

**Interfaces:**
- Consumes: `self_healing_pi` (`EstopOriginTracker`, `PowerMonitor`, `build_p0_heal_payload`, `format_heal_tcp_line`), `pi_health_publisher.read_power_throttled`
- Produces:
  - Env flag `ADAM_HEAL_PI_ENABLE` (default `"false"`) in `AdamSpineDaemon.__init__`
  - `AdamSpineDaemon.handle_tcp_line()` parses `ESTOP_ORIGIN,<origin>` regardless of flag (`self.manual_estop` remains the single source of truth; `EstopOriginTracker` is metadata-only in P0 and `tracker.latched == self.manual_estop` invariant is tested).
  - `AdamSpineDaemon.drain_heal_lines() -> list[str]` (returns `[]` when flag is `false`; socket loop appends `chunks.extend(self.drain_heal_lines())`).
  - Characterization fixture `robot_service/adam_spine/tests/fixtures/p0_golden_dae927d.json` captured directly from `git worktree` at `dae927d` (never hand-written expected).
  - `HealMqttPublisher` sets `retain=True` for BOTH LWT `robot/system/heal/online = "0"` and connect `"1"`, and publishes retained JSON to `robot/system/heal`.
  - When `ADAM_HEAL_PI_ENABLE=false`: `drain_heal_lines() == []`, **0 MQTT heal publishes**, **0 background power threads spawned**, serial writes + `drain_event_lines()` match `p0_golden_dae927d.json`.

- [ ] **Step 1: Write the failing tests including Golden Replay**

Create `robot_service/adam_spine/test_adam_spine_p0_golden.py`:
- `test_golden_replay_flag_off_zero_new_bytes`: Replay a representative sequence (`$T` packets, `CMD`, `ESTOP`, `ESTOP_ORIGIN,human_dash`, `RESET_ESTOP`, `FINAL_GOAL`) through `AdamSpine(mock=True)` with `ADAM_HEAL_PI_ENABLE=false` and assert:
  - No `HEAL,` or `HEAL_ACK,` line appears in outbound TCP queue/lines.
  - No MQTT heal publisher is created/called.
  - Serial motor output & `ODOM`/`STATE` lines match baseline `dae927d` expectations byte-for-byte.
- `test_p0_flag_on_emits_heal_line_and_tracks_estop_origin`: With `ADAM_HEAL_PI_ENABLE=true`, verify `HEAL,` line is emitted, valid JSON with `v==1`, `ts_wall`, `ts_mono`, `estop_origin=="human_legacy"` after `ESTOP`, relabeled to `"human_dash"` when `ESTOP_ORIGIN,human_dash` arrives within `<= 1.0 s`, and NOT latched on orphan `ESTOP_ORIGIN,human_dash`.
- `test_p0_mqtt_heal_publisher_configures_lwt_and_retained`: Verify `HealMqttPublisher` sets LWT `robot/system/heal/online = "0"` (retain=True), publishes `"1"` on connect, and publishes retained JSON to `robot/system/heal`.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest robot_service/adam_spine/test_adam_spine_p0_golden.py -v`
Expected: FAIL

- [ ] **Step 3: Wire P0 hooks into `robot_service/adam_spine/adam_spine.py`**

Keep diff minimal and strictly guarded by `self.heal_pi_enable`:
- Add `HealMqttPublisher` (non-blocking `queue(maxsize=1)`, identical pattern to `BatteryMqttPublisher`, with LWT `robot/system/heal/online`).
- Always instantiate `self._estop_origin = EstopOriginTracker()` (pure memory, zero IO) and parse `ESTOP_ORIGIN,<origin>` in `handle_tcp_line()` so mixed-version bridges work cleanly.
- Only start 1 Hz power poll thread, `HealMqttPublisher`, and 2 Hz `HEAL,` TCP emission when `self.heal_pi_enable` is `True`.

- [ ] **Step 4: Run P0 golden tests + full existing `test_adam_spine.py`**

Run: `python3 -m pytest robot_service/adam_spine/test_adam_spine.py robot_service/adam_spine/test_self_healing_pi_p0.py robot_service/adam_spine/test_adam_spine_p0_golden.py -v`
Expected: ALL PASS (38 existing + all new tests)

- [ ] **Step 5: Commit**

```bash
git add robot_service/adam_spine/adam_spine.py robot_service/adam_spine/test_adam_spine_p0_golden.py
git commit -m "feat(spine): wire P0 read-only HEAL telemetry behind ADAM_HEAL_PI_ENABLE"
```

---

### Task 4: `adam_spine_bridge.py` P0 Handshake, `HEAL,` Parsing & Mixed-Version Safe `ESTOP`

**Files:**
- Modify: `robot_service/ROS2/scripts/adam_spine_bridge.py` (pure helper functions + `dispatch_tcp_line` + `_on_estop`, `_network_worker`, `/adam/heal/status` publisher; gated by single flag `ADAM_HEAL_BRIDGE_ENABLE=false`; parameterized `RESET_ESTOP` deferred to P1)
- Test: `robot_service/ROS2/tests/test_spine_bridge_p0_heal.py` (create)

**Interfaces:**
- Consumes: `HEAL,<json>` and `HEAL_ACK,<cmd_id>,<ok>,<code>,<epoch>` TCP lines from Pi 5
- Produces:
  - Pure `parse_heal_line(line: str) -> dict[str, Any] | None`
  - Pure `parse_heal_ack_line(line: str) -> dict[str, Any] | None`
  - Pure `BridgeHealProtocolState` with:
    - `on_connect() -> None` (resets `pi_heal_supported = False`)
    - `on_heal_line(line: str) -> dict[str, Any] | None` (sets `pi_heal_supported = True` on valid `HEAL,`)
    - `build_estop_lines(origin: str = "human_dash", heal_enabled: bool = False) -> list[str]` (ALWAYS returns `["ESTOP\n"]` first; appends `f"ESTOP_ORIGIN,{origin}\n"` ONLY if `heal_enabled and pi_heal_supported`)
    - `build_reset_estop_line(cmd_id: str | None = None, operator: str = "", heal_enabled: bool = False) -> str` (returns `"RESET_ESTOP\n"` unless `heal_enabled and pi_heal_supported and cmd_id`)
  - ROS 2 publisher `/adam/heal/status` (`std_msgs/String`, QoS `TRANSIENT_LOCAL` + `RELIABLE`) in `AdamSpineBridge`

- [ ] **Step 1: Write the failing unit tests (including mandatory mixed-version E-STOP test)**

Create `robot_service/ROS2/scripts/test_spine_bridge_p0_heal.py`:
- `test_new_bridge_with_old_spine_estop_still_stops_robot` (R2-B1 mandatory gate: feed `build_estop_lines("human_dash", heal_enabled=True)` BEFORE handshake AND AFTER handshake into a mock old-spine parser that ONLY accepts `s == "!" or s == "ESTOP"` and assert `stopped is True` in both cases!)
- `test_flag_off_estop_and_reset_are_byte_identical_to_dae927d`
- `test_handshake_requires_valid_heal_line_before_origin_metadata`
- `test_parse_heal_and_heal_ack_lines`
- `test_old_bridge_ignores_unknown_heal_prefixes` (assert existing `parse_odom_line` / `parse_state_line` / `parse_scan2_line` return `None` on `HEAL,{...}` and `HEAL_ACK,...`)

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest robot_service/ROS2/scripts/test_spine_bridge_p0_heal.py -v`
Expected: FAIL

- [ ] **Step 3: Implement pure helpers & wire into `adam_spine_bridge.py`**

- Add `parse_heal_line`, `parse_heal_ack_line`, `BridgeHealProtocolState` at module level (importable without `rclpy` for fast unit tests).
- In `AdamSpineBridge`: reset `self._heal_proto.on_connect()` on TCP reconnect; handle `elif line.startswith("HEAL,"):` and `elif line.startswith("HEAL_ACK,"):` in `_network_worker`; use `build_estop_lines()` in `_on_estop` (gated by `ADAM_SUPERVISOR_ENABLE` / `ADAM_HEAL_BRIDGE_ENABLE`, default `false`).

- [ ] **Step 4: Run bridge tests**

Run: `python3 -m pytest robot_service/ROS2/scripts/test_spine_bridge_p0_heal.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add robot_service/ROS2/scripts/adam_spine_bridge.py robot_service/ROS2/scripts/test_spine_bridge_p0_heal.py
git commit -m "feat(spine-bridge): add P0 HEAL handshake and backward-safe ESTOP_ORIGIN"
```

---

### Task 5: Systemd `[Unit]` `StartLimit` Protection + Unit Validation Test

**Files:**
- Modify: `robot_service/cdt14_dashboard/deploy/adam-base.service`
- Modify: `robot_service/cdt14_dashboard/deploy/adam-ai.service`
- Modify: `robot_service/cdt14_dashboard/deploy/cdt14-dashboard.service`
- Test: `robot_service/cdt14_dashboard/tests/test_systemd_units.py` (create)

**Interfaces:**
- Consumes: systemd `.service` files under `robot_service/cdt14_dashboard/deploy/`
- Produces: `[Unit]` `StartLimitIntervalSec=300` and `StartLimitBurst=5` on all `Restart=on-failure` Laptop services; `adam-nav2.service` remains `Restart=no`.

- [ ] **Step 1: Write the failing unit test**

Create `robot_service/cdt14_dashboard/tests/test_systemd_units.py` using `configparser.ConfigParser(strict=False, interpolation=None)` to assert:
- For `adam-base.service`, `adam-ai.service`, `cdt14-dashboard.service`:
  - `Unit.StartLimitIntervalSec == "300"`
  - `Unit.StartLimitBurst == "5"`
  - Neither key exists in `[Service]` (B11 guard!)
- For `adam-nav2.service`:
  - `Service.Restart == "no"`

- [ ] **Step 2: Run test to verify it fails**

Run: `robot_service/cdt14_dashboard/.venv/bin/python -m pytest robot_service/cdt14_dashboard/tests/test_systemd_units.py -v`
Expected: FAIL (`KeyError: 'startlimitintervalsec'`)

- [ ] **Step 3: Add `StartLimitIntervalSec=300` and `StartLimitBurst=5` to `[Unit]` in the 3 service files**

- [ ] **Step 4: Run systemd unit test + full `cdt14_dashboard` test suite + full P0 regression suite**

Run:
```bash
robot_service/cdt14_dashboard/.venv/bin/python -m pytest robot_service/cdt14_dashboard/tests -q
python3 -m pytest robot_service/adam_spine/ robot_service/ROS2/scripts/test_spine_bridge_p0_heal.py -q
```
Expected: ALL PASS with 0 regressions.

- [ ] **Step 5: Commit**

```bash
git add robot_service/cdt14_dashboard/deploy/adam-base.service robot_service/cdt14_dashboard/deploy/adam-ai.service robot_service/cdt14_dashboard/deploy/cdt14-dashboard.service robot_service/cdt14_dashboard/tests/test_systemd_units.py
git commit -m "chore(systemd): add [Unit] StartLimit bounds to prevent infinite restart loops (P0)"
```
