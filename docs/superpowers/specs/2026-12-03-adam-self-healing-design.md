# Design Doc: Hệ thống Tự Chẩn đoán & Tự Phục hồi (Self-Healing) cho Robot ADAM

**Ngày:** 2026-12-03 (Rev 3 — đã vá toàn bộ R1 B1–B11/m1–m6 và R2 B1–B3/n1–n4)  
**Baseline chuẩn:** nhánh `main`, commit `dae927d` (`dae927d4b0fff9c748de704163a85ec6e7cac3ca`)  
**Phạm vi:** Robot lễ tân tự hành ADAM (ĐATN Khoa Cơ khí — IUH)  
**Đồng thiết kế:** Gemini (Host Orchestrator & Explorer) + Claude (Senior Architect & Critic)  
**Trạng thái:** R3 — **Claude PASS (cấp thiết kế)**, chờ User phê duyệt để sang `writing-plans`

---

## 1. Mục tiêu, Phi mục tiêu & Ràng buộc

### 1.1 Ý định & Lý do
Hiện tại, khi robot ADAM đang chạy chế độ tự hành (`AUTO`) và gặp sự cố phần mềm, giao tiếp hoặc lỗi mềm firmware (`esp_fault`, Nav2 `ABORTED`/costmap bẩn, `adam-nav2` chết, rớt TCP/MQTT tạm thời), robot dừng hẳn tại chỗ và phải có người đăng nhập tài khoản quản trị `CDT14` trên `cdt14_dashboard` để bấm E-STOP + Reset E-STOP hoặc khởi động lại dịch vụ thủ công (xác nhận qua `audit-20261202.jsonl`). Một robot dịch vụ tự hành phải tự phân biệt được:
- **Lỗi phần mềm / giao tiếp / lỗi mềm firmware:** tự chẩn đoán đúng nguyên nhân, tự thực hiện chuỗi phục hồi an toàn và tiếp tục nhiệm vụ khi hợp lệ.
- **Lỗi phần cứng / vật lý / bất khả kháng** (lỏng nguồn Pi 5, sụt áp kéo dài/cạn pin, đứt dây encoder, kẹt bánh cơ khí lặp lại, E-STOP do người bấm): dừng an toàn tuyệt đối, không retry mù, và thông báo rõ nguyên nhân + hướng xử lý cho nhân viên/khách.

### 1.2 Mục tiêu (Goals)
1. Tự phát hiện, phân loại và tự gỡ các lỗi phần mềm/giao tiếp/firmware mềm ở cả tầng Pi 5 (ESP32/Serial/LiDAR) và tầng Laptop (ROS 2/Nav2/AMCL/FinalPose/MQTT/systemd).
2. Tự nối lại hành trình tự hành đang chạy dở một cách có kiểm soát (qua **Single Goal Lease**), đảm bảo không bao giờ tự chạy đi khi khách đã rời khỏi hoặc khi người vận hành đã chiếm quyền / bấm E-STOP.
3. Bảo đảm an toàn tuyệt đối bằng **Circuit Breaker bền vững**, kiểm định **Probation (`T_settle`)** chống vòng lặp lỗi giả, và phân tách rạch ròi lệnh người dùng vs lệnh tự động.
4. Giữ nguyên **100% hành vi baseline `dae927d` từng byte** khi toàn bộ feature flag ở trạng thái mặc định (`false`/`off`).

### 1.3 Phi mục tiêu (Non-Goals)
- **Không sửa firmware ESP32** (`firmware_esp32/*`), giữ nguyên kết quả nghiệm thu bench M4/C8 (`dual_v2_core.h`).
- **Không sửa code `Audio_service` và `Adam_face_tablet`** (`ADAM_BARGE_IN_MODE=off`, `aplay boost_factor=1.5`, mic INMP441 RMS VAD nguyên bản, chạm màn hình ngắt nói/đánh thức); mọi cảnh báo âm thanh chỉ đi qua các interface đã có sẵn (`POST http://127.0.0.1:8008/internal/tts` của AI ADAM và topic MQTT `robot/audio/output` dùng đúng JSON envelope sẵn có của `Audio_service`). *(Riêng `AI ADAM` được phép thêm 1 endpoint đọc cộng thêm `GET /internal/ai/conversation` phục vụ kiểm tra TTL hội thoại.)*
- **Không làm vỡ `FACE_TURN` (`97f743e`)** và **điều hướng tầng X3 (`2c2c9c5`, `17b9610`, `0f784b3`)**.
- **Không tự động sửa lỗi phần cứng** và không cố ép quay bánh khi nghi ngờ kẹt cơ khí thật hoặc mất nguồn/sụt áp.

### 1.4 Điều tối kỵ (Anti-Goals)
- **Tuyệt đối không bao giờ tự mở chốt `manual_estop` do con người bấm** (0 ngoại lệ).
- **Không bao giờ tự mở Circuit Breaker đang `OPEN`** (mọi breaker `OPEN`, kể cả lớp `SOFT`, đều bắt buộc có người xác nhận `ACK_AND_RESUME`).
- **Không bao giờ để xảy ra vòng lặp `CLEAR -> chạy -> FAULT -> CLEAR` vô hạn** hoặc vòng lặp restart `systemd` vô hạn.
- **Không bao giờ tự xoay mù `global_localize`** trên hành lang tầng X3 đối xứng (nút `global_localize` thủ công của người trên Dashboard vẫn giữ nguyên).
- **Không bao giờ tự resume một goal của AI ADAM** khi hội thoại đã hết hạn hoặc camera không còn thấy khách; **không bao giờ tự resume** sau khi người bấm E-STOP (`PAUSED_HUMAN`).
- **Không bao giờ restart `adam-nav2.service`** khi bánh xe đang chuyển động hoặc `FinalPoseController` đang chạy.

### 1.5 Ràng buộc kỹ thuật đã xác minh từ mã nguồn (`dae927d`)
1. **Pi 5 chỉ chấp nhận đúng 1 kết nối TCP (`adam_spine.py:2171` dùng `listen(1)`):** Kết nối duy nhất đó thuộc về `adam_spine_bridge` (chạy trong `adam-base.service`). Supervisor trên Laptop **không được mở kết nối TCP thứ hai** tới Pi 5 — mọi lệnh Laptop → Pi phải đi qua ROS topic tới `adam_spine_bridge` rồi chuyển thành dòng CSV qua TCP. Hệ quả: khi `adam-base.service` chết, Laptop mất đường ra lệnh xuống Pi; Tầng 1 trên Pi 5 bắt buộc tự vận hành an toàn độc lập.
2. **Định dạng TCP Pi → Laptop là dòng CSV có tiền tố (`adam_spine_bridge.py:1038-1048`):** `ODOM,`, `SCAN2,`, `STATE,`, `FINAL_DONE,`… (gói battery dạng JSON `"type"` là payload MQTT, không phải TCP). Vì vậy gói heal trên TCP bắt buộc dùng tiền tố `HEAL,` và `HEAL_ACK,`.
3. **`adam-nav2.service` chạy kèm `adam_nav_bridge` (`launch_nav_bridge:=true`):** Khi restart `adam-nav2.service`, `adam_nav_bridge` bị tắt theo. Vì vậy **Single Goal Lease phải đặt trong `adam-supervisor.service`** để sống xuyên qua lần restart Nav2.
4. **Các unit systemd hiện tại chưa có `StartLimitBurst`/`StartLimitIntervalSec`:** `adam-base`, `adam-ai`, `cdt14-dashboard` đang có `Restart=on-failure` + `RestartSec=3` vô hạn. P0 sẽ bổ sung `StartLimitIntervalSec=300` và `StartLimitBurst=5` trong section **`[Unit]`** *(lưu ý: đây là thay đổi hành vi bảo vệ có chủ đích ở P0 — sau 5 lần crash trong 5 phút, unit sẽ dừng ở trạng thái `failed` thay vì restart vô hạn)*.
5. **`D2_WATCHDOG` (480 ms) là nhịp giữa Pi 5 và ESP32**, không phải giữa Laptop và Pi 5 (watchdog 150/350 ms của Pi đã chặn trước). Khi `D2_WATCHDOG` tái phát, nghi phạm là Pi treo, USB serial lỗi, hoặc sụt áp nguồn.
6. **Bất cập hiện hữu trong `adam_spine.py`:** `reset_estop()` (dòng 1512) đang gộp chung mở `manual_estop` và gửi `CLEAR` xuống MCU; nhánh `if s == "CLEAR"` (dòng 1920) đang bypass thẳng xuống MCU không qua kiểm tra chính sách.

