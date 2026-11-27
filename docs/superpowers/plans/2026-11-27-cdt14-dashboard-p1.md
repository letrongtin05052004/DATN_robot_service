# CDT14 Dashboard — Phase 1 (Gateway Core, Auth, Safety, Mock & UI) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Xây dựng hoàn chỉnh **Pha 1 (P1)** của **CDT14 Dashboard**: FastAPI Gateway `:8080`, xác thực 2 tài khoản PBKDF2 + Cookie `HttpOnly`, Control Lease, Deadman 20 Hz / 300 ms, E-STOP toàn cục, Audit Log JSONL, StateStore + STALE, Mock Telemetry WebSocket 10 Hz và giao diện 6 trang đã chốt nối thật vào REST/WS — vượt qua toàn bộ **Gate G1** trước khi sang P2 (ROS 2/MQTT thật).

**Architecture:** Một tiến trình Python 3.12 (`uvicorn`, 1 worker) chạy tại `robot_service/cdt14_dashboard/` với venv `--system-site-packages` để sẵn sàng dùng `rclpy` ở P2. Mọi lớp nghiệp vụ (`auth`, `lease`, `safety`, `state`, `audit`) đều tách khỏi transport (`app.py`, `ws.py`) và nhận publisher/clock trừu tượng để unit test chạy deterministic trong < 3 giây không cần phần cứng thật.

**Tech Stack:** Python 3.12, FastAPI, Uvicorn, Pydantic v2, `hashlib.pbkdf2_hmac` (stdlib), `tomllib` (stdlib), Vanilla HTML/CSS/JS (`Be Vietnam Pro`, IUH Light Theme), Pytest + `httpx` / `TestClient`.

**Spec:** `docs/superpowers/specs/2026-11-27-cdt14-dashboard-design.md`

---

## Global Constraints

- **KHÔNG ĐƯỢC** sửa `robot_service/ROS2/scripts/adam_teachpoint_dashboard.py` (`:8899`) hay bất kỳ file config/node nào đã PASS Phase 4 (`nav2_real_params.yaml`, `adam_spine.py`, `adam_spine_bridge.py`).
- **Tài khoản mặc định (hash PBKDF2-SHA256 600.000 vòng, salt 16 byte trong `cdt14.toml` quyền `0600`, không commit; override được bằng `CDT14_USERS_JSON`):** `CDT14`/`123` (`OPERATOR`) và `fmeiuh`/`12345` (`VIEWER`).
- **KHÔNG ĐƯỢC** lưu plaintext/hash mật khẩu, nút đăng nhập nhanh (`data-quick`), gợi ý tài khoản hoặc placeholder mật khẩu trong `static/`.
- **Giới hạn vận tốc teleop:** `vx ∈ [-0.15, 0.30] m/s`, `wz ∈ [-0.60, 0.60] rad/s`.
- **Deadman server-side:** chu kỳ publish 20 Hz, timeout `300 ms` → phát `Twist(0, 0)` trong `0.5 s` (10 gói) rồi ngừng publish.
- **E-STOP:** mọi role (kể cả `fmeiuh`) đều kích hoạt được; chỉ `OPERATOR` được reset với `hold_ms >= 1000`; sau reset không tự chạy tiếp.
- **UI:** Tên `CDT14 Dashboard`, 6 trang (Tổng quan, Điều khiển & Bản đồ, Camera & Media, Chẩn đoán & Log, AI Hội thoại, Chi phí API DeepSeek), tone Trắng–Xanh IUH–ít Vàng, logo ngang `iuh_logo_full.png` ở header, `iuh_logo.png` ở Login, duy nhất font `Be Vietnam Pro`, cỡ chữ ≥ 12px, Zoom/Pan cho Bản đồ (30%–400%) và Camera 4:3 (0.5×–4.0×).
- **Lỗi REST thống nhất:** `{"ok": false, "error": {"code": "...", "message": "..."}}`.

## Review Focus

