# CDT14 Dashboard — Design Spec (Kiến trúc & Hợp đồng API)

- **Ngày:** 2026-11-27 · **Trạng thái:** DRAFT chờ review · **Phương án chốt:** B (Gateway riêng trên Laptop)
- **UI tham chiếu (đã chốt):** `docs/adam_dashboard_multipage_demo.html` (6 trang). Bản 1 trang lưu ở `docs/adam_dashboard_demo_v1_compact.html`.
- **Phạm vi code mới:** `robot_service/cdt14_dashboard/` + 4 điểm nối nhỏ ở §6.

> Quy ước: **PHẢI** = bắt buộc. **KHÔNG ĐƯỢC** = cấm. Mọi con số (port, topic, timeout) trong tài liệu đã đối chiếu với code ngày 2026-11-27. Chỗ nào chưa kiểm chứng được thì ghi **[VERIFY]** và phải kiểm ở gate tương ứng.

---

## 1. Mục tiêu, Phạm vi, Non-goals & Anti-goals

### 1.1 Mục tiêu
**CDT14 Dashboard** là web console để giám sát, điều khiển và gỡ lỗi robot ADAM. Nó chạy trên Laptop (Ubuntu 24.04, ROS 2 Jazzy) và truy cập bằng trình duyệt trong LAN hoặc qua Tailscale.

| # | Trang | Nội dung chính |
|---|---|---|
| 1 | Tổng quan | KPI (robot/pose, pin, chế độ/hành trình, DeepSeek hôm nay), 6 thẻ subsystem, mini map, mini camera, sự kiện |
| 2 | Điều khiển & Bản đồ | MANUAL (D-pad đồng bộ WASD/mũi tên, deadman, `v_lin`/`w_ang`) / AUTO (teachpoint, tiến độ, Cancel/Preempt, lưu teachpoint). Bản đồ có Zoom/Pan và 3 biểu đồ telemetry |
| 3 | Camera & Media | Camera 4:3 có Zoom/Pan và overlay AI. Mic (mute, VU, ngưỡng VAD), loa (mute, volume, TTS thử), bật/tắt stream |
| 4 | Chẩn đoán & Log | Ma trận sức khỏe (ngưỡng + STALE), quick actions, log console (lọc/regex/tải) |
| 5 | AI Hội thoại | KPI độ trễ, bảng lượt STT→RAG→LLM→TTS, chi tiết lượt, text inject |
| 6 | Chi phí API DeepSeek | Số dư, chi tiêu ngày/tháng, hạn mức ngày, auto-fallback `local_only`, chế độ định tuyến, phân rã token, 7 ngày, sổ lượt gọi, CSV |

Nhận diện: tone Trắng – Xanh IUH (`#153E90`/`#0E2A63`) – ít Vàng (`#F5A800`). Logo ngang `iuh_logo_full.png` ở header, `iuh_logo.png` ở trang Login. Chỉ dùng một font là **Be Vietnam Pro** (số liệu dùng `tabular-nums`), cỡ chữ không nhỏ hơn 12px. Camera giữ nền tối `#0B111E`.

**Zoom/Pan:**
- **Bản đồ:** lăn chuột để zoom 0.5×–6× quanh con trỏ. Pan bằng chuột phải-kéo hoặc Shift+kéo. Chuột trái-kéo vẫn là đặt 2D Goal Pose (chỉ ở AUTO). Có nút "Vừa khung" và tùy chọn "Bám robot".
- **Camera:** zoom số 1×–4× và kéo để pan. Overlay dùng chung ma trận biến đổi với ảnh nên luôn khớp. Phím `0` để reset.

### 1.2 Phạm vi (in-scope)
- Service mới `robot_service/cdt14_dashboard/` gồm gateway, frontend tĩnh, test và unit systemd.
- Các điểm nối non-breaking trong `Computer_vision_1/emotion_detection.py`, `Audio_service/main.py`, `AI ADAM/src/{llm_router.py, assistant.py, camera_server.py, config.py}`.
- Xác thực 2 tài khoản, control lease, deadman 2 lớp, E-STOP toàn cục, audit log.

### 1.3 Non-goals (không làm trong đợt này)
- Mở dashboard ra Internet công cộng, hỗ trợ nhiều robot, app mobile native.
- Thay thế UI tablet Flutter (`Adam_face_tablet`, WS `:8765`); hai bên chạy song song.
- Quét SLAM, lưu map, chỉnh tham số Nav2 từ dashboard. Các việc này vẫn làm bằng `adam_teachpoint_dashboard.py` hoặc CLI.
- Ghi/lưu video, nhận diện mới, OTA firmware ESP32.
- Hệ thống tài khoản đầy đủ (đăng ký, đổi mật khẩu qua UI, OAuth).

### 1.4 Anti-goals (KHÔNG ĐƯỢC xảy ra)
1. **KHÔNG ĐƯỢC** phá các module đã PASS Phase 4 (`checklist_real.md` V0–V8, 4.1–4.7). Không sửa `config/real/nav2_real_params.yaml`, các hằng số trong `adam_spine.py` hay `adam_spine_bridge.py`.
2. **KHÔNG ĐƯỢC** sửa hay xóa `ROS2/scripts/adam_teachpoint_dashboard.py` (`127.0.0.1:8899`). Đây là công cụ dự phòng.
3. Lệnh teleop **KHÔNG ĐƯỢC** bỏ qua `collision_monitor` và **KHÔNG ĐƯỢC** đi qua đường `FINAL` (`/adam/final_goal`). Đường FINAL có bộ điều khiển riêng trên Pi và không chịu cmd watchdog.
4. **KHÔNG ĐƯỢC** nới lỏng bất biến **D7(b)** của `assistant.is_cloud_allowed()`, tức dữ liệu nội bộ CSDL không bao giờ lên cloud. Chế độ định tuyến và ngân sách chỉ được **thu hẹp** quyền gọi cloud, không bao giờ mở rộng.
5. **KHÔNG ĐƯỢC** đưa mật khẩu dạng plaintext, hash, gợi ý tài khoản hay nút đăng nhập nhanh vào frontend. **KHÔNG ĐƯỢC** đưa `DEEPSEEK_API_KEY` ra khỏi tiến trình AI ADAM.
6. **KHÔNG ĐƯỢC** để người dùng role `VIEWER` thực hiện thao tác gây chuyển động hoặc thay đổi cấu hình. Ngoại lệ duy nhất là **bấm E-STOP**.

---

## 2. So sánh phương án & lý do chọn B

