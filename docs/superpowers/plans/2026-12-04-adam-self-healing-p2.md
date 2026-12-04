# ADAM Self-Healing Phase P2 (Tier-2 Acting Supervisor + Single Goal Lease + Announcer) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement Phase P2 of ADAM's 2-tier Self-Healing system — Single Goal Lease in `adam-supervisor`, additive `GET /internal/ai/conversation` endpoint in AI ADAM, rate-limited Vietnamese Announcer via `/internal/tts`, full Tier-2 `RecoveryCoordinator` (ESP/Nav2/AMCL/FinalPose/MQTT/systemd ladders + `RECOVER_EXTEND`), and `ADAM_GOAL_LEASE_MODE` (`off | advisory | enforce`) hooks in `HybridGotoCoordinator` & `adam_nav_bridge.py` — keeping all new flags default `false`/`off`.

**Architecture:** All Tier-2 orchestration logic lives in `robot_service/cdt14_dashboard/supervisor/` as pure, testable modules with injected clocks and action ports (`GoalLeaseManager`, `Announcer`, `RecoveryCoordinator`), cleanly separated from the FastAPI web server. `HybridGotoCoordinator` and `adam_nav_bridge.py` consume a lightweight `GoalLeaseGate` whose default mode `off` preserves 100% baseline `dae927d` behavior.

**Tech Stack:** Python 3.12 (`pytest`, `FastAPI`/`httpx`, `rclpy` optional in unit tests), existing `AI ADAM` HTTP server (`:8008`) & `cdt14_dashboard`.

**Spec:** [docs/superpowers/specs/2026-12-03-adam-self-healing-design.md](../../specs/2026-12-03-adam-self-healing-design.md) (Rev 3 — Claude PASS)