1. **Timing attack & phân biệt user tồn tại khi login:** `verify_password` phải dùng `hmac.compare_digest` và luôn trả cùng một thông điệp `"Sai tên đăng nhập hoặc mật khẩu"` cho cả sai user lẫn sai password, đồng thời tính rate-limit theo `(ip, user)`.
2. **WS disconnect đột ngột khi đang giữ phím lái tay:** Đóng WS của holder phải lập tức trip `TeleopWatchdog` phát 0 trong 0.5 s rồi ngừng publish, KHÔNG đợi hết `LEASE_TTL_S = 10 s`.
3. **Race condition giữa Takeover và Teleop đang chạy:** Khi phiên `OPERATOR` thứ 2 gọi `takeover`, `TeleopWatchdog` phải cắt vận tốc về 0 trước khi đổi holder, gói `teleop_cmd` đến muộn từ holder cũ bị từ chối với `LEASE_REQUIRED`.
4. **CSRF trên endpoint không có JSON body (`logout`, `export.csv`, `bundle`) và WS handshake:** Mọi request ghi (`POST`/`PUT`/`DELETE`) và WS `/ws` đều phải kiểm `Origin` thuộc `CDT14_ALLOWED_ORIGINS` (cho phép cùng host trong LAN/localhost).
5. **Khung telemetry WS vượt 3 KB hoặc gửi `NaN`/`Infinity`:** `StateStore` phải làm tròn/nén mảng `scan.r_cm` (180 phần tử số nguyên cm) và loại bỏ `NaN`/`Infinity` trước khi serialize JSON, đảm bảo p95 ≤ 3 KB/khung.

---

## File Structure

```text
robot_service/cdt14_dashboard/
  __init__.py          # version constant
  requirements.txt     # fastapi, uvicorn[standard], paho-mqtt>=2, httpx, pytest, pytest-asyncio
  config.py            # AppConfig loader (env + cdt14.toml), default limits & stale thresholds
  hashpw.py            # CLI + helper: hash_password / verify_password (PBKDF2-SHA256)
  audit.py             # AuditLogger: daily-rotated JSONL under var/audit-YYYYMMDD.jsonl
  auth.py              # SessionStore, LoginRateLimiter, CSRF/Origin & Role guards
  lease.py             # ControlLease (single OPERATOR holder, takeover, TTL, :8899 check)
  safety.py            # TeleopWatchdog (20 Hz, 300 ms deadman) & EStopCoordinator
  state.py             # StateStore (snapshot + per-source last_rx -> STALE evaluation)
  mock.py              # MockRobotBackend (deterministic + real-time 10 Hz telemetry/nav/vision/audio/AI/cost)
  ws.py                # WebSocketHub (/ws broadcast 10 Hz, teleop_cmd/estop/ping)
  app.py               # FastAPI factory, lifespan, all §5.2 REST routes, static mount
  static/
    index.html         # 6-page CDT14 Dashboard UI (wired to /api/* & /ws, zero demo secrets)
    iuh_logo.png       # copied from docs/iuh_logo.png
    iuh_logo_full.png  # copied from docs/iuh_logo_full.png
  tests/
    conftest.py        # fixtures: tmp config/toml, TestClient, operator/viewer cookies
    test_auth.py       # PBKDF2, login/logout/me, 5-fail 429, cookie flags, CSRF/Origin
    test_lease.py      # acquire, 409 LEASE_HELD, takeover, TTL expiry, 423 backup :8899
    test_safety.py     # deadman 300ms -> 10 zeros -> silence, clamps, seq monotonic, E-STOP & reset
    test_state_mock.py # STALE thresholds, WS payload <= 3KB, mock nav/cost/routing
    test_api_matrix.py # Role x Endpoint matrix (VIEWER -> 403 except estop 200), WS /ws flow
```

---

### Task 1: Scaffolding, Venv, Config, PBKDF2 `hashpw` & Audit Log

**Files:**
- Create: `robot_service/cdt14_dashboard/__init__.py`
- Create: `robot_service/cdt14_dashboard/requirements.txt`
- Create: `robot_service/cdt14_dashboard/config.py`
- Create: `robot_service/cdt14_dashboard/hashpw.py`
- Create: `robot_service/cdt14_dashboard/audit.py`
- Modify: `/home/tinle/DATN/.gitignore` (thêm `robot_service/cdt14_dashboard/cdt14.toml`, `robot_service/cdt14_dashboard/var/`, `robot_service/cdt14_dashboard/.venv/`)
- Test: `robot_service/cdt14_dashboard/tests/test_config_audit.py`