| | A. Mở rộng `adam_teachpoint_dashboard.py` | **B. Gateway riêng `cdt14_dashboard` (FastAPI)** | C. rosbridge + MQTT-over-WS gọi trực tiếp từ trình duyệt |
|---|---|---|---|
| Ưu | Nhanh, tái dùng node có sẵn | Một điểm xác thực/lease/watchdog phía server; ROS, MQTT, AI và camera đều đi qua một lớp có thể test; không đụng module đã PASS | Ít code backend |
| Nhược | `http.server` không có WS, không có auth; trộn UI với logic điều khiển; sửa một module đang PASS (4.7) | Thêm 1 service và venv | rosbridge mặc định mở `cmd_vel` không cần auth; logic an toàn nằm ở trình duyệt; broker phải mở WS; không làm được watchdog phía server |
| An toàn | Thấp | **Cao** | Thấp |

**Chọn B** vì 3 lý do:
1. Deadman, lease và E-STOP **phải** được cưỡng chế phía server; trình duyệt không đáng tin.
2. Giữ nguyên toàn bộ module đã PASS, chỉ *thêm* điểm nối.
3. Test được độc lập nhờ chế độ `--mock`.

---

## 3. Kiến trúc tổng thể (Phương án B)

### 3.1 Thành phần

`robot_service/cdt14_dashboard/` (chạy trên Laptop, Python 3.12, venv tạo với `--system-site-packages` để dùng `rclpy` của `/opt/ros/jazzy`):

```
cdt14_dashboard/
  app.py               # FastAPI app factory, mount /static, include routers, lifespan start/stop
  config.py            # đọc env + cdt14.toml (ports, hosts, ngưỡng, tài khoản hash)
  auth.py              # PBKDF2 verify, session store, role guard, rate-limit login
  lease.py             # ControlLease (1 holder), takeover/release, TTL
  safety.py            # TeleopWatchdog 20 Hz, EStopCoordinator
  ros_node.py          # rclpy node chạy trong thread (MultiThreadedExecutor)
  hybrid_goto.py       # port 1:1 logic run_hybrid_b2_goto (Nav2 → /adam/final_goal) + test parity
  mqtt_client.py       # paho-mqtt, subscribe robot/#, publish robot/audio/control
  ai_client.py         # httpx → AI ADAM :8008 /internal/*
  camera_proxy.py      # MJPEG proxy 1 upstream → N client
  state.py             # StateStore: snapshot + timestamp mỗi nguồn → STALE
  ws.py                # /ws hub: broadcast 10 Hz, nhận teleop_cmd/ping
  audit.py             # JSONL append-only
  mock.py              # nguồn dữ liệu giả lập (port engine của demo) cho dev/test UI
  static/              # index.html + app.js + style.css (port từ demo đa trang)
  tests/
  cdt14-dashboard.service
  requirements.txt     # fastapi, uvicorn[standard], paho-mqtt>=2, httpx, pytest, pytest-asyncio
```

Quy ước tiến trình:
- **Một** tiến trình uvicorn (1 worker; lease và watchdog giữ trong bộ nhớ) chạy trên `0.0.0.0:8080`. Port cấu hình được qua `CDT14_BIND`.
- 1 thread `rclpy`, 1 thread paho (`loop_start`), còn lại là asyncio.
- Dữ liệu chuyển từ thread vào asyncio qua `loop.call_soon_threadsafe`.

### 3.2 Sơ đồ luồng dữ liệu

```
 Browser (6 trang, cookie phiên)
   │  HTTPS-less LAN/Tailscale
   │  REST /api/*      WS /ws (10 Hz ↓ telemetry, ↑ teleop_cmd 10 Hz)      GET /api/camera/stream (MJPEG)
   ▼
┌──────────────────────── CDT14 Gateway :8080 (Laptop) ────────────────────────┐
│ auth · lease · TeleopWatchdog(20 Hz) · EStopCoordinator · StateStore · audit │
└───┬──────────────────────┬───────────────────────────┬──────────────┬────────┘
    │ rclpy                │ paho-mqtt                 │ httpx        │ HTTP proxy
    ▼                      ▼                           ▼              ▼
 ROS 2 graph (Laptop)   Mosquitto 192.168.1.121:1883  AI ADAM :8008   Pi 5 emotion_detection :8090
  pub  /cmd_vel_smoothed   sub robot/#                 /status          /stream.mjpg (MỚI)
  act  navigate_to_pose    pub robot/audio/control(MỚI) /internal/*(MỚI)
  pub  /adam/final_goal                                    │
  srv  /adam/estop, /adam/reset_estop, /adam/cancel_final  └─ DeepSeek API (/chat/completions, /user/balance)
  sub  /odom /amcl_pose /scan_filtered /adam/telemetry
       /adam/final_status /collision_monitor_state /tf
    │
    ▼  (đã có, không đổi)
 collision_monitor: cmd_vel_smoothed → [StopCircle r=0.33 m] → /cmd_vel
 adam_spine_bridge (TCP 9090) → Pi 5 adam_spine → UART → ESP32 DUAL-C8-A1
```

Chuỗi lệnh vận tốc **thực tế** khi chạy `real_navigation.launch.py`:
- `controller_server → velocity_smoother → cmd_vel_smoothed → collision_monitor → /cmd_vel → adam_spine_bridge → Pi`.
- Launch thật **không có** `twist_mux` (`twist_mux.yaml` chỉ dùng trong `sim.launch.py`).

### 3.3 Quyết định định tuyến lệnh

| Nguồn | Đích | Lý do |
|---|---|---|
| Teleop (MANUAL) | **`/cmd_vel_smoothed`** (đầu vào của `collision_monitor`) | Teleop được StopCircle bảo vệ. Lưu ý: dashboard 8899 publish thẳng `/cmd_vel` nên không qua bảo vệ này |
| AUTO goto | Action `navigate_to_pose` → khi vào bán kính 0.30 m và đứng yên ≥ 0.35 s thì gửi `/adam/final_goal` (Hybrid-B2, giống 4.3) | Giữ nguyên độ chính xác đã nghiệm thu |
| E-STOP | `/adam/estop` + cancel action + `/adam/cancel_final` + chốt teleop = 0 | Đúng chuỗi đã PASS ở 4.6 |

**Ràng buộc teleop:**
- Gateway kẹp `vx ∈ [-0.15, 0.30] m/s`, `wz ∈ [-0.60, 0.60] rad/s`. Giới hạn trên khớp `velocity_smoother.max_velocity`. Lùi tối đa 0.15 m/s; StopCircle hình tròn nên bảo vệ cả phía sau.
- Teleop chỉ được bật khi `count_subscribers('/cmd_vel_smoothed') ≥ 1`, tức `collision_monitor` đang sống.
- Trong MANUAL không được có publisher nào khác trên topic đó. Kiểm bằng `count_publishers` (chỉ gateway, cộng thêm `velocity_smoother` nếu đang im lặng). **[VERIFY G2]** `velocity_smoother` không publish khi Nav2 không có goal (`velocity_timeout: 0.5` thì chỉ gửi 0 một lần).
- **Loại trừ lẫn nhau với 8899:** khi khởi động và mỗi 5 s, gateway kiểm `127.0.0.1:8899`. Nếu đang mở thì từ chối cấp lease, hiện banner "Dashboard dự phòng 8899 đang chạy" và ghi audit.