---

## 2. Các Phương án Kiến trúc Đã Cân nhắc

| Phương án | Mô tả | Đánh đổi (Tradeoffs) | Quyết định |
|---|---|---|---|
| **Hướng 1: Tập trung trên Laptop** | Toàn bộ logic tự gỡ chạy trong `cdt14_dashboard` trên Laptop | Dễ tập trung log nhưng **thất bại khi đứt TCP/Wi-Fi/Tailscale** (`audit-20261202` ghi nhận `esp32_stale` + TCP disconnected); phản xạ an toàn không được phụ thuộc mạng | **Loại** |
| **Hướng 2: Tự phục hồi 2 tầng (Pi 5 Phản xạ + Laptop Supervisor tách riêng)** | Tầng 1 (`self_healing_pi.py` trong `adam_spine.py`) nắm toàn quyền MCU/serial/LiDAR/breaker; Tầng 2 (`adam-supervisor.service` tách khỏi web FastAPI) nắm ROS/Nav2/lease/announce | Phải đồng bộ thêm module lên Pi 5 và tuân thủ giao thức qua `spine_bridge`, nhưng **sống độc lập khi rớt mạng**, không bị giết khi restart Dashboard UI, không đụng firmware ESP32, tách quyền sạch sẽ | **Chọn** |
| **Hướng 3: ROS 2 Node độc lập hoàn toàn** | Tạo ROS 2 node `adam_health_supervisor` dùng `diagnostic_updater` | Phụ thuộc chính DDS/ROS sống mới chạy được; không đọc trực tiếp ESP/MQTT/pin; dễ tranh quyền với `NavStackManager` | **Loại** |

---

## 3. Kiến trúc Tổng thể & Ma trận Quyền (Authority Matrix)

```
ESP32 ──serial── Pi 5: adam_spine (+ self_healing_pi.py)   [Tầng 1: Duy nhất gửi CLEAR / LiDAR / Serial / Breaker Store]
                   │ TCP (1 client duy nhất: listen(1))      │ MQTT (1883): robot/system/heal (retained) + LWT online
Laptop: adam-base (adam_spine_bridge) ── ROS 2 ── adam-supervisor.service   [Tầng 2: Nav2 / Systemd / Goal Lease / Announce]
                                                      │ ROS/MQTT status
                                          cdt14-dashboard.service (Web UI + Lệnh người vận hành)
```

### 3.1 Ma trận Quyền (Single Authority per Action)

> **Nguyên tắc bất biến:** **Pi 5 là bên duy nhất được phép gửi lệnh `CLEAR` xuống ESP32**, và mọi lệnh `CLEAR` bắt buộc đi qua hàm gate duy nhất `try_clear(origin, epoch)`.

| Hành động | Bên duy nhất có quyền thực thi | Ghi chú ràng buộc |
|---|---|---|
| Gửi `CLEAR` xuống MCU ESP32 | **Chỉ Pi 5** (`try_clear(origin, epoch)`) | Laptop chỉ đề nghị qua `AUTO_CLEAR`; Pi tự quyết theo policy |
| Mở chốt `manual_estop` | **Chỉ con người** (Dashboard / Tablet) | Qua lệnh `RESET_ESTOP` (chỉ mở chốt, không mở breaker `OPEN`) |
| Mở Circuit Breaker đang `OPEN` | **Chỉ con người** | Qua lệnh `ACK_AND_RESUME` (`OPEN → HALF_OPEN` + gọi `try_clear(origin=human)`) |
| Recover LiDAR, serial ESP32 | **Pi 5** | Giữ fail-closed trong toàn bộ quá trình |
| Clear costmap, AMCL nomotion, VPR re-init từ anchor | **Laptop Supervisor** | Cấm tự gọi `global_localize`; VPR re-init có flag riêng mặc định OFF |
| Cancel goal Nav2 / dừng xe khi chủ lease chết | **Laptop Supervisor** | Khi chủ lease đang `ACTIVE` quá `heartbeat_timeout_s` (6 s) |
| Restart `adam-nav2.service` | **Laptop Supervisor** | Unit giữ `Restart=no`; cấm restart khi xe đang chạy hoặc đang `FINAL` |
| Restart `adam-base`, `adam-ai`, `cdt14-dashboard`, `adam-supervisor` | **`systemd`** (có `StartLimit` ở `[Unit]`) | Supervisor chỉ quan sát; nếu rơi `failed`, supervisor được `reset-failed` + start tối đa **1 lần / 30 phút** |
| Gửi goal Nav2 | **Chỉ chủ Single Goal Lease đang `ACTIVE`** | `HybridGoto` hoặc `adam_nav_bridge` |
| Teleop / Lái tay / Thao tác thủ công | **Con người** | Supervisor chuyển sang `PASSIVE` ngay lập tức tối thiểu 60 s |

### 3.2 Quy tắc Ưu tiên & Điều kiện vào `PASSIVE` (m6)
**Con người (`human`) > Pi 5 Tầng 1 > Laptop Supervisor Tầng 2 > AI ADAM.**  
Các thao tác của con người làm Supervisor hủy recovery đang chạy và giữ trạng thái **`PASSIVE` tối thiểu 60 giây** kể từ thao tác cuối cùng:
1. Nhận hoặc gia hạn `ControlLease` ở chế độ `MANUAL`.
2. Gửi bất kỳ khung lệnh `teleop_cmd` (WASD/Joystick) nào.
3. Chuyển chế độ sang `MANUAL`.
4. Bấm `ESTOP` (`human_dash`, `human_tablet`, `human_legacy`).
5. Bấm thủ công trên Dashboard: `nav.goto`, `nav.cancel`, `confirm_pose`, `global_localize`.

---

## 4. Giao thức Laptop ↔ Pi 5