**Interfaces:**
- Produces:
  - `hash_password(password: str, iterations: int = 600_000) -> str`
  - `verify_password(password: str, encoded: str) -> bool`
  - `AppConfig` dataclass + `load_config(toml_path: Path | None = None, env: Mapping[str, str] | None = None) -> AppConfig`
  - `AuditLogger(var_dir: Path).record(user: str, role: str, ip: str, action: str, args: dict, result: str, lease: str | None = None) -> dict`

- [ ] **Step 1: Tạo thư mục, `.gitignore`, `requirements.txt` và venv `--system-site-packages`**

Run:
```bash
mkdir -p /home/tinle/DATN/robot_service/cdt14_dashboard/tests /home/tinle/DATN/robot_service/cdt14_dashboard/static
python3 -m venv --system-site-packages /home/tinle/DATN/robot_service/cdt14_dashboard/.venv
/home/tinle/DATN/robot_service/cdt14_dashboard/.venv/bin/pip install -q fastapi "uvicorn[standard]" "paho-mqtt>=2.0" httpx pytest pytest-asyncio
```
Expected: Exit code 0; `.venv/bin/python -c "import fastapi, uvicorn, paho.mqtt.client, httpx, pytest"` succeeds.

- [ ] **Step 2: Write failing tests in `robot_service/cdt14_dashboard/tests/test_config_audit.py`**

Tests to assert:
- `test_pbkdf2_roundtrip_and_wrong_password`: `hash_password("123", iterations=1000)` starts with `pbkdf2_sha256$1000$`, `verify_password("123", h)` is `True`, `verify_password("124", h)` is `False`, malformed hash returns `False`.
- `test_load_config_reads_toml_and_env_override`: loads users from TOML, then `CDT14_USERS_JSON` overrides TOML users; verifies velocity clamps `(-0.15, 0.30)` and `(-0.60, 0.60)`.
- `test_audit_logger_appends_jsonl_with_tz`: calls `AuditLogger(tmp_path).record(...)` twice, verifies file `audit-YYYYMMDD.jsonl` has 2 valid JSON lines containing `ts` with `+07:00`, `user`, `role`, `ip`, `action`, `args`, `result`, `lease`.

- [ ] **Step 3: Run test to verify it fails**

Run: `/home/tinle/DATN/robot_service/cdt14_dashboard/.venv/bin/pytest /home/tinle/DATN/robot_service/cdt14_dashboard/tests/test_config_audit.py -q`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 4: Implement `__init__.py`, `hashpw.py`, `config.py`, `audit.py`**

- `hashpw.py`: `hash_password` (16-byte `os.urandom`, `hashlib.pbkdf2_hmac("sha256", ...)`, base64), `verify_password` (`hmac.compare_digest`), plus `if __name__ == "__main__"` CLI supporting `--init-default` to generate `cdt14.toml` (`chmod 0600`) with `CDT14`/`123` (`OPERATOR`) and `fmeiuh`/`12345` (`VIEWER`).
- `config.py`: `AppConfig` loading `cdt14.toml` via `tomllib`, env overrides (`CDT14_BIND`, `CDT14_MOCK`, `CDT14_USERS_JSON`, `CDT14_ALLOWED_ORIGINS`, `CDT14_TLS`, `CDT14_LEASE_TTL_S`, `CDT14_AUTO_CANCEL_LOSS_S`), and exact `STALE_THRESHOLDS_S` from Spec §4.7.
- `audit.py`: thread-safe JSONL append under `var/audit-YYYYMMDD.jsonl` using `ZoneInfo("Asia/Ho_Chi_Minh")`, keeping 30 days.

- [ ] **Step 5: Run tests to verify PASS**

Run: `/home/tinle/DATN/robot_service/cdt14_dashboard/.venv/bin/pytest /home/tinle/DATN/robot_service/cdt14_dashboard/tests/test_config_audit.py -v`
Expected: 3 passed.

- [ ] **Step 6: Commit**