---

## 4. Xác thực, Phân quyền & An toàn vận hành

### 4.1 Tài khoản
| User | Mật khẩu mặc định | Role | Quyền |
|---|---|---|---|
| `CDT14` | `123` | `OPERATOR` | Toàn quyền: lease, lái, nav, media, cấu hình AI/ngân sách, reset E-STOP, quick actions |
| `fmeiuh` | `12345` | `VIEWER` (guest) | Chỉ xem toàn bộ 6 trang, tải log/CSV. **Được bấm E-STOP**, không được reset |

- **Lưu trữ:** file `cdt14_dashboard/cdt14.toml` (quyền `0600`, nằm trong `.gitignore`), mỗi user lưu `pbkdf2_sha256$<iter>$<salt_b64>$<hash_b64>` (dùng `hashlib.pbkdf2_hmac`, 600 000 vòng, salt 16 byte, không cần thư viện ngoài).
- Có script `python -m cdt14_dashboard.hashpw` để sinh hash. Biến môi trường `CDT14_USERS_JSON` (dạng `{"user":{"hash":"…","role":"OPERATOR"}}`) **ghi đè** file khi có mặt.
- **Rủi ro đã ghi nhận:** mật khẩu `123` và `12345` rất yếu. Đây là quyết định của người dùng nên được chấp nhận với các bù đắp sau:
  - chỉ bind LAN/Tailscale, không forward port ra Internet;
  - rate-limit đăng nhập 5 lần sai / 5 phút / (IP, user), sau đó khóa 5 phút;
  - audit mọi lần đăng nhập;
  - khuyến nghị đổi mật khẩu trước buổi demo công khai.
- **Frontend:** form chỉ có ô user và ô mật khẩu (có nút con mắt hiện/ẩn). **Không** có placeholder chứa mật khẩu, không có nút đăng nhập nhanh, không có gợi ý tài khoản. Lỗi đăng nhập luôn là một thông điệp chung "Sai tên đăng nhập hoặc mật khẩu", không phân biệt sai user hay sai mật khẩu.

### 4.2 Phiên làm việc
- Cookie `cdt14_sid`: 32 byte ngẫu nhiên, `HttpOnly; SameSite=Lax; Path=/`. Thêm cờ `Secure` khi `CDT14_TLS=1`. Session lưu trong bộ nhớ, restart gateway thì đăng nhập lại.
- Hết hạn khi **không hoạt động 30 phút** (WS heartbeat tính là hoạt động), hạn tuyệt đối **8 giờ**.
- **Chống CSRF** cho mọi request ghi (`POST`, `PUT`, `DELETE`): bắt buộc `Content-Type: application/json` và header `Origin` khớp `CDT14_ALLOWED_ORIGINS`. Riêng `export.csv`, `bundle` và `logout` là GET/POST không có body nhưng vẫn kiểm Origin.
- WS `/ws` xác thực bằng cookie khi handshake và kiểm `Origin`. Thiếu hoặc hết phiên thì đóng với mã `4401`.

### 4.3 Audit log
File `cdt14_dashboard/var/audit-YYYYMMDD.jsonl`, chỉ append, xoay vòng theo ngày, giữ 30 ngày. Mỗi dòng có dạng:
```json
{"ts":"2026-11-27T10:12:03.120+07:00","user":"CDT14","role":"OPERATOR","ip":"100.64.1.5","action":"nav.goto","args":{"name":"diem_1"},"result":"accepted","lease":"L-7f3a"}
```
Các hành động bắt buộc ghi: `auth.login/login_fail/logout`, `lease.*`, `control.mode`, `control.estop`, `control.estop_reset`, `nav.goto/cancel/teachpoint_save`, `teleop.start/stop` (ghi lúc bắt đầu và kết thúc chuỗi, không ghi từng gói), `media.*`, `ai.inject/routing/budget/reset_day/balance_refresh`, `diag.action`, `diag.bundle`, `watchdog.trip`.

### 4.4 Control Lease
- Mỗi lúc có tối đa **1** holder. Lease được định danh bằng `lease_id` gắn với `session_id`. Chỉ `OPERATOR` mới nhận được lease.
- **Acquire** (`POST /api/control/lease {"action":"acquire"}`): cấp nếu đang trống.
- **Takeover** (`{"action":"takeover","confirm":true}`): một phiên `OPERATOR` khác giành quyền. Thứ tự xử lý:
  1. TeleopWatchdog phát 0 ngay;
  2. nếu đang AUTO thì **không** hủy goal;
  3. gửi `lease_changed` tới tất cả client;
  4. ghi audit.
- **Release:** tường minh, hoặc khi logout, hoặc **WS của holder mất quá 10 s** (`LEASE_TTL_S=10`).
- Mất holder khi đang **AUTO**: nếu sau `AUTO_CANCEL_ON_OPERATOR_LOSS_S=5` vẫn không còn holder thì hủy goal và ghi audit. Đặt bằng 0 để tắt hành vi này. Mặc định là 5 để robot không tự hành khi không còn người giám sát.
- Lease không chặn E-STOP.

### 4.5 Deadman 2 lớp (cộng watchdog có sẵn trên Pi là lớp thứ 3)
1. **Client:** khi đang giữ phím hoặc nút, gửi `teleop_cmd` đều đặn 10 Hz. Nhả phím, mất focus hoặc tab bị ẩn thì gửi ngay `{vx:0,wz:0}` và ngừng gửi.
2. **Server (`TeleopWatchdog`, chu kỳ 20 Hz):**
   - Chỉ publish `/cmd_vel_smoothed` khi **tất cả** điều kiện sau đúng: `mode == MANUAL`, `!estop`, người gửi đang giữ lease, `seq` tăng dần, và `now − last_rx ≤ 300 ms`.
   - Publish đều 20 Hz giá trị gần nhất, vì `adam_spine_bridge` chỉ chuyển lệnh khi lệnh còn "tươi" (≤ 100 ms).
   - Khi một điều kiện sai (timeout 300 ms, WS đóng, mất lease, đổi mode, E-STOP): publish `Twist(0,0)` trong 0.5 s (10 gói) rồi **ngừng publish** để không tranh topic với Nav2. Ghi audit `watchdog.trip` kèm lý do.