### 4.1 Đường truyền, Tin cậy & Tương thích phiên bản (B1, m3, m5)
- **Lệnh (Laptop → Pi):** `adam-supervisor` / `cdt14-dashboard` → ROS 2 topic `/adam/heal/cmd` (`std_msgs/String`, JSON chứa `cmd_id`, QoS `RELIABLE`) → `adam_spine_bridge` → dòng CSV qua TCP. Bên gửi retry mỗi **`1.0 s` (tối đa 3 lần)** cho tới khi nhận được `HEAL_ACK` khớp `cmd_id`.
- **Trạng thái (Pi → Laptop):** `adam_spine.py` → dòng CSV có tiền tố **`HEAL,<json_gọn>\n`** và **`HEAL_ACK,<cmd_id>,<ok>,<code>,<epoch>\n`** qua TCP → `adam_spine_bridge` → ROS 2 topic `/adam/heal/status` (`std_msgs/String`, JSON, QoS `TRANSIENT_LOCAL` + `RELIABLE`).
- **Kênh đọc dự phòng (khi `adam-base` chết):** Pi 5 publish cùng payload lên MQTT `robot/system/heal` (`retain=True`, kèm `ts_wall`, `ts_mono`, `seq`) và thiết lập **MQTT LWT** trên **`robot/system/heal/online`** (`"1"` khi nối, `"0"` khi rớt đột ngột, cả hai `retain=True`). Vì Pi không có RTC, mọi bên đọc MQTT bắt buộc đánh giá độ tươi theo **thời điểm Laptop nhận gói (đồng hồ monotonic `<= 5.0 s`) + `seq` tăng dần + `online == "1"`**, và coi gói retained đầu tiên (`msg.retain == True`) là `STALE` cho tới khi nhận được gói live (`ts_wall` chỉ dùng để hiển thị).
- **Lệch phiên bản & An toàn E-STOP (Handshake, R2-B1):**
  - `adam_spine_bridge` cũ gặp tiền tố `HEAL,` / `HEAL_ACK,` sẽ bỏ qua qua chuỗi `if/elif` (kiểm chứng bằng unit test).
  - `adam_spine_bridge` mới **chỉ được gửi lệnh heal (`AUTO_CLEAR`, `RECOVER_*`, `ACK_AND_RESUME`, `LEASE_MIRROR`, `ESTOP_ORIGIN`, `RESET_ESTOP` có tham số) sau khi đã nhận ít nhất 1 dòng `HEAL,`** từ Pi (handshake). Nếu chưa thấy `HEAL,`, bridge từ chối lệnh heal với mã `PI_HEAL_UNSUPPORTED`.
  - **An toàn tuyệt đối cho `ESTOP` khi lệch phiên bản:** `adam_spine_bridge` **luôn gửi `ESTOP\n` nguyên dạng cũ trước** để spine cũ (`s == "!" or s == "ESTOP"`, `adam_spine.py:1914`) chắc chắn dừng xe; chỉ sau handshake (và khi flag bật) mới gửi thêm dòng metadata riêng `ESTOP_ORIGIN,<origin>\n`. Tương tự, khi chưa handshake hoặc khi flag tắt, bridge chỉ gửi `RESET_ESTOP\n` nguyên dạng cũ (bảo đảm Golden Replay khớp từng byte). `adam_spine.py` mới parse cả dạng cũ và dạng mới bất kể flag.
  - **Chống trùng lệnh theo `cmd_id` (n1):** Pi 5 duy trì cache vòng (ring buffer) **64 `cmd_id` gần nhất → `HEAL_ACK` tương ứng**. Khi Laptop retry cùng `cmd_id` (kể cả `RECOVER_BEGIN,<cmd_id>,new,<reason>`), Pi trả lại đúng `HEAL_ACK` và `epoch` cũ, tuyệt đối không cấp epoch trùng.
- Giữ nguyên tương thích ngược các service cũ `/adam/estop` và `/adam/reset_estop`.

### 4.2 Lệnh TCP mới (Laptop → Pi, dạng dòng CSV)

| Lệnh TCP | Ngữ nghĩa | Pi 5 từ chối khi |
|---|---|---|
| `ESTOP` + `ESTOP_ORIGIN,<origin>` | Bridge **luôn gửi `ESTOP` trước**, rồi gửi `ESTOP_ORIGIN,<origin>` sau handshake. `origin ∈ {human_dash, human_tablet, human_legacy}` — **chỉ 3 origin này được chốt `manual_estop=True`.** Lệnh `!`/`ESTOP` không kèm `ESTOP_ORIGIN` tự gán `human_legacy`. *(Lệnh giọng nói khách `"dừng lại"` chuyển thành `PAUSE` lease ở Laptop, không gửi ESTOP; Supervisor không bao giờ dùng ESTOP mà chỉ dùng `RECOVER_BEGIN`.)* | Không bao giờ từ chối |
| `RESET_ESTOP,<cmd_id>,<operator>` | Chỉ gửi sau handshake (trước handshake gửi `RESET_ESTOP`). Khi `ADAM_HEAL_SPLIT_RESET=true`: **chỉ mở chốt `manual_estop`**, sau đó gọi `try_clear(origin=human)` nếu breaker đang `CLOSED` | Breaker đang `OPEN`: vẫn mở `manual_estop` nhưng **không** `CLEAR`, trả `HEAL_ACK` với `ok=false, code=BREAKER_OPEN_NEED_ACK` |
| `ACK_AND_RESUME,<cmd_id>,<key\|*>,<operator>` | Người xác nhận đã kiểm tra/sửa xong: kiểm tra `manual_estop=false` VÀ không còn điều kiện `HARD` nào hiện diện → chuyển breaker `OPEN → HALF_OPEN` → **gọi ngay `try_clear(origin=human)`** để gỡ trạng thái `FAULT` trên ESP32 (tránh kẹt cứng) | `manual_estop=True`, hoặc bất kỳ điều kiện `HARD` nào (`undervoltage_now`, `batt:low`, `lidar:HW_FAIL`, `serial_down`) vẫn đang hiện diện |
| `RECOVER_BEGIN,<cmd_id>,<epoch\|new>,<reason>` | Supervisor yêu cầu Pi giữ khóa vận động `recovering`. Nếu tham số là **`new`**, **Pi tự cấp epoch mới** và trả trong `HEAL_ACK` | `epoch` có `boot_id != current_boot_id` hoặc `counter < current_counter` (`STALE_EPOCH`) |
| `RECOVER_EXTEND,<cmd_id>,<epoch>` | Supervisor gửi định kỳ mỗi **5 s** trong lúc recovery dài (ví dụ restart `adam-nav2` backoff 90 s + bring-up) để gia hạn timer 30 s của interlock `recovering` | `epoch` không khớp epoch đang giữ |
| `RECOVER_END,<cmd_id>,<epoch>,<ok\|fail>` | Nhả interlock `recovering`. Nếu `ok` và trước đó đã `CLEAR`, Pi chuyển sang `PROBATION` | `epoch` không khớp |
| `AUTO_CLEAR,<cmd_id>,<epoch>,<fault>` | Supervisor đề nghị Pi `CLEAR`. Idempotent theo `epoch`: nếu Pi đã tự `CLEAR` trước đó thì trả `ok=true, code=ALREADY_CLEARED` | `manual_estop=True`, breaker `OPEN`, lớp `HARD`/`SW_DEFECT`, đang/mới sụt áp, xe chưa đứng yên, hoặc `<fault>` không khớp fault hiện tại |
| `LEASE_MIRROR,<active:0\|1>` | Supervisor đồng bộ trạng thái lease `ACTIVE` xuống Pi (phục vụ phát hiện `pi:unexpected_reboot`) | Không từ chối |
| `CLEAR` (raw legacy) | Khi `ADAM_HEAL_BLOCK_RAW_CLEAR=true`: chuyển vào `try_clear(origin=raw_legacy)` + ghi log cảnh báo bypass | Theo toàn bộ policy của `try_clear` |

> **Timeout chống kẹt interlock:** Nếu Pi đang giữ `recovering` mà quá **30 giây** không nhận `RECOVER_EXTEND` hay `RECOVER_END` (supervisor chết giữa chừng), Pi tự nhả `recovering` và chuyển **`HOLD_NO_SUPERVISOR`** (xe giữ đứng yên an toàn).