```bash
git add .gitignore robot_service/cdt14_dashboard/__init__.py robot_service/cdt14_dashboard/requirements.txt robot_service/cdt14_dashboard/hashpw.py robot_service/cdt14_dashboard/config.py robot_service/cdt14_dashboard/audit.py robot_service/cdt14_dashboard/tests/test_config_audit.py
git commit -m "feat(cdt14): scaffold gateway package, PBKDF2 hashpw, config and audit log"
```

---

### Task 2: Auth, Session Store, Rate Limiter & CSRF Guards (`auth.py`)

**Files:**
- Create: `robot_service/cdt14_dashboard/auth.py`
- Test: `robot_service/cdt14_dashboard/tests/test_auth.py`

**Interfaces:**
- Consumes: `AppConfig`, `verify_password`, `AuditLogger`
- Produces:
  - `Session(sid: str, user: str, role: Literal["OPERATOR", "VIEWER"], ip: str, created_at: float, last_seen: float, expires_at: float)`
  - `AuthService(config: AppConfig, audit: AuditLogger, clock=time.monotonic)`
    - `login(user: str, password: str, ip: str) -> Session` (raises `AuthError(status=401|429, code=..., message=...)`)
    - `get_session(sid: str | None, touch: bool = True) -> Session | None`
    - `logout(sid: str | None, ip: str) -> Session | None`
    - `check_origin(origin: str | None, host: str | None) -> bool`

- [ ] **Step 1: Write failing tests in `tests/test_auth.py`**

Tests to assert:
- `test_login_success_and_session_idle_and_absolute_expiry`: `CDT14`/`123` succeeds with `OPERATOR`, `fmeiuh`/`12345` succeeds with `VIEWER`; idle > 30 min invalidates session; touching keeps alive until 8 h absolute expiry.
- `test_login_wrong_user_and_wrong_password_return_identical_message`: both raise 401 with exact message `"Sai tên đăng nhập hoặc mật khẩu"`.
- `test_rate_limit_5_failures_locks_for_5_minutes`: 5 failed attempts for `(ip, user)` → 6th attempt raises 429 even with correct password; after clock advances 301 s, correct password succeeds.
- `test_origin_check_allows_same_host_and_configured_origins_blocks_foreign`: allows `http://127.0.0.1:8080`, `http://localhost:8080`, Tailscale IP matching `Host`, rejects `https://evil.example`.

- [ ] **Step 2: Run test to verify FAIL**

Run: `.venv/bin/pytest tests/test_auth.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement `robot_service/cdt14_dashboard/auth.py`**

Implement `AuthError`, `Session`, `LoginRateLimiter` (sliding 5-min window, 5-fail lockout), `AuthService` (`secrets.token_urlsafe(32)` SIDs, 30 min idle / 8 h absolute TTL, constant-time dummy PBKDF2 verify when user does not exist to prevent timing side-channel, audit logging on login/fail/logout).

- [ ] **Step 4: Run test to verify PASS**

Run: `.venv/bin/pytest tests/test_auth.py -v`
Expected: All passed.

- [ ] **Step 5: Commit**

```bash
git add robot_service/cdt14_dashboard/auth.py robot_service/cdt14_dashboard/tests/test_auth.py
git commit -m "feat(cdt14): add PBKDF2 auth service, session TTL, rate limit and origin check"
```

---

### Task 3: Control Lease Manager (`lease.py`)

**Files:**
- Create: `robot_service/cdt14_dashboard/lease.py`
- Test: `robot_service/cdt14_dashboard/tests/test_lease.py`

**Interfaces:**
- Consumes: `Session`, `AuditLogger`
- Produces:
  - `LeaseInfo(lease_id: str, session_id: str, holder: str, acquired_at: float, last_ws_seen: float)`
  - `LeaseError(status: int, code: str, message: str)`
  - `ControlLeaseManager(audit: AuditLogger, ttl_s: float = 10.0, backup_check=None, on_before_takeover=None, on_release=None, clock=time.monotonic)`
    - `acquire(session: Session, ip: str) -> LeaseInfo`
    - `takeover(session: Session, confirm: bool, ip: str) -> LeaseInfo`
    - `release(session_id: str, reason: str, ip: str = "") -> bool`
    - `touch_ws(session_id: str) -> None`
    - `tick() -> bool` (expires holder if WS lost > `ttl_s`, returns `True` if expired)
    - `is_holder(session_id: str) -> bool`
    - `snapshot(session_id: str | None = None) -> dict`

- [ ] **Step 1: Write failing tests in `tests/test_lease.py`**

Tests to assert:
- `test_viewer_cannot_acquire_lease`: `fmeiuh` (`VIEWER`) raises `403 FORBIDDEN_ROLE`.
- `test_single_holder_and_409_when_held_by_other_operator`: `op1` acquires; `op2` calling `acquire` raises `409 LEASE_HELD`.
- `test_takeover_requires_confirm_and_calls_before_takeover_hook`: `takeover(confirm=False)` → `400 VALIDATION`; `takeover(confirm=True)` invokes `on_before_takeover` BEFORE switching holder to `op2`.
- `test_backup_8899_running_blocks_acquire_and_takeover_with_423`: `backup_check=lambda: True` → `423 BACKUP_DASHBOARD_RUNNING`.
- `test_ws_loss_expires_lease_after_ttl`: advancing clock > `10.0 s` without `touch_ws` causes `tick()` to release holder and invoke `on_release("ws_ttl_expired")`.

- [ ] **Step 2: Run test to verify FAIL**

Run: `.venv/bin/pytest tests/test_lease.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement `robot_service/cdt14_dashboard/lease.py`**