3. **Pi (`adam_spine`, đã có):** soft 150 ms / hard 350 ms (`cmd_watchdog_soft_s` / `cmd_watchdog_s`). Docstring ghi 120 ms là đã cũ.

Teleop tuyệt đối không dùng `FINAL`. Hybrid-goto dùng FINAL đúng như 4.3. Vì FINAL không chịu cmd watchdog, Cancel và E-STOP **PHẢI** gọi `/adam/cancel_final`.

### 4.6 E-STOP toàn cục
- **Kích hoạt:** `POST /api/control/estop`, hoặc gói WS `{"t":"estop"}` (đường nhanh). Mọi role đều được, kể cả `fmeiuh`. Phím `Space` ở mọi trang khi con trỏ không nằm trong ô nhập. `EStopCoordinator` làm **song song** và idempotent:
  1. chốt `estop=true` để TeleopWatchdog publish 0 và từ chối mọi teleop/nav;
  2. gọi service `/adam/estop` (Trigger), timeout 0.5 s, thử lại 1 lần;
  3. `cancel_goal_async` mọi goal `navigate_to_pose` đang chạy;
  4. gọi `/adam/cancel_final`;
  5. đặt trạng thái hybrid-goto = `PAUSED_ESTOP`;
  6. broadcast `estop` và ghi audit.

  Nếu `/adam/estop` thất bại: UI hiện đỏ "E-STOP phần mềm chưa xác nhận từ robot — dùng nút E-STOP vật lý" và ghi log ERR.
- **Reset:** chỉ `OPERATOR` (không bắt buộc giữ lease, để người khác cứu được tình huống). UI bắt giữ nút 1 s, server kiểm `hold_ms ≥ 1000` trong body.
  - Gọi `/adam/reset_estop`. Spine chỉ mở chốt khi LiDAR đang an toàn. Nếu service trả `success=false` thì giữ nguyên E-STOP và hiện `message`.
  - Sau reset: **không tự chạy tiếp**. Goal cũ hiện nút RESUME và cần người bấm (khớp tiêu chí 4.6).
- Dashboard E-STOP là **E-STOP phần mềm**, không thay thế nút vật lý. UI và tài liệu phải ghi rõ điều này.

### 4.7 Ngưỡng STALE

Mỗi nguồn có `last_rx` trong `StateStore`. UI làm xám giá trị và hiện badge `STALE Ns` khi vượt ngưỡng.

| Nguồn | Kênh | Nhịp bình thường | WARN | STALE | Hệ quả khi STALE |
|---|---|---|---|---|---|
| ESP32 link | `/adam/telemetry` (bridge throttle **5 Hz**, `adam_spine_bridge.py` `>= 0.20 s`) + trường `esp_state`/`esp_fault` | 5 Hz | > 0.4 s | **> 0.6 s** hoặc `esp_state` báo mất link | chip ESP32 đỏ, khóa teleop/goto *(errata 2026-11-27: bản đầu ghi nhầm 50 Hz / 0.35 s; tần số `$T` 50 Hz chỉ đo được trên Pi, không qua ROS)* |
| Odom | `/odom` | 50 Hz | > 0.1 s | > 0.5 s | khóa teleop |
| LiDAR | `/scan_filtered` | ~10 Hz | > 0.25 s | > 1.0 s (= `collision_monitor.source_timeout`) | khóa teleop (StopCircle mất nguồn) |
| TF `map→base_footprint` | `/tf` | AMCL/odom | > 0.15 s | > 0.5 s | bản đồ xám, chặn đặt goal |
| AMCL | `/amcl_pose` | theo sự kiện | — | > 5 s **khi đang di chuyển** | cảnh báo định vị |
| Pin | MQTT `robot/system/battery` (+ LWT `robot/system/battery/online`="0") | ~1 Hz | > 2 s | **> 5 s** hoặc LWT=0 (khớp `battery_monitor.stale_timeout_s`) | gạch giá trị pin |
| Vision | MQTT `robot/vision/detections`, `robot/vision/person_boxes` | ≥ 1 Hz (`VISION_IDLE_MQTT_INTERVAL=1.0`) | > 1.5 s | > 3 s | overlay nét đứt xám "DETECTIONS STALE" |
| Audio | MQTT `robot/audio/control/state` (MỚI, retained, heartbeat 5 s) | 0.2 Hz | > 10 s | > 15 s | thẻ mic/loa xám |
| AI backend | `GET :8008/status` (poll 1 Hz) | 1 Hz | > 2 s | > 3 s | trang 5 và 6 chỉ đọc |
| Gateway (phía client) | WS frame | 10 Hz | > 0.5 s | > 1.5 s | toàn UI xám, D-pad khóa, banner "Mất kết nối gateway" |

---

## 5. Hợp đồng HTTP & WebSocket API

### 5.1 Quy ước chung
- Base URL `http://<laptop>:8080`. JSON UTF-8. Thời gian ISO-8601 có múi giờ `+07:00`. Đơn vị SI (m, rad, m/s); riêng các trường UI hiển thị độ có hậu tố `_deg`.
- Lỗi trả về `{"ok":false,"error":{"code":"LEASE_REQUIRED","message":"…"}}` với HTTP status 400/401/403/409/423/503. Mã lỗi gồm: `AUTH_REQUIRED`, `FORBIDDEN_ROLE`, `LEASE_REQUIRED`, `LEASE_HELD`, `ESTOP_ACTIVE`, `MODE_MISMATCH`, `SOURCE_STALE`, `BACKUP_DASHBOARD_RUNNING`, `UPSTREAM_UNAVAILABLE`, `VALIDATION`.
- Cột **Quyền**: `PUB` = không cần đăng nhập, `ANY` = đã đăng nhập, `OP` = OPERATOR, `OP+L` = OPERATOR đang giữ lease.

### 5.2 REST