### 4.3 Định dạng `HEAL` & `HEAL_ACK` (Pi → Laptop)
- Gửi `HEAL,<json_gọn>\n` ở tần số **2 Hz** và **ngay lập tức** khi chuyển trạng thái (chỉ phát khi `ADAM_HEAL_PI_ENABLE=true`):
```text
HEAL,{"v":1,"boot_id":"a1b2c3d4","seq":1234,"ts_wall":1796309400.1,"ts_mono":412.3,"heal_state":"HOLD","recovery_epoch":"a1b2c3d4-0042","estop_origin":null,"manual_estop":false,"interlocks":["recovering"],"esp":{"state":"FAULT","fault":1,"class":"SOFT"},"breakers":{"esp:WATCHDOG":{"st":"CLOSED","n":1,"win_s":600},"global":{"st":"CLOSED","n":1}},"probation":null,"power":{"undervoltage_now":false,"undervoltage_s":0.0,"undervoltage_recent_s":null,"throttled_hex":"0x0","batt_v":22.8,"batt_warn":0},"lidar":{"state":"OK","restarts":0},"link":{"laptop":"OK","lost_s":0.0},"final":"IDLE"}
```
- Phản hồi tức thì cho mỗi lệnh có `cmd_id`:
```text
HEAL_ACK,cmd-9812,1,OK,a1b2c3d4-0042
HEAL_ACK,cmd-9813,0,MANUAL_ESTOP_LATCHED,a1b2c3d4-0042
```
- **Quy tắc so sánh `recovery_epoch`:** Định dạng `<boot_id[:8]>-<counter>` (`counter` số nguyên lưu bền trên Pi). Khi so sánh: tách `(boot_id, counter)`; nếu `boot_id != current_boot_id` → từ chối ngay (`STALE_BOOT_ID`); chỉ so sánh số nguyên `counter` khi cùng `boot_id`.

### 4.4 Luồng Trình tự Phối hợp Pi 5 ↔ Supervisor khi có Lỗi `SOFT` (B4)
```mermaid
sequenceDiagram
    participant ESP as ESP32
    participant Pi as Pi 5 (adam_spine T1)
    participant Sup as Laptop (adam-supervisor T2)
    participant Lease as Chủ Lease (HybridGoto / NavBridge)

    ESP->>Pi: $T FAULT=1 (WATCHDOG)
    Pi->>Pi: Phân loại SOFT, cấp epoch E1, giữ HOLD
    Pi-->>Sup: HEAL(state=HOLD, epoch=E1, fault=1)
    alt Supervisor sống (trong 3.0 s)
        Sup->>Lease: Lease -> PAUSED_RECOVERY (tạm dừng heartbeat timer)
        Sup->>Pi: RECOVER_BEGIN,c1,E1,esp_watchdog
        Pi-->>Sup: HEAL_ACK,c1,1,OK,E1 (khóa interlock recovering)
        Sup->>Sup: Cancel FINAL + Clear 2 costmap + kiểm tra AMCL
        Sup->>Pi: AUTO_CLEAR,c2,E1,1
        Pi->>Pi: try_clear(auto, E1) -> gửi CLEAR xuống ESP32
        Pi-->>Sup: HEAL_ACK,c2,1,OK,E1 (hoặc ALREADY_CLEARED)
        Sup->>Pi: RECOVER_END,c3,E1,ok
        Pi->>Pi: Nhả recovering -> PROBATION(E1)
        Pi-->>Sup: HEAL(state=PROBATION, epoch=E1)
        Sup->>Lease: Phát READY(E1) -> Chủ Lease tự kiểm tra & resume goal
    else Supervisor im lặng > 3.0 s (khi PI_AUTOCLEAR_SOFT=true)
        Pi->>Pi: Hết 3 s chờ -> try_clear(pi_local, E1), vẫn giữ HOLD (không tự chạy)
        Note over Pi,Sup: Nếu Supervisor gửi AUTO_CLEAR sau đó -> trả ALREADY_CLEARED (idempotent)
    end
```

---

## 5. Thiết kế Tầng 1 — Pi 5 (`adam_spine`)

### 5.1 Ranh giới File & Tách biệt IO
- **`robot_service/adam_spine/self_healing_pi.py` (mới):** Logic thuần Python, **không làm IO trực tiếp**, `clock_fn` inject từ ngoài. Gồm: `FaultClassifier`, `Breaker` / `BreakerBank`, `BreakerStore`, `SettleVerifier`, `LidarRecoveryLadder`, `PowerMonitor`, `PiHealFSM`.
- **`robot_service/adam_spine/adam_spine.py`:** Chỉ gắn hook nhẹ; **khi toàn bộ flag tắt, mọi hook là no-op tuyệt đối (0 byte thay đổi)**. Bao gồm: `on_esp_fault_change`, gate trong `reset_estop()` và nhánh `CLEAR`, lệnh TCP mới trong `handle_tcp_line()`, các lý do interlock (`recovering`, `breaker_open`, `undervoltage`, `hold_no_supervisor`), thread nền riêng **1 Hz** đọc trạng thái nguồn/sụt áp, và xuất `HEAL,` / MQTT retained + LWT.
- **`robot_service/adam_spine/pi_health_publisher.py`:** Bổ sung `throttled_hex`, `undervoltage_now`, `undervoltage_occurred` (ưu tiên đọc sysfs hwmon `in0_lcrit_alarm` của `rpi_volt`; fallback `vcgencmd get_throttled` timeout `0.5 s`).

### 5.2 Bảng Phân loại Lỗi 5 Lớp (Đã đối chiếu trực tiếp `dual_v2_core.h` & `battery_estimator.h`)

| Fault Key | Điều kiện kích hoạt (code thật) | Lớp | Ngân sách Breaker | Quy tắc đặc biệt |
|---|---|---|---|---|
| `esp:WATCHDOG` (1) | `(ms - heartbeat_ms) > 480` | **SOFT** | 3 lần / 10 phút | Kèm sụt áp trong `±10 s` → nâng **HARD** |
| `esp:DEADLINE` (2) | Quá `duration_s + 1` hoặc overtravel guard | **SOFT** | 3 lần / 10 phút | — |
| `esp:TIMING` (7) | `dt > 40 ms` | **SOFT** | 3 lần / 10 phút | Kèm sụt áp trong `±10 s` → nâng **HARD** |
| `esp:STALL1` (3), `esp:STALL2` (4) | `stall_ms >= 800` | **AMBIGUOUS** | 1 lần / 30 phút | Tái phát trong probation → `OPEN` (**HARD**). LiDAR `< 0.25 m` phía trước → gắn `collision_suspected`, chỉ CLEAR khi supervisor xác nhận AMCL tốt |
| `esp:DIVERGENCE` (6) | `fabs(error) > divergence` | **AMBIGUOUS** | 1 lần / 30 phút | Tái phát trong probation → `OPEN` (**HARD**) |
| `esp:VEL_REVERSAL` (11) | Bánh quay ngược lệnh trong `D2_VEL` | **AMBIGUOUS** | 1 lần / 30 phút | Tái phát trong probation → `OPEN` (**HARD**) |
| `esp:POLARITY` (5) | `pwm > 40 && signed_rpm < -3` | **HARD** | 0 (**OPEN ngay lần đầu**) | Dừng cứng + báo kiểm tra dây động cơ/encoder |
| `esp:TIMER` (9) | `!timer_healthy` (`d2_clear()` từ chối) | **HARD** | 0 (**OPEN ngay lần đầu**) | Chỉ xét `AMBIGUOUS` nếu bench sau này chứng minh reset MCU bằng RTS/EN an toàn |
| `esp:BOTH_PULSES_LOST` (10) | Cả 2 encoder im `>= 300 ms` khi chạy | **HARD** | 0 (**OPEN ngay lần đầu**) | Dừng cứng + báo kiểm tra nguồn motor / jack encoder |
| `esp:CONFIG` (8) | `pi_controller_step` lỗi tham số | **SW_DEFECT** | 0 (**OPEN ngay lần đầu**) | Dừng + báo lỗi phần mềm cần dev |
| `serial:esp` | Mất kết nối USB serial ESP32 | **SOFT** | 5 lần / 10 phút | Kèm sụt áp trong `±10 s` → **HARD** |
| `lidar:stale` | Mất gói LiDAR `> 0.50 s` | **SOFT** | 3 lần / 10 phút | Chạy theo bậc thang LiDAR (mục 5.6) |
| `power:undervoltage` | `undervoltage_now == True` liên tục **`>= 1.0 s`**, HOẶC trùng bất kỳ fault nào trong `±10 s` *(sụt thoáng qua `< 1.0 s` không kèm fault chỉ ghi `WARN`, P0 thu dữ liệu đo thực tế trước)* | **HARD** | 0 (**OPEN ngay lần đầu**) | Dừng an toàn, không retry |
| `batt:low` | `battery.warning == 2` (`<= 10%`, `battery_estimator.h:24`) HOẶC `batt_v <= 20.0 V` (trong dải pin 6S `19.8–24.2 V`) liên tục `>= 3.0 s` khi không sạc *(ngưỡng `20.0 V / 3.0 s` sẽ được hiệu chỉnh lại bằng dữ liệu sụt áp khi tăng tốc thu ở P0 shadow — n3)* | **HARD** | 0 (**OPEN ngay lần đầu**) | Dừng an toàn, yêu cầu sạc |
| `pi:unexpected_reboot` | Khởi động đọc `heal_state.json` thấy `clean_shutdown == false` VÀ (`had_motion_in_last_60s == true` HOẶC `lease_active == true`) (m1) | **HARD** | 0 (**OPEN ngay lần đầu**) | Nghi lỏng dây nguồn Pi 5; dừng + báo người |
| `manual_estop` | Người bấm E-STOP (`human_dash`, `human_tablet`, `human_legacy`) | **HUMAN_LATCH** | 0 | Chỉ người mở bằng `RESET_ESTOP` |
| `global` (tổng) | Mọi sự kiện recovery hợp nhất | — | **6 lần / 30 phút** | Vượt ngưỡng → `OPEN` (`NEEDS_HUMAN`) |