Single-holder in-memory lease with `L-<4hex>` IDs, backup `:8899` TCP probe helper (non-blocking connect `0.15 s` timeout, cached 5 s), audit entries `lease.acquire`, `lease.takeover`, `lease.release`.

- [ ] **Step 4: Run test to verify PASS**

Run: `.venv/bin/pytest tests/test_lease.py -v`
Expected: All passed.

- [ ] **Step 5: Commit**

```bash
git add robot_service/cdt14_dashboard/lease.py robot_service/cdt14_dashboard/tests/test_lease.py
git commit -m "feat(cdt14): add single-operator control lease manager with 8899 lockout"
```

---

### Task 4: Safety Layer — TeleopWatchdog & EStopCoordinator (`safety.py`)

**Files:**
- Create: `robot_service/cdt14_dashboard/safety.py`
- Test: `robot_service/cdt14_dashboard/tests/test_safety.py`

**Interfaces:**
- Consumes: `ControlLeaseManager`, `AuditLogger`
- Produces:
  - `SafetyController(lease: ControlLeaseManager, audit: AuditLogger, publish_twist: Callable[[float, float], None], robot_estop: Callable[[], Awaitable[bool]], robot_reset_estop: Callable[[], Awaitable[tuple[bool, str]]], cancel_nav: Callable[[str], Awaitable[None]], cancel_final: Callable[[], Awaitable[None]], clock=time.monotonic)`
    - `mode: Literal["MANUAL", "AUTO"]`
    - `estop: bool`
    - `set_mode(mode: Literal["MANUAL", "AUTO"], session: Session, ip: str) -> None` (async)
    - `submit_teleop(session_id: str, vx: float, wz: float, seq: int) -> tuple[bool, str | None]`
    - `step_watchdog() -> tuple[bool, float, float]` (called at 20 Hz; returns `(published, vx, wz)`)
    - `on_holder_disconnect(session_id: str) -> None` (immediately trips watchdog → 10 zero packets)
    - `trigger_estop(session: Session, source: str, ip: str) -> dict` (async)
    - `reset_estop(session: Session, hold_ms: int, ip: str) -> dict` (async)

- [ ] **Step 1: Write failing tests in `tests/test_safety.py`**