| Method | Path | Quyền | Request | Response / ghi chú |
|---|---|---|---|---|
| POST | `/api/auth/login` | PUB | `{"user","password"}` | `200 {"ok":true,"user","role"}` + Set-Cookie; `401` thông điệp chung; `429` khi bị rate-limit |
| POST | `/api/auth/logout` | ANY | — | hủy session, release lease |
| GET | `/api/auth/me` | ANY | — | `{"user","role","lease":{"holder","lease_id","mine":bool},"session_expires"}` |
| POST | `/api/control/lease` | OP | `{"action":"acquire"\|"release"\|"takeover","confirm"?}` | `{"lease_id","holder"}`; `409 LEASE_HELD`; `423 BACKUP_DASHBOARD_RUNNING` |
| POST | `/api/control/mode` | OP+L | `{"mode":"MANUAL"\|"AUTO"}` | Sang MANUAL thì hủy goal đang chạy; sang AUTO thì teleop = 0 |
| POST | `/api/control/estop` | ANY | `{"source":"button"\|"key"}` | `{"estop":true,"robot_ack":bool}` |
| POST | `/api/control/estop/reset` | OP | `{"hold_ms":1000}` | `{"estop":false}` hoặc `409 {"message":"LiDAR chưa an toàn"}` |
| GET | `/api/nav/map` | ANY | — | `{"image":"/api/nav/map.png","resolution","origin":[x,y,yaw],"width","height","sha256"}` (lấy từ `/map` latched) |
| GET | `/api/nav/map.png` | ANY | — | PNG grayscale |
| GET | `/api/nav/teachpoints` | ANY | — | `{"map_id","source_map_sha256","waypoints":{"home":{"name","pose":[x,y,yaw],"clearance_m"}…}}` đọc từ `ROS2/src/adam_bringup/config/lab_square_waypoints.yaml` (schema v2) |
| POST | `/api/nav/teachpoints` | OP+L | `{"name":"diem_3"}` | lưu pose AMCL hiện tại; regex `^[a-z][a-z0-9_]{1,23}$`; robot phải đứng yên và AMCL cov ≤ 0.05; ghi **cả hai** file `ROS2/maps/lab_square_waypoints.yaml` và `…/config/lab_square_waypoints.yaml` (giống 8899) bằng atomic write và giữ `.bak` |
| POST | `/api/nav/goto` | OP+L | `{"name":"diem_1"}` hoặc `{"pose":[x,y,yaw],"frame":"map"}` | `{"goal_id","state":"PLANNING"}`. Đang có goal thì **preempt** (hủy goal cũ, FINAL cũ, rồi gửi mới). Yêu cầu `mode==AUTO`, `!estop` |
| POST | `/api/nav/cancel` | OP+L | — | hủy action và `/adam/cancel_final`; state `CANCELED` |
| POST | `/api/nav/resume` | OP+L | — | gửi lại goal đang ở `PAUSED_ESTOP` |
| POST | `/api/media/mic` | OP | `{"enabled":bool}` | publish `robot/audio/control` `{"cmd":"mic","value":bool}` và chờ ack trên `…/state` (timeout 2 s) |
| POST | `/api/media/speaker` | OP | `{"enabled":bool,"volume":0-100}` | `{"cmd":"speaker",…}`, `{"cmd":"volume",…}` |
| POST | `/api/media/vad` | OP | `{"threshold_dbfs":-50..-25}` | `{"cmd":"vad","value":-38}` |
| POST | `/api/media/camera` | OP | `{"stream":bool}` | `POST http://<pi>:8090/control {"stream":bool}` (chỉ bật/tắt encode, xem §6.1) |
| POST | `/api/media/tts` | OP | `{"text":"≤200 ký tự"}` | chuyển tới `POST :8008/internal/tts`; trả `{"message_id"}` và ack đi qua WS |
| GET | `/api/camera/stream` | ANY | — | `multipart/x-mixed-replace` proxy từ `http://<pi>:8090/stream.mjpg`; 1 upstream fan-out N client; tối đa 4 client |
| POST | `/api/diag/action` | ANY/OP | `{"action":"ping_esp32"\|"reset_costmap"\|"test_tts"\|"reconnect_mqtt"\|"calibrate_imu"}` | `ping_esp32` mọi role được gọi; còn lại OP. `reset_costmap` gọi `/global_costmap/clear_entirely_global_costmap` + `/local_costmap/clear_entirely_local_costmap`. `calibrate_imu` **[VERIFY]** chỉ khi spine có lệnh tương ứng; nếu không có thì ẩn nút |
| GET | `/api/diag/bundle` | ANY | — | `application/json` tải xuống: health snapshot, 2000 dòng log gần nhất, nav history, AI turns, cost summary, versions, cấu hình (đã che secret) |
| GET | `/api/ai/turns?since_id=` | ANY | — | proxy `GET :8008/internal/ai/turns` |
| POST | `/api/ai/inject` | OP | `{"text":"≤300 ký tự"}` | proxy `POST :8008/internal/ai/inject` |
| GET/POST | `/api/ai/routing` | ANY / OP | `{"mode":"local_first"\|"local_only"\|"cloud_first"}` | proxy `:8008/internal/ai/routing` |
| GET | `/api/ai/cost` | ANY | — | xem §6.3 `CostSummary` |
| POST | `/api/ai/cost/budget` | OP | `{"daily_budget_usd":0.005..50,"auto_fallback_local_only":bool}` | proxy |
| POST | `/api/ai/cost/reset_day` | OP | `{"confirm":true}` | chỉ reset bộ đếm ngày, không đụng số dư hay tổng tháng |
| POST | `/api/ai/balance/refresh` | ANY | — | proxy, cache 60 s phía AI ADAM |
| GET | `/api/ai/cost/export.csv` | ANY | `?from=YYYY-MM-DD&to=` | CSV UTF-8 có BOM; cột: `timestamp,turn_id,model,route_mode,reason,prompt_cache_hit_tokens,prompt_cache_miss_tokens,completion_tokens,usage_source,cost_usd,cost_vnd` |
| GET | `/api/health` | PUB | — | `{"ok":true,"version"}` cho systemd/monitor, không lộ dữ liệu |

### 5.3 WebSocket `/ws`

Mỗi khung là một JSON có trường `t` (loại gói).

**Server → Client**

`hello` (gửi một lần khi kết nối):
```json
{"t":"hello","server_time":"…","user":"CDT14","role":"OPERATOR","limits":{"vx":[-0.15,0.30],"wz":[-0.6,0.6]},"stale_thresholds_s":{"esp32":0.6,"odom":0.5,"scan":1.0,"tf":0.5,"battery":5,"vision":3,"audio":15,"ai":3}}
```