## Global Constraints
- All P2 flags default `false`/`off`: `ADAM_SUPERVISOR_ACT=false`, `ADAM_GOAL_LEASE_MODE=off`, `ADAM_SUPERVISOR_RESTART_NAV2=false`, `ADAM_SUPERVISOR_VPR_REINIT=false`, `ADAM_SUPERVISOR_ANNOUNCE=false`.
- Rollout of `ADAM_GOAL_LEASE_MODE` MUST be gated in two distinct steps: `advisory` (>= 1 real Grand Tour with zero unexplained conflicts) BEFORE `enforce` (Claude R3 #5).
- Supervisor NEVER sends `ESTOP`, NEVER calls `global_localize`, NEVER restarts `adam-nav2.service` while moving or during `FINAL`, and NEVER auto-resumes a `PAUSED_HUMAN` lease.
- Cross-host guard: if Pi `HEAL` reports `flags.standalone_release == True`, `RecoveryCoordinator` refuses to act and logs `conflict_standalone_release`.
- Synchronous out-of-lock flush of `epoch_counter` in `adam_spine.py` before sending `HEAL_ACK` for `RECOVER_BEGIN,new` (closes Claude P1 non-blocking note #3).
- Do NOT modify `firmware_esp32/*`, `Audio_service/*`, or `Adam_face_tablet/*`.
- Cross-process lease wire contract: `/adam/goal_lease/req` -> `/adam/goal_lease/state` (QoS `TRANSIENT_LOCAL` + `RELIABLE`, `req_id` correlation, verbs `acquire|renew|complete|human_resume|pause_human`) + MQTT `robot/nav/lease`.
- Zero-dependency gate module lives at `robot_service/ROS2/scripts/goal_lease_gate.py` so `adam_nav_bridge` in `ROS2/install/` can import it without depending on `cdt14_dashboard`.
- Real `SupervisorRosPort` adapter in `supervisor/ros_port.py` subscribes to `/navigate_to_pose/_action/status`, `/amcl_pose`, `/adam/final_status`, `/adam/heal/status`, `/adam/supervisor/request`, MQTT `robot/audio/status`, `robot/vision/detections`, and executes `systemctl` via restricted sudoers/polkit for `adam-nav2.service` & `adam-base.service`.
- Voice `"dừng lại"` -> `PAUSE` lease wiring in AI ADAM is explicitly deferred to P3 (keeping P2 AI ADAM diff strictly to `GET /internal/ai/conversation`).
- No overlap: Dashboard recovery delegates to `/adam/supervisor/request` when `ADAM_SUPERVISOR_ACT=true`; supervisor handles Nav2 `ABORTED` only after `adam_nav_bridge` blocked-corridor reroute (`2c2c9c5`) exhausts.

## Review Focus
1. **Nav2 restart killing `adam_nav_bridge` mid-recovery:** `heartbeat_timeout_s` (6 s) MUST pause while lease is `PAUSED_RECOVERY` or `PAUSED_HUMAN` so lease survives `adam-nav2` restart (pinned in Task 1).
2. **Human E-STOP mid-trip (`PAUSED_HUMAN`):** after `RESET_ESTOP`, lease MUST stay `PAUSED_HUMAN` and NEVER auto-resume; only explicit human resume resumes it (pinned in Task 1 & 5).
3. **AI visitor walked away during recovery:** `ai_nav_bridge` MUST NOT resume unless `GET /internal/ai/conversation` reports `active=True` within `context_ttl_s` AND `robot/vision/detections` has `len(persons) > 0` with age `<= 10.0 s` (pinned in Task 1, 2 & 5).
4. **Long `adam-nav2` restart (backoff 10/30/90s + bring-up):** `RecoveryCoordinator` MUST send `RECOVER_EXTEND` every `5.0 s` so Pi's 30 s interlock watchdog never falsely drops into `HOLD_NO_SUPERVISOR` (pinned in Task 4).
5. **TTS spam & talking over guest:** `Announcer` MUST enforce per-code schedule (0 s → 60 s → 180 s → 600 s), global cap (`<= 1 / 20 s`), zero TTS for auto-recovered `SOFT`, max 200 chars, and defer while ADAM is speaking unless `HARD` while moving (pinned in Task 3).

---

### Task 1: Single Goal Lease State Machine (`supervisor/goal_lease.py`)

**Files:**
- Create: `robot_service/cdt14_dashboard/supervisor/goal_lease.py`
- Test: `robot_service/cdt14_dashboard/tests/test_goal_lease.py` (create)

**Interfaces:**
- Produces:
  - `GoalLeaseManager(clock=time.monotonic)` with:
    - `acquire(owner, goal_id, waypoint, *, resume_policy="auto", max_attempts=2, context=None, epoch="") -> tuple[bool, str, dict]`
    - `renew(lease_id, owner) -> tuple[bool, str]`
    - `pause_recovery(epoch: str) -> dict | None` (sets `state="PAUSED_RECOVERY"`, `heartbeat_paused=True`)
    - `pause_human() -> dict | None` (sets `state="PAUSED_HUMAN"`, `heartbeat_paused=True`)
    - `mark_ready_for_resume(epoch: str) -> dict | None` (only transitions `PAUSED_RECOVERY` -> ready signal; NEVER touches `PAUSED_HUMAN`!)
    - `human_resume(lease_id: str) -> tuple[bool, str]` (only way out of `PAUSED_HUMAN`)
    - `can_owner_resume(lease_id: str, *, conv_active: bool, conv_last_ts: float | None, vision_persons: int, vision_age_s: float | None) -> tuple[bool, str]`
    - `record_resume_attempt(lease_id: str) -> tuple[bool, str]`
    - `complete(lease_id: str, final_state: str = "DONE") -> None`
    - `tick() -> list[str]` (checks `heartbeat_timeout_s=6.0` when `ACTIVE` and not paused -> `EXPIRED` + returns `["cancel_nav_dead_owner"]`; checks `context_ttl_s`)
    - `snapshot() -> dict | None`

- [ ] **Step 1–5 (TDD):** Test preemption (`dashboard_hybrid` > `ai_nav_bridge`, reverse denied), `PAUSED_HUMAN` never auto-resumes, `heartbeat_paused` during `PAUSED_RECOVERY` (20s elapsed does NOT expire lease), dead owner while `ACTIVE` (>6s -> `EXPIRED` + cancel nav), AI resume gate (`conv_active` + `vision_persons > 0` + `vision_age <= 10s`), `attempt >= max_attempts` -> `FAILED`.

---

### Task 2: Additive `GET /internal/ai/conversation` in `AI ADAM` (`camera_server.py`)

**Files:**
- Modify: `robot_service/AI ADAM/src/camera_server.py:106, 967, 1069-1086, 1120, 1239, 1498`
- Test: `robot_service/cdt14_dashboard/tests/test_ai_conversation_endpoint.py` (create)

**Interfaces:**
- Produces:
  - `STATE["last_activity_ts"]` updated whenever `STATE["conversation_active"]` is modified (`967`, `1120`, `1239`, `1498`) via a small helper `_set_conversation_active(active: bool)`.
  - `GET /internal/ai/conversation` (protected by `_check_internal_token`) returning `{"active": bool, "last_activity_ts": float}`.

- [ ] **Step 1–5 (TDD):** Test helper updates `active` & `last_activity_ts`, test route returns 401/403 without token and 200 JSON with token.

---

### Task 3: Vietnamese Fault Catalog & Rate-Limited Announcer (`supervisor/messages_vi.py`, `supervisor/announcer.py`)

**Files:**
- Create: `robot_service/cdt14_dashboard/supervisor/messages_vi.py`
- Create: `robot_service/cdt14_dashboard/supervisor/announcer.py`
- Test: `robot_service/cdt14_dashboard/tests/test_announcer.py` (create)

**Interfaces:**
- Produces:
  - `get_fault_messages(key: str, fault_class: str = "HARD") -> tuple[str, str]` returning `(guest_tts, tech_banner)` with `len(guest_tts) <= 200`.
  - `Announcer(tts_sender, clock=time.monotonic, enabled=False)` with:
    - `notify(key, fault_class, *, moving: bool = False, audio_speaking: bool = False) -> tuple[bool, str]`
    - Enforces: `SOFT` silent (`SILENT_SOFT`), per-code schedule `0 / 60 / 180 / 600 s`, global cap `<= 1 / 20 s`, defer when `audio_speaking=True` unless `fault_class == "HARD" and moving`, fail-soft on `tts_sender` exception.

- [ ] **Step 1–5 (TDD):** Verify all 11 ESP keys + `LOCALIZATION_LOST` + `HARDWARE_SUSPECT` + `nav:aborted` have `<= 200` char Vietnamese TTS, rate limits, global 20s cap, speaking deferral vs HARD-while-moving interrupt, fail-soft when offline.

---

### Task 4: Tier-2 Acting `RecoveryCoordinator` + Synchronous Epoch Flush on Pi

**Files:**
- Create: `robot_service/cdt14_dashboard/supervisor/recovery_coordinator.py`
- Modify: `robot_service/adam_spine/adam_spine.py` (synchronous `flush_heal_store(force=True)` outside `self._lock` before `HEAL_ACK` of `RECOVER_BEGIN,new`)
- Modify: `robot_service/cdt14_dashboard/supervisor/__init__.py` & `__main__.py`
- Test: `robot_service/cdt14_dashboard/tests/test_recovery_coordinator.py` (create)

**Interfaces:**
- Consumes: `SupervisorConfig`, `GoalLeaseManager`, `Announcer`, injectable `RecoveryPort` protocol (`send_heal_cmd`, `cancel_final`, `clear_costmaps`, `amcl_nomotion_x3`, `vpr_reinit`, `restart_nav2`, `publish_initial_pose`, `restart_adam_base`, `ping_pi`)
- Produces:
  - `RecoveryCoordinator` implementing all §6.4 ladders:
    - Link-restore priority + suppress Nav2 aborts during link-hold window
    - ESP `SOFT`/`AMBIGUOUS` (`HOLD`) -> `RECOVER_BEGIN` -> pause lease -> cancel final -> clear costmaps -> check AMCL -> `AUTO_CLEAR` -> `RECOVER_END(ok)` -> `READY`
    - Nav2 `ABORTED` -> clear costmaps + 2s -> `READY` (`nav:aborted` 3/10min)
    - AMCL `max(cov_xx, cov_yy) > 0.25 m²` -> nomotion ×3 -> optional VPR re-init ONLY if `vpr_reinit=True` (`conf >= 0.75` and `margin >= 0.15`) -> else `LOCALIZATION_LOST` (`NEEDS_HUMAN`); NEVER `global_localize`
    - `FinalPoseController` timeout/fail -> cancel + 1 retry if small error -> else accept arrived with yaw warning
    - Nav2 lifecycle dead / `stack_state == failed` -> require standstill & not FINAL & lease paused -> `RECOVER_BEGIN(new)` + `RECOVER_EXTEND` every 5s -> `restart_nav2` (backoff 10/30/90s, `svc:nav2` 3/30min) -> restore `/initialpose` + nomotion ×3 -> `RECOVER_END(ok)`
    - MQTT lost `> 60 s` -> `DEGRADED`
    - TCP Pi dead + `pi_health` alive -> wait 30s -> restart `adam-base` max 1× (`link:spine`)
    - TCP Pi dead + `pi_health` stale + ping fail -> `HARDWARE_SUSPECT` (announce, no retry)

- [ ] **Step 1–5 (TDD):** Full unit coverage for every ladder, `RECOVER_EXTEND` during long Nav2 restart, standstill guard blocking Nav2 restart while moving, `VPR_REINIT=false` going straight to `LOCALIZATION_LOST`, `standalone_release` cross-host conflict guard, and 60 s `PASSIVE` human precedence.

---

### Task 5: Goal Lease Rollout Gate (`off | advisory | enforce`) in `HybridGotoCoordinator` & `adam_nav_bridge.py`

**Files:**
- Create: `robot_service/cdt14_dashboard/supervisor/lease_gate.py` (shared lightweight client helper for `off | advisory | enforce`, fail-closed > 5 s supervisor silence in `enforce`)
- Modify: `robot_service/cdt14_dashboard/hybrid_goto.py` (optional `lease_gate` parameter, default `None` -> 100% baseline behavior)
- Modify: `robot_service/ROS2/scripts/adam_nav_bridge.py` (optional `ADAM_GOAL_LEASE_MODE` gate, default `off` -> 100% baseline behavior)
- Test: `robot_service/cdt14_dashboard/tests/test_lease_gate_integration.py` (create)

- [ ] **Step 1–5 (TDD):** Verify `off` preserves exact baseline behavior; `advisory` logs conflicts without blocking; `enforce` allows only 1 active goal when Dashboard + AI submit simultaneously, blocks new goals if supervisor silent `> 5 s`, and preserves `PAUSED_HUMAN` after E-STOP.