Tests to assert:
- `test_teleop_clamps_velocity_and_rejects_non_monotonic_seq`: `vx=0.9, wz=-2.0` clamped to `(0.30, -0.60)`; `vx=-0.5` clamped to `-0.15`; duplicate/decreasing `seq` ignored.
- `test_deadman_300ms_sends_10_zero_packets_then_stops_publishing`: after `submit_teleop`, `step_watchdog()` publishes velocity while `dt <= 0.30 s`; once `dt > 0.30 s`, next 10 calls to `step_watchdog()` publish `(0.0, 0.0)`, 11th call does NOT publish (so Nav2 is never contended), and `audit` records `watchdog.trip`.
- `test_ws_disconnect_trips_watchdog_immediately`: calling `on_holder_disconnect(sid)` immediately enters 10-packet zero tail without waiting 300 ms or 10 s lease TTL.
- `test_estop_allowed_for_viewer_and_calls_robot_cancel_and_final`: `fmeiuh` triggers E-STOP → sets `estop=True`, calls `robot_estop`, `cancel_nav`, `cancel_final`, blocks subsequent `submit_teleop`.
- `test_estop_reset_requires_operator_and_hold_1000ms_and_robot_ack`: `fmeiuh` → `403`; `CDT14` with `hold_ms=500` → `400`; `CDT14` with `hold_ms=1000` when robot returns `(False, "LiDAR chưa an toàn")` → `409` keeping `estop=True`; when `(True, "OK")` → `estop=False`.
- `test_mode_switch_manual_cancels_nav_and_auto_zeroes_teleop`: switching `AUTO → MANUAL` calls `cancel_nav`; switching `MANUAL → AUTO` stops teleop with zero tail.

- [ ] **Step 2: Run test to verify FAIL**

Run: `.venv/bin/pytest tests/test_safety.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement `robot_service/cdt14_dashboard/safety.py`**

Implement `SafetyController` with exact Spec §4.5 and §4.6 behavior, `asyncio.gather` parallel E-STOP calls with 0.5 s timeout + 1 retry on `robot_estop`.

- [ ] **Step 4: Run test to verify PASS**

Run: `.venv/bin/pytest tests/test_safety.py -v`
Expected: All passed.

- [ ] **Step 5: Commit**

```bash
git add robot_service/cdt14_dashboard/safety.py robot_service/cdt14_dashboard/tests/test_safety.py
git commit -m "feat(cdt14): add 20Hz teleop deadman watchdog and global E-STOP coordinator"
```

---

### Task 5: StateStore (STALE engine) & Mock Robot Backend (`state.py`, `mock.py`)

**Files:**
- Create: `robot_service/cdt14_dashboard/state.py`
- Create: `robot_service/cdt14_dashboard/mock.py`
- Test: `robot_service/cdt14_dashboard/tests/test_state_mock.py`

**Interfaces:**
- Consumes: `AppConfig`
- Produces:
  - `StateStore(stale_thresholds_s: dict[str, float], clock=time.monotonic)`
    - `mark_rx(source: str) -> None`
    - `source_age_ms(source: str) -> int | None`
    - `is_stale(source: str) -> bool`
    - `build_telemetry_frame(seq: int, state_meta: dict) -> dict` (matches Spec §5.3, sanitizes `NaN`/`Inf`, ≤ 3 KB)
  - `MockRobotBackend(state: StateStore, audit: AuditLogger)` — implements the full mock robot (2D kinematics, LiDAR 180 rays in cm, AMCL pose, Hybrid-B2 Auto navigation to `home`/`diem_1`/`diem_2`, teachpoints, battery, 6 subsystems, simulated camera persons/faces, mic/speaker/VAD/TTS, AI turns + `LLMRouter.decide()` + DeepSeek cost ledger + CSV export + fault injection for dev/demo).

- [ ] **Step 1: Write failing tests in `tests/test_state_mock.py`**

Tests to assert:
- `test_stale_thresholds_match_spec_4_7`: verify `esp32 > 0.35`, `odom > 0.5`, `scan > 1.0`, `tf > 0.5`, `battery > 5.0`, `vision > 3.0`, `audio > 15.0`, `ai > 3.0` transition cleanly from `ok` to `stale`.
- `test_telemetry_frame_schema_and_size_under_3kb`: `len(json.dumps(frame).encode("utf-8")) <= 3072`, contains all required keys (`t`, `seq`, `ts`, `state`, `pose`, `vel`, `scan`, `collision`, `battery`, `nav`, `health`, `vision`, `audio`, `cost`), `len(frame["scan"]["r_cm"]) == 180`.
- `test_mock_backend_nav_goto_cancel_and_cost_guardrail`: `goto("diem_1")` progresses and reaches goal; `cancel()` stops cleanly; `local_only` or budget exceeded blocks DeepSeek calls (`cost_usd == 0`).

- [ ] **Step 2: Run test to verify FAIL**

Run: `.venv/bin/pytest tests/test_state_mock.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement `state.py` and `mock.py`**