### 5.3 Điều kiện Gate `try_clear(origin, epoch)` (Phải thỏa TẤT CẢ)
1. `manual_estop == False`.
2. Breaker của `key` và `global` đang **`CLOSED`**, HOẶC đang **`HALF_OPEN`** (chỉ có được sau khi người bấm `ACK_AND_RESUME`; **không có cơ chế tự động half-open** — B3).
3. Lớp lỗi là `SOFT` còn ngân sách, HOẶC là `AMBIGUOUS` còn ngân sách **VÀ `ADAM_HEAL_AMBIGUOUS=true`** (khi `ADAM_HEAL_AMBIGUOUS=false`, lỗi `AMBIGUOUS` chỉ được clear bởi `origin=human` — n2). Riêng `origin=human` được phép khi breaker `CLOSED` hoặc `HALF_OPEN`.
4. Không có `power:undervoltage` hiện tại và trong **60 giây** gần nhất; không có `batt:low`.
5. Encoder xác nhận xe đứng yên liên tục **`>= 1.0 s`**.
6. `FinalPoseController` và `FACE_TURN` đã hủy sạch.
7. Serial tới ESP32 đang sống.
8. Khi breaker đang `CLOSED`: đã qua thời gian backoff lũy thừa (`2 s → 5 s → 15 s`).

> **Điều kiện thoát trạng thái `HOLD` (R2-B2):** `CLEAR` không tự cho xe chạy lại.
> - **Chế độ 2 tầng chuẩn (P2+):** Pi chỉ thoát `HOLD` khi nhận `RECOVER_END(ok)` từ Supervisor hoặc người bấm `RESET_ESTOP` / `ACK_AND_RESUME`.
> - **Chế độ P1 Pi-only (khi chưa bật `ADAM_SUPERVISOR_ACT`):** Được điều khiển bởi flag riêng **`ADAM_HEAL_PI_STANDALONE_RELEASE`** (mặc định `false`, chỉ bật trong thử nghiệm độc lập P1 và tắt đi khi lên P2): riêng với lỗi `SOFT`, sau khi `CLEAR` thành công + đứng yên `2.0 s` không tái phát, Pi tự chuyển `HOLD → PROBATION` để nghiệm thu trọn vòng tự gỡ ở P1 mà không bị kẹt `HOLD` vĩnh viễn. Khi flag này tắt, Pi giữ nguyên `HOLD` chờ `RECOVER_END(ok)`.

### 5.4 Kiểm định Khỏi Lỗi (`SettleVerifier` — Probation)
- Sau khi `CLEAR` + `RECOVER_END(ok)`, Pi vào **`PROBATION`** cho `key` vừa gỡ.
- **Đạt (PASS)** khi tích lũy đủ **`>= 5.0 s` có lệnh chuyển động thực tế** VÀ đi được **`>= 0.30 m`** (hoặc xoay **`>= 30°`** đối với lệnh quay) mà không tái phát cùng `key`. Thời gian đứng yên không được tính.
- **Tái phát trong `PROBATION`:**
  - `AMBIGUOUS` → chốt breaker `OPEN` (**HARD**).
  - `SOFT` → cộng 1 lần vào cửa sổ trượt breaker (vượt ngân sách → `OPEN`).
  - `HALF_OPEN` (sau `ACK_AND_RESUME`) mà đạt Probation → về `CLOSED`; nếu tái phát trong Probation → quay lại `OPEN` ngay.
- Cửa sổ trượt (sliding window): một lần probation PASS không xóa bộ đếm lịch sử trong cửa sổ.

### 5.5 Lưu bền Circuit Breaker (`BreakerStore`)
- Đường dẫn: `/var/lib/adam/heal_state.json` (thuộc sở hữu user chạy `adam-spine`).
- Ghi atomic: `.tmp` → `fsync` file → `os.replace()` → `fsync` thư mục. Lưu `clean_shutdown=true` khi tắt bình thường (`SIGTERM`/`SIGINT`). **Mỗi khi `LEASE_MIRROR` thay đổi giá trị `lease_active`, phải ghi bền ngay xuống đĩa** (cùng `had_motion_ts`) để phát hiện `pi:unexpected_reboot` chính xác khi mất nguồn đột ngột (n4).
- Lưu cả `wall_ts` lẫn `boot_id` cho từng sự kiện lỗi; **nếu đồng hồ nhảy lùi (`now < event_ts`) không cho phép sự kiện hết hạn sớm**.
- File hỏng: đổi tên sang `.corrupt`, khởi động ở trạng thái bảo thủ (`global = HALF_OPEN` + báo người).

### 5.6 Bậc thang Khôi phục LiDAR (`ADAM_HEAL_LIDAR_RECOVER`, m2)
1. `lidar_down > 2.0 s`: đóng/mở lại cổng `/dev/rplidar` và driver trong process.
2. Còn lỗi sau `5.0 s`: USB unbind/bind xác định thiết bị qua udev **`by-path`** (kèm `assert lidar_usb_dev != esp32_usb_dev` để tuyệt đối không reset nhầm CH340 ESP32), thực thi qua udev rule hoặc sudoers giới hạn đúng 1 lệnh.
3. Vẫn lỗi: `LIDAR_HW_FAIL` (**HARD**, breaker `OPEN`).
- Giữ fail-closed (`emergency_stop=True`) trong suốt quá trình. Riêng sau khi `LidarRecoveryLadder` chạy, yêu cầu scan tươi liên tục **`>= 3.0 s`** mới nhả *(không thay đổi logic nhả bình thường của `update_reflex()` khi ladder không kích hoạt)*.