`telemetry` (10 Hz, mục tiêu ≤ 3 KB/khung; `scan` 180 tia, 2°, đơn vị cm nguyên, 0 = không có):
```json
{"t":"telemetry","seq":81234,"ts":"…",
 "state":{"mode":"AUTO","estop":false,"lease":{"holder":"CDT14","lease_id":"L-7f3a"},"backup_8899":false},
 "pose":{"x":0.192,"y":-3.730,"yaw":-0.006,"frame":"map","cov_xy":0.011,"src":"amcl","age_ms":40},
 "vel":{"v_cmd":0.21,"w_cmd":0.05,"v_meas":0.20,"w_meas":0.04,"v_l_mmps":196,"v_r_mmps":212},
 "scan":{"angle_min":-3.1416,"inc":0.0349,"r_cm":[312,310,0,…],"front_min_m":1.82,"age_ms":70},
 "collision":{"state":"none|slowdown|stop","age_ms":50},
 "battery":{"v":23.08,"pct":75,"charging":false,"status":"ok|stale|unknown","age_ms":420},
 "nav":{"state":"IDLE|PLANNING|NAVIGATING|FINAL_PI5|REFINE_PI5|PAUSED_ESTOP|SUCCEEDED|CANCELED|ABORTED","goal":"diem_1","remaining_m":2.41,"traveled_m":1.10,"elapsed_s":12.3,"recoveries":0,"path":[[x,y],…≤100 điểm, chỉ gửi khi thay đổi]},
 "health":{"esp32":{"t_rate_hz":50.0,"esp_fault":0,"t_seq_drops":0,"tx_dropped":0,"imu_yaw_deg":-0.3,"imu_valid":true,"status":"ok"},
           "pi5":{"cpu_pct":41,"temp_c":61.2,"status":"ok"},"ros":{"tf_age_ms":40,"ctrl_hz":20.0,"nav2_active":true,"status":"ok"},
           "mqtt":{"connected":true,"msg_s":84,"status":"ok"},"ai":{"qwen_p50_ms":910,"deepseek_p50_ms":1310,"status":"ok"},
           "tablet":{"clients":1,"status":"ok"}},
 "vision":{"persons":[{"id":"A","bbox":[x,y,w,h],"score":0.93}],"faces":[{"bbox":[…],"identity":"…","id_score":0.91,"emotion":"happy","emo_score":0.78,"gaze":"robot"}],"fps":14.8,"frame_ts":"…","age_ms":64},
 "audio":{"mic":true,"speaker":true,"volume":70,"vad_threshold_dbfs":-38,"vad_state":"listening|speech|gated|muted","mic_level":0.12,"spk_level":0.0,"age_ms":800},
 "cost":{"today_usd":0.0421,"cap_usd":0.045,"pct":0.94,"locked":false,"mode":"local_first"}}
```

Các gói khác:
- `{"t":"log","items":[{"ts","src":"ESP32|ROS2|VISION|AUDIO|AI|SYS","lv":"INFO|WARN|ERR","msg"}]}`: gom tối đa 50 dòng mỗi 200 ms. Nguồn log: rosout (lọc theo node), MQTT, audit, AI turns.
- `{"t":"event","kind":"estop|estop_reset|lease_changed|nav_result|watchdog_trip|ai_turn|cost_lock|toast","data":{…}}`
- `{"t":"pong","id":…,"server_time":…}`

`pi5.cpu_pct` và `temp_c` **[VERIFY]**: hiện chưa có publisher. Nếu `/adam/telemetry` không có hai trường này thì thêm vào heartbeat MQTT `robot/system/pi_health` ở P1 (5 s, không đụng `adam_spine`; chạy bằng script systemd riêng trên Pi).

**Client → Server**

| Gói | Tần số | Xử lý |
|---|---|---|
| `{"t":"teleop_cmd","vx":0.20,"wz":0.0,"seq":1532,"ts":1732680000123}` | 10 Hz khi giữ phím; gửi 1 gói 0 khi nhả | §4.5. Server kẹp giới hạn, bỏ gói có `seq` không tăng, bỏ khi không giữ lease (trả `event toast LEASE_REQUIRED`, tối đa 1 lần/2 s) |
| `{"t":"estop","source":"key"}` | khi bấm | như `POST /api/control/estop` |
| `{"t":"ping","id":n}` | 2 s | trả `pong`; client tính RTT để hiện ở sidebar |

---

## 6. Điểm nối tối thiểu vào codebase hiện có (non-breaking)

Nguyên tắc: mọi điểm nối đều **có cờ tắt/bật**, mặc định chỉ bật khi đặt env. Mỗi điểm nối có test riêng. Test cũ phải vẫn xanh.

### 6.1 `Computer_vision_1/emotion_detection.py` — MJPEG `:8090`
- Bật bằng env `VISION_MJPEG_PORT=8090` (không đặt thì tắt, hành vi y như cũ).
- **Không mở thêm stream camera** và **không đổi** `create_preview_configuration(main=RGB888 …)`. Vòng lặp hiện có, sau khi đọc frame, chỉ đặt tham chiếu frame mới nhất vào một slot (`latest_frame`, có lock, giữ 1 phần tử, frame cũ bị đè).
- Thread encode riêng: nếu `stream_enabled` và có client thì resize về 640×480 nếu cần, `cv2.imencode('.jpg', q=70)`, tối đa `VISION_MJPEG_FPS=10`.
- HTTP server dùng `http.server.ThreadingHTTPServer` của stdlib (không thêm dependency):
  - `GET /stream.mjpg` — multipart;
  - `GET /snapshot.jpg`;
  - `POST /control {"stream":bool}` — chỉ bật/tắt encode và gửi, **không** gọi `picam2.stop()/close()`;
  - `GET /healthz`.
- Bind `VISION_MJPEG_BIND` (mặc định IP LAN của Pi). Header `X-CDT14-Token` bắt buộc, lấy từ env `CDT14_INTERNAL_TOKEN`.
- Ảnh stream **không** vẽ overlay. Overlay do UI vẽ từ `robot/vision/detections` và `robot/vision/person_boxes`, khớp theo `frame_ts`; nếu payload chưa có `frame_ts` thì thêm trường này, là thay đổi additive.

### 6.2 `Audio_service/main.py` + `config.py` — topic điều khiển
- Thêm `MQTT_AUDIO_CONTROL_TOPIC = "robot/audio/control"` và `MQTT_AUDIO_CONTROL_STATE_TOPIC = "robot/audio/control/state"`.
- Subscribe trong `on_connect`, cạnh các topic hiện có (`robot/audio/output`, `robot/audio/status`, `robot/navigation/moving`).
- Payload nhận: `{"cmd":"mic"|"speaker"|"volume"|"vad","value":…,"req_id":"…"}`.
  - `mic=false` thì ngừng **publish** `robot/audio/input` (vẫn đọc ALSA để VU meter còn chạy). Không phá logic gating `robot/navigation/moving`.
  - `speaker=false` thì bỏ phát nhưng **vẫn gửi** `robot/audio/ack` với status `skipped_muted`, để `camera_server.wait_for_audio_playback` không bị treo. **[VERIFY]** AI ADAM xử lý status này như "đã xong".
  - `volume` gọi `amixer` theo control đã cấu hình trong `asound.conf`.
  - `vad` cập nhật ngưỡng VAD adaptive ở runtime.