Build clean `StateStore` and `MockRobotBackend` (including PNG map generator for `/api/nav/map.png` using stdlib `zlib`/`struct` so zero extra image dependencies are needed, plus mock MJPEG JPEG frame or SVG/canvas fallback).

- [ ] **Step 4: Run test to verify PASS**

Run: `.venv/bin/pytest tests/test_state_mock.py -v`
Expected: All passed.

- [ ] **Step 5: Commit**

```bash
git add robot_service/cdt14_dashboard/state.py robot_service/cdt14_dashboard/mock.py robot_service/cdt14_dashboard/tests/test_state_mock.py
git commit -m "feat(cdt14): add StateStore with STALE tracking and 10Hz mock robot backend"
```

---

### Task 6: FastAPI Gateway & WebSocket Hub (`ws.py`, `app.py`)

**Files:**
- Create: `robot_service/cdt14_dashboard/ws.py`
- Create: `robot_service/cdt14_dashboard/app.py`
- Test: `robot_service/cdt14_dashboard/tests/test_api_matrix.py`

**Interfaces:**
- Consumes: `AppConfig`, `AuthService`, `ControlLeaseManager`, `SafetyController`, `StateStore`, `MockRobotBackend`, `AuditLogger`
- Produces:
  - `create_app(config: AppConfig | None = None, mock: bool = True) -> FastAPI`
  - All REST routes from Spec §5.2 (`/api/health`, `/api/auth/*`, `/api/control/*`, `/api/nav/*`, `/api/media/*`, `/api/camera/stream`, `/api/diag/*`, `/api/ai/*`)
  - WebSocket `/ws` (cookie + Origin auth, close `4401` on invalid session, `hello` frame, 10 Hz `telemetry`, batched `log` 200 ms, `event`, `teleop_cmd`, `estop`, `ping`/`pong`)

- [ ] **Step 1: Write failing tests in `tests/test_api_matrix.py`**

Tests to assert:
- `test_health_public_and_unauthenticated_api_returns_401`: `GET /api/health` → 200; `GET /api/auth/me`, `GET /api/ai/cost`, `POST /api/control/estop` without cookie → 401.
- `test_login_cookie_flags_and_csrf_origin_rejection`: `POST /api/auth/login` sets `cdt14_sid` with `HttpOnly` and `SameSite=Lax`; mutating request with foreign `Origin: https://evil.example` → `403`.
- `test_role_endpoint_matrix_viewer_gets_403_on_all_op_routes_but_200_on_estop`: parameterized over all `OP`/`OP+L` endpoints (`/api/control/lease`, `/api/control/mode`, `/api/control/estop/reset`, `/api/nav/goto`, `/api/nav/cancel`, `/api/nav/resume`, `/api/nav/teachpoints`, `/api/media/mic`, `/api/media/speaker`, `/api/media/vad`, `/api/media/camera`, `/api/media/tts`, `/api/ai/inject`, `/api/ai/routing`, `/api/ai/cost/budget`, `/api/ai/cost/reset_day`) → `fmeiuh` gets `403`; `POST /api/control/estop` → `200`.
- `test_ws_auth_4401_and_hello_telemetry_ping_teleop_estop`: unauthenticated WS closes with `4401`; authenticated `CDT14` receives `hello`, `ping` → `pong`, receives `telemetry` frame ≤ 3 KB, `estop` triggers E-STOP.
- `test_csv_export_has_utf8_bom_and_spec_columns`: `GET /api/ai/cost/export.csv` starts with `\ufeff` and header `timestamp,turn_id,model,route_mode,reason,prompt_cache_hit_tokens,prompt_cache_miss_tokens,completion_tokens,usage_source,cost_usd,cost_vnd`.

- [ ] **Step 2: Run test to verify FAIL**