### 5.7 Mất Kết nối Laptop (Tách 2 flag rõ ràng — B5)
- **Flag 1 — `ADAM_HEAL_LINKLOSS_HOLD` (mặc định `false`):** Khi không đang `FINAL`, mất kết nối TCP Laptop **`> 3.0 s`** (tránh nhạy với jitter Tailscale ngắn) → Pi chuyển **`HOLD_NO_SUPERVISOR`** (giữ tốc độ 0).
  - **Điều kiện thoát `HOLD_NO_SUPERVISOR`:** Kết nối TCP Laptop ổn định liên tục **`>= 2.0 s`** VÀ nhận `RECOVER_END(ok)` cho epoch khôi phục link từ Supervisor (hoặc người bấm `RESET_ESTOP` / `ACK_AND_RESUME`).
  - Khi link trở lại, Supervisor xử lý link-restore **trước tiên** và **không tính** các lần Nav2 `ABORTED` xảy ra trong cửa sổ `HOLD_NO_SUPERVISOR` vào ngân sách `nav:aborted`.
- **Flag 2 — `ADAM_HEAL_FINAL_LINKLOSS_ABORT` (mặc định `false`):** Khi đang `FINAL` hoặc `FACE_TURN`, mất link **`> 1.0 s`** → hủy `FINAL`/`FACE_TURN`, dừng xe, đặt `final = ABORTED_LINK_LOSS`. Không tự chạy tiếp khi có link lại.
- **Mất link `> 30 s` (P3, R2-B3):** Pi publish file `.wav` cảnh báo thu sẵn lên Mosquitto cục bộ `127.0.0.1:1883` topic **`robot/audio/output` (QoS 1)** theo **đúng JSON envelope của `publish_audio_to_pi`** (`message_id`, `seq`, `turn_id`, dữ liệu WAV, khớp hợp đồng ACK `queued` của `Audio_service`) thông qua helper dùng chung có contract test — không sửa `Audio_service`.

---

## 6. Thiết kế Tầng 2 — Laptop (`adam-supervisor.service`)

### 6.1 Kiến trúc Process & Systemd
- Package mới: `robot_service/cdt14_dashboard/supervisor/`, chạy độc lập bằng `python -m cdt14_dashboard.supervisor` dưới unit `adam-supervisor.service`.
- Node ROS 2 riêng (`adam_supervisor`), MQTT `client_id` riêng; dùng lại `StateStore`, `NavStackManager`, và tách `full_recovery_sync` + `start_recovery` ra `supervisor/recovery_actions.py` với **instance độc lập** khỏi tiến trình FastAPI Dashboard.
- **Systemd `StartLimit` đặt trong section `[Unit]` (B11):**
  - `adam-supervisor.service`: `[Unit]` có `StartLimitIntervalSec=300`, `StartLimitBurst=5`; `[Service]` có `Restart=on-failure`, `RestartSec=5`.
  - Bổ sung `[Unit]` `StartLimitIntervalSec=300`, `StartLimitBurst=5` cho `adam-base.service`, `adam-ai.service`, `cdt14-dashboard.service`.
  - `adam-nav2.service` giữ `Restart=no`.
  - Nếu một unit rơi `failed`: Supervisor được `systemctl reset-failed` + `start` tối đa **1 lần / 30 phút**, sau đó chuyển `NEEDS_HUMAN`.

### 6.2 Quan hệ với `cdt14-dashboard` & Bảo mật nội bộ
- Khi `ADAM_SUPERVISOR_ACT=true`: nút "Khôi phục" và nút "ACK" trên Dashboard gửi yêu cầu tới `/adam/supervisor/request` thay vì tự chạy recovery song song. Dashboard hiển thị trạng thái từ `/adam/supervisor/status` (`TRANSIENT_LOCAL`) và MQTT `robot/system/supervisor` (`retained` + `ts_wall`).
- Đặt `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` cho các unit trên Laptop. *(Rủi ro đã ghi nhận: TCP Pi chưa xác thực mật mã cho `ACK_AND_RESUME`, trường `operator` phục vụ audit log trong mạng Tailscale/LAN tin cậy.)*

### 6.3 Single Goal Lease (Đặt tại `adam-supervisor.service` — B7, B8)
- Giao tiếp: `/adam/goal_lease/req` → `/adam/goal_lease/state` (JSON, QoS `TRANSIENT_LOCAL` + `RELIABLE`) + bản sao MQTT `robot/nav/lease`.

```json
{
  "lease_id": "uuid",
  "owner": "dashboard_hybrid|ai_nav_bridge",
  "goal_id": "uuid",
  "waypoint": "P_KHOA",
  "epoch": "a1b2c3d4-0042",
  "heartbeat_timeout_s": 6.0,
  "heartbeat_paused": false,
  "context_ttl_s": 120.0,
  "last_heartbeat_mono": 410.2,
  "last_context_mono": 405.0,
  "resume_policy": "auto|ask_owner|never",
  "attempt": 0,
  "max_attempts": 2,
  "context": {"conversation_id": "conv-123"},
  "state": "ACTIVE|PAUSED_RECOVERY|PAUSED_HUMAN|PREEMPTED|EXPIRED|DONE|FAILED"
}
```

**Quy tắc Lease:**
1. **Tối đa 1 lease `ACTIVE`**. Dashboard (người) chiếm quyền được của AI (`PREEMPTED` → AI nói xin lỗi); AI không chiếm quyền được của Dashboard.
2. **Tách 2 bộ định thời (B8):**
   - `heartbeat_timeout_s = 6.0 s` (chủ lease renew mỗi `2.0 s`): **tạm dừng (`heartbeat_paused=true`) khi ở `PAUSED_RECOVERY` hoặc `PAUSED_HUMAN`**, bảo đảm `adam_nav_bridge` tắt theo `adam-nav2` không làm mất lease. Nếu chủ lease chết khi đang `ACTIVE` (quá 6 s không renew), Supervisor chuyển lease sang `EXPIRED` và **cancel goal Nav2 + dừng xe**.
   - `context_ttl_s`: `120 s` cho `ai_nav_bridge`, `600 s` cho `dashboard_hybrid`.
3. **E-STOP do người bấm (`PAUSED_HUMAN`, B7):** Khi `manual_estop=True` giữa hành trình, lease chuyển **`PAUSED_HUMAN`** (ánh xạ 1:1 với `PAUSED_ESTOP` của `HybridGoto`). Sau khi người `RESET_ESTOP`, lease **giữ nguyên `PAUSED_HUMAN`**, chỉ resume khi người chủ động bấm **"Tiếp tục hành trình"** (`POST /api/nav/resume`, `app.py:779`).
4. **Resume sau recovery (`PAUSED_RECOVERY`):** Khi nhận `RECOVER_END(ok)`, nếu `resume_policy=auto` và `attempt < max_attempts`, **chính chủ lease** tự quyết định gửi lại cùng `goal_id`:
   - `ai_nav_bridge` chỉ được resume khi: (i) endpoint đọc mới cộng thêm **`GET http://127.0.0.1:8008/internal/ai/conversation`** (trả về `{"active": bool, "last_activity_ts": float}` từ `STATE["conversation_active"]` của AI ADAM — R2-B3) xác nhận `active == true` và trong `context_ttl_s`, VÀ (ii) `robot/vision/detections` (hoặc `robot/vision/person_boxes`) có `len(persons) > 0` với độ tuổi gói `<= 10.0 s`. Nếu không thỏa → hủy lease và nói xin lỗi.
   - Sau khi `adam-nav2` restart, `adam_nav_bridge` mới khởi động đọc `/adam/goal_lease/state` (`TRANSIENT_LOCAL`) để kiểm tra và resume nếu hợp lệ.
5. **Chế độ `ADAM_GOAL_LEASE_MODE`:** `off` (mặc định) → `advisory` (chỉ log xung đột) → `enforce` (supervisor mất `> 5 s` thì chủ lease fail-closed từ chối goal mới). *Giới hạn đã ghi nhận:* goal gửi trực tiếp từ RViz/CLI debug không đi qua lease gate; Supervisor ghi cảnh báo `EXTERNAL_GOAL_DETECTED` nhưng không phá luồng debug thủ công.