- Publish `robot/audio/control/state` (retained) sau mỗi lệnh và heartbeat 5 s:
  `{"mic":true,"speaker":true,"volume":70,"vad_threshold_dbfs":-38,"vad_state":"listening","mic_level":0.12,"spk_level":0.0,"req_id":"…","ts":…}`.
  Chỉ số mức âm (level) được publish tối đa 5 Hz trong lúc có người xem; gateway gửi `{"cmd":"meter","value":true}` khi đang mở trang 3.

### 6.3 `AI ADAM` — usage, sổ chi phí, routing runtime, REST nội bộ
1. **`src/llm_router.py` (`DeepSeekClient`):**
   - `invoke()` đọc `payload["usage"]`.
   - `stream()` gửi kèm `"stream_options":{"include_usage":true}` và đọc `usage` ở chunk cuối. **[VERIFY P4]** DeepSeek có trả usage khi stream hay không. Nếu không có, ước lượng token từ độ dài và ghi `usage_source="estimated"`.
   - Sau mỗi lượt gọi, phát callback `on_usage(usage: dict, model: str)`.
   - `LLMRouter` thêm `set_mode(mode)`, có validate như constructor. Hành vi `decide()` **giữ nguyên**.
2. **`src/cost_ledger.py` (MỚI):**
   - SQLite `AI ADAM/data/deepseek_cost.sqlite3`, bảng `calls(id, ts, turn_id, model, route_mode, reason, hit, miss, out, usage_source, cost_usd)` và bảng `settings(key, value)` chứa `daily_budget_usd` (mặc định 0.50), `auto_fallback_local_only` (mặc định true), `routing_mode`, `day_reset_at`.
   - Đơn giá đọc từ env `DEEPSEEK_PRICE_HIT_PER_M`, `DEEPSEEK_PRICE_MISS_PER_M`, `DEEPSEEK_PRICE_OUT_PER_M` (giá tham chiếu, **phải đối chiếu bảng giá hiện hành** trước khi đưa vào báo cáo) và `USD_VND_RATE`.
   - "Ngày" tính theo giờ Asia/Ho_Chi_Minh.
3. **`src/assistant.py` — chốt chặn duy nhất:** trong `is_cloud_allowed()`, **AND** thêm điều kiện `not cost_guard.locked()`, trong đó `locked = auto_fallback_local_only and today_usd >= daily_budget_usd`.
   - Vì `_can_rescue_on_cloud` đã dựa trên `cloud_permitted`, nên đường rescue khi Qwen lỗi cũng tự động bị chặn.
   - `local_only` đã được kiểm sẵn ở `LLMRouter.decide()` và `_can_rescue_on_cloud`.
   - **Bất biến:** điều kiện mới chỉ có thể biến `True` thành `False`. Thêm test hồi quy D7(b).
   - Mọi lượt bị chặn ghi log `[Cost Guard] cloud blocked: <reason>`.
4. **`src/camera_server.py` — REST nội bộ trên `:8008`** (ThreadingHTTPServer hiện có, thêm nhánh `/internal/`). Tất cả yêu cầu header `X-CDT14-Token == CDT14_INTERNAL_TOKEN`; thiếu thì trả 401. Route cũ (`/status`, `/set_speaking`, `/set_query`, `/audio.mp3`, `/audio_chunk`) không đổi.

| Route nội bộ | Nội dung |
|---|---|
| `GET /internal/ai/turns?since_id=` | `[{id,ts,text,stt:{engine,conf,ms},intent,entity,rag:[{doc,via,score}],route:{mode,provider,reason,fallback,blocked},llm:{model,ms},tts:{engine,ms},usage?,cost_usd,reply}]` (ring buffer 200) |
| `POST /internal/ai/inject` | đưa `text` vào cùng pipeline với kết quả STT, đánh dấu `source="dashboard_inject"` |
| `GET/POST /internal/ai/routing` | `{mode}` thì gọi `LLMRouter.set_mode` và lưu vào `settings` |
| `GET /internal/ai/cost` | `CostSummary {balance_usd, balance_at, today_usd, month_usd, cap_usd, auto_fallback, locked, mode, tokens:{hit,miss,out}, ds_calls_today, local_turns_today, days7:[{date,usd}], prices}` |
| `POST /internal/ai/cost/budget` · `POST /internal/ai/cost/reset_day` | cập nhật `settings` |
| `POST /internal/ai/balance/refresh` | `GET {DEEPSEEK_BASE_URL}/user/balance` (Bearer key, timeout 5 s, cache 60 s), lưu `balance_usd` (USD từ `balance_infos`) |
| `GET /internal/ai/cost/ledger.csv` | stream CSV |
| `POST /internal/tts` | dùng TTS hiện có và `publish_audio_to_pi()` để giữ nguyên chuỗi ack |

### 6.4 ROS 2 (không sửa file nào)
- Gateway chỉ **dùng** các interface có sẵn: `/cmd_vel_smoothed`, `navigate_to_pose`, `/adam/final_goal`, `/adam/final_status`, `/adam/estop`, `/adam/reset_estop`, `/adam/cancel_final`, `/adam/telemetry`, `/odom`, `/amcl_pose`, `/scan_filtered`, `/map`, `/tf`, `/collision_monitor_state`.
- `hybrid_goto.py` port **1:1** hằng số từ `run_hybrid_b2_goto`: chờ action server 3 s, bán kính 0.30 m, settle 0.35 s, chờ dừng tối đa 3 s, timeout FINAL 22 s, 1 lượt `REFINE_PI5`. Có test parity đọc AST/hằng số của file gốc để phát hiện lệch khi file gốc thay đổi.

---

## 7. Lộ trình 5 pha & Verification Gates

Mỗi gate PASS mới được sang pha tiếp. Bằng chứng (log, JSON, ảnh) lưu trong `robot_service/artifacts/cdt14/<pha>/`.

### P1 — Khung gateway, Auth, UI, chế độ mock (không cần robot)
- **Việc:**
  - dựng cấu trúc §3.1 và venv;
  - `auth`, `lease`, `audit`, `safety` chạy với publisher giả;
  - port UI từ demo đa trang sang `static/` (bỏ đăng nhập nhanh, gợi ý tài khoản và placeholder mật khẩu);
  - `mock.py` phát telemetry theo schema §5.3;
  - triển khai Zoom/Pan cho bản đồ và camera.
- **Gate G1:**
  - `pytest cdt14_dashboard/tests -q` xanh, tối thiểu gồm: hash/verify PBKDF2, login sai 5 lần thì 429, cookie flags, Origin/CSRF, ma trận role × endpoint (VIEWER gọi mọi endpoint OP đều 403, riêng `estop` 200), lease acquire/takeover/TTL, watchdog trip khi quá 300 ms, đổi mode, E-STOP;
  - `grep -RniE "123|12345|adam2026|data-quick|placeholder=\"[^\"]*pass" static/` không có kết quả liên quan đến mật khẩu;
  - mock 10 Hz đo được ≥ 9.5 Hz trong 5 phút; khung WS ≤ 3 KB p95;
  - review UI 6 trang ở 1920×1080 và 1366×768, không tràn chữ.