Run: `.venv/bin/pytest tests/test_api_matrix.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement `ws.py` and `app.py`**

Wire lifespan tasks (20 Hz `TeleopWatchdog`, 10 Hz `WebSocketHub` telemetry broadcast, 1 Hz lease TTL tick, 200 ms log batch flush, mock physics loop when `mock=True`), error handler returning `{"ok": false, "error": {"code": ..., "message": ...}}`, and mount `/static` + serve `/` → `static/index.html`.

- [ ] **Step 4: Run full pytest suite to verify PASS**

Run: `.venv/bin/pytest tests -v`
Expected: All tests pass.

- [ ] **Step 5: Commit**

```bash
git add robot_service/cdt14_dashboard/ws.py robot_service/cdt14_dashboard/app.py robot_service/cdt14_dashboard/tests/test_api_matrix.py
git commit -m "feat(cdt14): implement FastAPI gateway REST API and 10Hz WebSocket hub"
```

---

### Task 7: Port 6-Page CDT14 Frontend (`static/`) & Gate G1 Verification

**Files:**
- Create: `robot_service/cdt14_dashboard/static/index.html`
- Create: `robot_service/cdt14_dashboard/static/iuh_logo.png`
- Create: `robot_service/cdt14_dashboard/static/iuh_logo_full.png`
- Create: `robot_service/cdt14_dashboard/run_gateway.sh` (launcher script with `--mock` option)

**Interfaces:**
- Consumes: All REST `/api/*` and WS `/ws` endpoints from Task 6
- Produces: Production 6-page `CDT14 Dashboard` served at `http://<laptop>:8080/`

- [ ] **Step 1: Copy IUH logos and port `docs/adam_dashboard_multipage_demo.html` to `static/index.html`**

Key changes from offline demo → real gateway client:
- Login form calls `POST /api/auth/login` (with `credentials: "same-origin"`), checks `GET /api/auth/me` on boot to auto-restore active session, calls `POST /api/auth/logout` on Logout.
- ZERO hardcoded passwords, ZERO quick-login buttons, ZERO password placeholders.
- Connects `ws://<host>/ws` after login, reconnects automatically on drop, displays gateway STALE banner if no frame > 1.5 s.
- Renders live 10 Hz `telemetry` frames onto all 6 pages (Tổng quan, Điều khiển & Bản đồ + Zoom/Pan 30%–400%, Camera 4:3 + Zoom/Pan 0.5×–4.0× & Media, Chẩn đoán & Log, AI Hội thoại, Chi phí API DeepSeek).
- Sends `teleop_cmd` at 10 Hz over WS while keys/D-pad held, sends `0` immediately on keyup/blur/visibilitychange; wires Mode, Lease acquire/takeover, E-STOP (`Space` + hold-1s reset), Nav Goto/Cancel/Resume/Teachpoint, Media toggles/VAD/TTS, Diag actions/bundle, AI inject/routing/budget/reset/CSV to real `/api/*` endpoints.

- [ ] **Step 2: Run Gate G1 automated checks**

Run:
```bash
cd /home/tinle/DATN/robot_service/cdt14_dashboard
.venv/bin/pytest tests -q
! grep -RniE "adam2026|data-quick|placeholder=\"[^\"]*pass|const USERS" static/
```
Expected: All pytest green; secret grep returns 0 matches.

- [ ] **Step 3: Live smoke test on `http://127.0.0.1:8080` (`--mock`) & Browser verification**

Start gateway in `--mock` mode, verify `CDT14`/`123` login, verify all 6 pages + Zoom/Pan + E-STOP + `fmeiuh`/`12345` viewer restrictions in real browser (0 console errors, 0 failed requests).

- [ ] **Step 4: Claude whole-phase code review (`git diff | ./scripts/ask_claude.sh`) & Commit**

Fix any issues raised by Claude until PASS, then commit Task 7.

---

## Next Phases (after Gate G1 PASS)

- **P2:** `ros_node.py` + `mqtt_client.py` (read-only ROS 2 + MQTT on real robot, Gate G2).
- **P3:** Live teleop `/cmd_vel_smoothed`, `hybrid_goto.py` (parity test vs 4.3), live E-STOP & Teachpoint save (Gate G3 on floor).
- **P4:** Pi 5 `emotion_detection.py` MJPEG `:8090` + `camera_proxy.py`, `Audio_service` `robot/audio/control`, `AI ADAM` `cost_ledger.py` + `D7(b)` guard + `/internal/*` (Gate G4).
- **P5:** `cdt14-dashboard.service`, 60-min 3-client soak, security audit & thesis handoff (Gate G5).