### 6.4 Máy trạng thái & Bậc thang Phục hồi Tầng 2
**FSM:** `MONITOR → DIAGNOSE → RECOVERING(step k) → VERIFY → MONITOR | DEGRADED | NEEDS_HUMAN | PASSIVE`

| Sự kiện | Bậc thang xử lý | Breaker Key |
|---|---|---|
| **Link Pi vừa khôi phục** (`HOLD_NO_SUPERVISOR`) | Chờ link ổn định `>= 2 s` → `RECOVER_BEGIN(new, link_restore)` → clear costmap → `RECOVER_END(ok)` → bỏ qua mọi Nav2 abort xảy ra trong cửa sổ hold → resume | — |
| **ESP `SOFT`/`AMBIGUOUS`** (Pi báo `HOLD`) | `RECOVER_BEGIN(epoch, esp_fault)` → pause lease → cancel `FINAL` → clear 2 costmap → kiểm tra AMCL → `AUTO_CLEAR` → `RECOVER_END(ok)` → resume | Dùng chung key của Pi |
| **Nav2 `ABORTED`** (ngoài cửa sổ link-hold) | `RECOVER_BEGIN(new, nav_aborted)` → clear 2 costmap → đợi `2 s` → `RECOVER_END(ok)` → chủ lease resume (lần 1). Lặp lại → `NEEDS_HUMAN` ("đường bị chặn"). *Không trùng reroute ở `2c2c9c5`* | `nav:aborted` (3 lần / 10 phút) |
| **AMCL định vị kém** (`max(cov_xx, cov_yy) > 0.25 m²`, tức `sigma > 0.50 m`) | Pause lease → `nomotion_update` ×3 → tốt thì resume. Nếu vẫn kém và **`ADAM_SUPERVISOR_VPR_REINIT=true`** (mặc định OFF, ngoài gate P2 cho tới khi sửa xong VPR): thử VPR re-init từ anchor khi `conf >= 0.75` VÀ `margin(top1 - top2) >= 0.15`. Thất bại → **`LOCALIZATION_LOST`** (`NEEDS_HUMAN`: "đặt robot về điểm neo"). **Cấm `global_localize` tự động** | `nav:loc` (2 lần / 10 phút) |
| **`FinalPoseController` timeout/fail** | Cancel final → thử lại 1 lần nếu sai số vị trí nhỏ. Vẫn fail → coi như **đã đến nơi kèm cảnh báo yaw**, không chặn nhiệm vụ | `nav:final` |
| **Nav2 lifecycle chết / mất TF `map→odom`** | Điều kiện: xe đứng yên, không `FINAL`, lease đã pause → `RECOVER_BEGIN(new, restart_nav2)` + gửi `RECOVER_EXTEND` mỗi `5 s` → `systemctl restart adam-nav2` (backoff `10/30/90 s`) → đợi active + TF → `/initialpose` từ pose tốt cuối cùng → `nomotion` ×3 → `RECOVER_END(ok)` → resume | `svc:nav2` (3 lần / 30 phút) |
| **MQTT mất kết nối** | Paho tự reconnect (`reconnect_delay_set(1, 30)`). Quá `60 s` → `DEGRADED` (AI không nhận goal mới), chỉ cảnh báo | `mqtt:link` |
| **TCP Pi chết, MQTT `pi_health` còn sống** | Chờ `adam_spine_bridge` reconnect `30 s` → restart `adam-base.service` tối đa 1 lần | `link:spine` |
| **TCP chết + `pi_health` stale + ping fail** | **`HARDWARE_SUSPECT`** ("Mất kết nối Pi 5 — kiểm tra dây nguồn/mạng"). Không retry | — |

---

## 7. Kênh Cảnh báo Lỗi & Chống Spam (Dùng Interface Sẵn Có — B9)

- **Từ điển thông báo tiếng Việt (`supervisor/messages_vi.py`):** Mỗi mã lỗi có 2 câu:
  - **Cho khách (TTS ngắn):** *"Xin lỗi, ADAM đang gặp sự cố kỹ thuật và tạm dừng. Quý khách vui lòng liên hệ nhân viên."*
  - **Cho kỹ thuật viên (Dashboard):** *"HARD `esp:BOTH_PULSES_LOST` — kiểm tra jack encoder 2 bánh. Sau khi sửa: Reset E-STOP → ACK."*
- **Dashboard (`cdt14_dashboard`):** Banner đỏ cố định (chỉ tắt khi có `ACK_AND_RESUME`), hiển thị key, lớp lỗi, số lần, gợi ý kiểm tra và nút **Xác nhận & Tiếp tục (ACK)** (chỉ OPERATOR giữ control lease mới bấm được, có audit). **Đưa vào ngay từ P1** (B2).
- **Audio từ Laptop (R2-B3):** Gọi **`POST http://127.0.0.1:8008/internal/tts`** (`AiClient.send_tts()`, có sẵn `CDT14_INTERNAL_TOKEN`, handler tại `camera_server.py:1158` gọi `download_tts` → `publish_audio_to_pi`). **Giới hạn đã biết:** tối đa `200` ký tự, không đẩy phụ đề lên Tablet, và TTS chạy trên cloud nên nếu mất internet thì loa im lặng (nhân viên vẫn thấy banner đỏ trên Dashboard). Supervisor kiểm tra `robot/audio/status` để chờ ADAM nói xong mới phát thông báo (trừ lỗi `HARD` lúc đang chạy).
- **Chống spam:**
  - Mỗi mã lỗi: phát ngay lần đầu, nhắc lại sau `60 s` và `180 s`, sau đó tối đa `1 lần / 10 phút`.
  - Toàn hệ thống: tối đa `1 lần TTS / 20 s`.
  - Lỗi `SOFT` tự gỡ thành công: **im lặng trên loa**, chỉ ghi log + hiển thị trên Dashboard.

---

## 8. Feature Flags, Lộ trình 4 Pha & Rollback

### 8.1 Feature Flags (Tất cả mặc định `false` / `off`) & Bảng Tổ hợp Hành vi (R2-B2)
- **Pi 5:** `ADAM_HEAL_PI_ENABLE`, `ADAM_HEAL_SPLIT_RESET`, `ADAM_HEAL_BLOCK_RAW_CLEAR`, `ADAM_HEAL_PI_AUTOCLEAR_SOFT`, `ADAM_HEAL_PI_STANDALONE_RELEASE`, `ADAM_HEAL_AMBIGUOUS`, `ADAM_HEAL_LIDAR_RECOVER`, `ADAM_HEAL_LINKLOSS_HOLD`, `ADAM_HEAL_FINAL_LINKLOSS_ABORT`.
- **Laptop:** `ADAM_HEAL_BRIDGE_ENABLE`, `ADAM_SUPERVISOR_ENABLE` (shadow), `ADAM_SUPERVISOR_ACT`, `ADAM_GOAL_LEASE_MODE=off`, `ADAM_SUPERVISOR_RESTART_NAV2`, `ADAM_SUPERVISOR_VPR_REINIT=false`, `ADAM_SUPERVISOR_ANNOUNCE`.