### P2 — ROS 2 và MQTT chỉ đọc (robot thật)
- **Việc:** `ros_node` subscribe mọi nguồn ở §6.4; `mqtt_client` subscribe `robot/#`; `StateStore` và STALE; endpoint map/teachpoints; health matrix; log nguồn rosout.
- **Gate G2:**
  - 30 phút chạy chung với `real_navigation.launch.py` mà gateway **không publish gì** (`ros2 topic info -v /cmd_vel_smoothed` chỉ thấy `velocity_smoother`);
  - lần lượt dừng từng nguồn (spine, LiDAR, MQTT broker, AI backend, vision) thì badge STALE xuất hiện đúng ngưỡng §4.7, sai lệch ≤ 0.2 s;
  - CPU gateway ≤ 15% một nhân.

### P3 — Điều khiển: lease, teleop, E-STOP, Hybrid-goto
- **Việc:** TeleopWatchdog publish `/cmd_vel_smoothed`; kiểm 8899; `hybrid_goto.py` kèm test parity; Cancel/Preempt/Resume; lưu teachpoint.
- **Gate G3 (trên sàn):**
  1. **[VERIFY]** Ở MANUAL không có publisher nào khác trên `/cmd_vel_smoothed` khi Nav2 rảnh.
  2. Teleop thẳng vào vật cản: StopCircle dừng xe và mép vỏ còn cách ≥ 12 cm (cùng tiêu chí 4.5).
  3. Lần lượt đóng tab, rút mạng Wi-Fi laptop, `kill -STOP` trình duyệt khi đang lái 0.2 m/s: xe dừng ≤ 0.5 s từ lúc mất gói; audit có `watchdog.trip`.
  4. Lặp lại 4.6 qua dashboard: E-STOP bằng tài khoản `fmeiuh` → dừng; reset bằng `fmeiuh` → 403; reset bằng `CDT14` giữ 1 s → `max_v = 0` trong 3 s; RESUME → `SUCCEEDED`.
  5. Lặp lại 4.7: Cancel dừng ≤ 0.30 s; preempt đổi đích không trôi lệnh cũ.
  6. 3 vòng `home → diem_1 → diem_2 → home` qua dashboard: sai số nằm trong dải 4.3 (vị trí ≤ 8 cm TB, góc < 3°), `esp_fault = 0`.
  7. Bật 8899 thì gateway từ chối lease (`423`).
  8. Takeover giữa 2 phiên `CDT14` khi đang lái: xe dừng trước khi đổi holder.

### P4 — Camera, Media, AI & Chi phí
- **Việc:** §6.1, §6.2, §6.3; proxy camera; trang 3, 5, 6 dùng dữ liệu thật.
- **Gate G4:**
  - **Vision:** bật MJPEG làm FPS pipeline giảm ≤ 1 fps và CPU Pi tăng ≤ 10%; bật/tắt stream 20 lần mà log **không** có `Released Picamera2 resources` hay khởi tạo lại camera; độ trễ glass-to-glass ≤ 400 ms trong LAN.
  - **Audio:** `mic=false` thì 0 gói `robot/audio/input` trong 60 s; `speaker=false` thì AI không treo chờ ack; ngưỡng VAD áp dụng ngay; trạng thái retained đúng sau khi restart service.
  - **AI:**
    - toàn bộ test hiện có của `AI ADAM/tests` xanh;
    - test mới: `local_only` + Qwen lỗi → 0 lượt gọi DeepSeek (mock HTTP);
    - vượt `daily_budget_usd` + auto-fallback → `is_cloud_allowed=False` → 0 lượt gọi cloud;
    - tắt auto-fallback → lại được gọi cloud nếu D7(b) cho phép;
    - D7(b) hồi quy: câu chứa thực thể nội bộ không bao giờ lên cloud ở cả 3 mode;
    - tổng ledger khớp tổng `usage × đơn giá` sai lệch ≤ 1e-9 USD;
    - `/user/balance` thật trả về số và key không xuất hiện trong log hay response;
    - **[VERIFY]** stream có `usage` không; nếu không, `usage_source="estimated"` hiện đúng trên UI.

### P5 — Hoàn thiện & nghiệm thu
- **Việc:** systemd `cdt14-dashboard.service` (After=network-online, Restart=on-failure); xoay vòng audit; diagnostic bundle; tài liệu vận hành 1 trang; đổi mật khẩu qua `hashpw` (tùy chọn).
- **Gate G5:**
  - soak 60 phút với 3 client đồng thời (1 OPERATOR, 2 VIEWER): WS ≥ 9.5 Hz, RSS gateway tăng ≤ 50 MB, 0 exception chưa bắt;
  - restart gateway giữa lúc AUTO: goal Nav2 vẫn an toàn (không bị gateway ghi đè lệnh), UI tự kết nối lại ≤ 5 s và hiện đúng trạng thái;
  - kiểm bảo mật: cookie flags, không plaintext/hash trong static, API key không rò, port 8080/8090 không lộ ra ngoài LAN/Tailscale (kiểm `ss -ltnp`);
  - Claude review code toàn bộ diff → PASS; người dùng xác nhận trên sàn.

---

## 8. Rủi ro & câu hỏi mở

| # | Rủi ro / câu hỏi | Xử lý |
|---|---|---|
| R1 | `velocity_smoother` có thể publish `cmd_vel_smoothed` khi rảnh, tranh với teleop | Kiểm ở G3.1. Nếu có tranh: phương án dự phòng là thêm `twist_mux` **chỉ trong launch của gateway**, theo kiểu remap mà không sửa `real_navigation.launch.py`. Cần review lại trước khi làm |
| R2 | Mật khẩu yếu theo yêu cầu | Đã có các bù đắp ở §4.1. Khuyến nghị đổi trước demo công khai |
| R3 | DeepSeek stream có thể không trả `usage` | `usage_source="estimated"` và gắn nhãn trên UI |
| R4 | Pi 5 thiếu nguồn CPU/nhiệt | Thêm `robot/system/pi_health` (script riêng) ở P2 |
| R5 | Đường FINAL không có cmd watchdog | Cancel và E-STOP luôn gọi `/adam/cancel_final`. Teleop không bao giờ dùng FINAL |
| R6 | Wi-Fi/Tailscale chập chờn (2 lần `NAV2_FAIL` ở V8) | Deadman 300 ms chỉ áp cho teleop. AUTO giữ nguyên hành vi Nav2. UI hiện RTT và STALE |