| Cấu hình Pha | Flag bật | Hành vi Interlock `HOLD` & Tự gỡ |
|---|---|---|
| **Baseline (All OFF)** | Không bật flag nào | 100% hành vi `dae927d` (0 byte mới, 0 MQTT heal) |
| **P0 (Telemetry)** | `PI_ENABLE`, `SUPERVISOR_ENABLE` | Chỉ đọc/ghi log shadow (sụt áp, sụt pin, gói `HEAL,`), **không** bật interlock `HOLD`, **không** tự `CLEAR` |
| **P1 (Pi-only)** | P0 + `SPLIT_RESET`, `BLOCK_RAW_CLEAR`, `PI_AUTOCLEAR_SOFT`, `PI_STANDALONE_RELEASE`, `LIDAR_RECOVER` | Pi tự `CLEAR` lỗi `SOFT` và tự nhả `HOLD → PROBATION` sau 2 s đứng yên; `AMBIGUOUS`/`HARD` chốt `HOLD`/breaker `OPEN` chờ người `ACK` trên UI; Supervisor vẫn shadow |
| **P2 (Full 2-tier)** | P1 (tắt `PI_STANDALONE_RELEASE`) + `AMBIGUOUS`, `SUPERVISOR_ACT`, `GOAL_LEASE_MODE=enforce`, `RESTART_NAV2`, `ANNOUNCE` | Pi giữ `HOLD` tới khi nhận `RECOVER_END(ok)` từ Supervisor; chủ Lease quyết định resume |

### 8.2 Lộ trình 4 Pha & Tiêu chí Nghiệm thu

| Pha | Phạm vi | Tiêu chí Nghiệm thu (Gate) |
|---|---|---|
| **P0 — Telemetry & An toàn nền** | Đọc `throttled`/undervoltage & sụt áp pin khi tăng tốc (shadow để hiệu chỉnh ngưỡng `batt:low` và undervoltage); xuất `HEAL,` / MQTT retained+LWT (chỉ khi `ADAM_HEAL_PI_ENABLE=true`); `ESTOP` + `ESTOP_ORIGIN`; thêm `StartLimit` vào `[Unit]` của các systemd unit Laptop | Unit test parse `throttled`, legacy `!`/`ESTOP` -> `human_legacy`, tương thích ngược bridge cũ/spine cũ, **test bắt buộc "bridge mới + spine cũ → ESTOP vẫn dừng xe"**. **Golden replay khi tất cả flag = `false`: khớp 100% từng byte (0 byte mới, 0 gói MQTT mới)** với `dae927d`. Toàn bộ suite cũ PASS |
| **P1 — Tầng 1 Pi 5 + ACK UI + Supervisor Shadow** | `self_healing_pi.py` (11 mã fault, breaker, atomic persist kể cả `lease_active`, `SettleVerifier`, split `RESET`/`ACK`, block raw `CLEAR`, auto-clear **chỉ SOFT**, `PI_STANDALONE_RELEASE`, cache 64 `cmd_id`, LiDAR ladder `by-path`); **nút ACK UI trên Dashboard**; `adam-supervisor` shadow | Unit test 11 mã fault, `try_clear` bị chặn khi `manual_estop`, `AMBIGUOUS` bị chặn khi flag tắt, breaker `OPEN` chỉ mở qua `ACK_AND_RESUME`, sống qua reboot, `.corrupt`, đồng hồ nhảy lùi, idempotent `epoch` + `cmd_id` cache 64 lệnh, cả 2 chế độ giữ `HOLD` và `PI_STANDALONE_RELEASE`. Bench (kê bánh): ép `WATCHDOG` tự gỡ về `IDLE` → `PROBATION` OK; giữ bánh `STALL` không tự gỡ; rút encoder `BOTH_PULSES_LOST` -> HARD; hạ áp nguồn >= 1s -> HARD; rút/cắm USB LiDAR tự hồi. 1 Grand Tour X3 thật không regression |
| **P2 — Supervisor Hành động + Single Goal Lease** | Bậc thang Nav2/AMCL/Final/MQTT, restart `adam-nav2` kèm `RECOVER_EXTEND`, Single Goal Lease (`advisory` → `enforce`, gồm `PAUSED_HUMAN` và 2 timer tách biệt), bật `AMBIGUOUS` (1 lần retry), Announcer qua `/internal/tts` *(VPR re-init giữ OFF, ngoài gate P2)* | Unit test Lease FSM (preempt, `PAUSED_HUMAN`, `heartbeat_paused`, TTL, dead owner cancel, restart nav2); Dashboard + AI gửi goal cùng lúc chỉ ra 1 goal. Bench/Sim: kill `adam-nav2` giữa chuyến → tự restart + khôi phục pose + chạy tiếp. Robot thật: `>= 5` Grand Tour có tiêm lỗi (ngắt Wi-Fi 5 s, kill nav2, chặn hành lang, kéo lệch pose) → SOFT tự gỡ `>= 90%`, HARD dừng & báo `100%`, **0 lần tự mở E-STOP người bấm** |
| **P3 — Link-loss Hold / FINAL Abort & Số liệu ĐATN** | Bật `ADAM_HEAL_LINKLOSS_HOLD` + `ADAM_HEAL_FINAL_LINKLOSS_ABORT`, phát hiện `pi:unexpected_reboot`, phát `.wav` offline lên `robot/audio/output` khi mất link `> 30 s`, script tổng hợp chỉ số luận văn | Rút mạng giữa `FINAL`: dừng `<= 1.2 s`, không tự chạy tiếp; rút mạng `> 3 s` khi đi thường → `HOLD_NO_SUPERVISOR` rồi tự thoát sạch khi nối lại; PASS regression `FACE_TURN`. Thu thập chỉ số `>= 2 ngày` vận hành: MTTR lỗi SOFT, tỷ lệ can thiệp thủ công trước/sau, số lần breaker OPEN |

### 8.3 Chiến lược Rollback
Mỗi feature flag bật/tắt độc lập qua `service.env`. Khi tắt toàn bộ flag:
- File `/var/lib/adam/heal_state.json` bị bỏ qua hoàn toàn.
- Không có bất kỳ dòng `HEAL,` hay MQTT `robot/system/heal` nào được phát ra — hành vi khớp **100% từng byte** với baseline `dae927d`, được kiểm chứng bắt buộc ở mọi pha bằng Golden Replay + toàn bộ test suite hiện có.

---

## 9. Phần dành cho Kế hoạch Triển khai (`writing-plans`)
Các chi tiết cấp triển khai (signature hàm, fixture golden replay, udev/sudoers rule theo `by-path` cho `/dev/rplidar`, và cập nhật `install_service.sh` cho `adam-supervisor.service`) sẽ được cụ thể hóa thành các task 2–5 phút trong bước `writing-plans` sau khi User phê duyệt. Đặc biệt, kế hoạch bắt buộc đưa 5 ràng buộc sau từ **Claude R3 PASS** thành task & test cụ thể:
1. `ESTOP_ORIGIN` chỉ được gắn nhãn cho một chốt `manual_estop` xảy ra trong khoảng `<= 1.0 s` trước đó (không bao giờ tự chốt/mở estop; có unit test cho `ESTOP_ORIGIN` mồ côi).
2. `ADAM_HEAL_PI_STANDALONE_RELEASE` và `ADAM_SUPERVISOR_ACT` loại trừ lẫn nhau — nếu cả hai cùng bật, kiểm tra cấu hình khởi động phải fail-fast và ghi log rõ ràng.
3. `GET /internal/ai/conversation` cần cập nhật `last_activity_ts` tại các điểm ghi `conversation_active` trong `camera_server.py` (`967`, `1120`, `1239`, `1498`), kèm unit test riêng.
4. Helper phát WAV offline trên Pi phải tái tạo đúng packet `audio_b64` JSON (`message_id`, `seq`, `turn_id`), chờ ACK `queued` và retry cùng `message_id`; có contract test với `Audio_service` thật trên Pi.
5. P2 tách `ADAM_GOAL_LEASE_MODE` thành 2 bước riêng có gate độc lập: chạy `advisory` qua `>= 1` Grand Tour không xung đột chưa giải thích được rồi mới chuyển sang `enforce`.
