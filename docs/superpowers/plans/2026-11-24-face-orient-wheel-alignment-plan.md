# Kế hoạch triển khai: Tự xoay bánh xe căn chỉnh chính diện theo khuôn mặt (Face-Orient Wheel Alignment)

- **Ngày lập:** 2026-11-24
- **Trạng thái:** Đã chốt yêu cầu cùng Claude & Gemini — sẵn sàng triển khai sau
- **Phạm vi:** Nâng cấp gọn, có feature flag (`ADAM_FACE_ORIENT_ENABLED`, mặc định `false`), không phá vỡ Nav2, Odometry/AMCL, Eye-follow (Task G) hay pipeline âm thanh hiện tại.

---

## 1. Yêu cầu & Hành vi đã chốt

1. **Chỉ hoạt động trong cuộc hội thoại (tránh loạn xạ lúc đứng chờ):**
   - Khi robot đang **IDLE (đứng chờ, chưa vào hội thoại)**: **KHÔNG xoay thân**, chỉ dùng Eye-follow trên tablet (Task G) như hiện tại.
   - Khi **bắt đầu cuộc hội thoại** và đã khóa mục tiêu người nói (**owner face-pin**):
     - Ghi nhận lại **góc yaw ban đầu** (`session_start_yaw`) để dùng cho bước quay về sau khi kết thúc phiên.
     - Nếu khuôn mặt lệch trái/phải vượt ngưỡng **`±15°`** và giữ ổn định tối thiểu **`1.2s`**: ADAM tự **xoay tại chỗ** chậm, êm đưa khuôn mặt về chính giữa camera.
   - **Trong suốt cuộc hội thoại:** Nếu chính người đang nói chuyện di chuyển lệch hẳn sang trái/phải (`> ±15°` ổn định `≥ 1.2s`), ADAM tiếp tục xoay lại 1 nhịp để đối diện (có cooldown **`5–6s`** và giới hạn tối đa **`3 lần/phút`**).
2. **Tự xoay về hướng ban đầu sau khi kết thúc hội thoại:**
   - Khi phiên hội thoại kết thúc bình thường (không có lệnh dẫn đường Nav2): đợi yên tĩnh ~1.5s, nếu tổng góc lệch so với `session_start_yaw` > `5°` thì tự xoay êm về lại đúng hướng đón khách ban đầu (`session_start_yaw`).
   - Nếu phiên kết thúc **do người dùng yêu cầu dẫn đường** tới phòng khác: **bỏ qua** bước xoay về, hủy ngay mọi lệnh xoay mặt (`FINAL_CANCEL`) và nhường quyền hoàn toàn cho Nav2.
3. **Phối hợp với Eye-follow (Task G):**
   - Lệch nhẹ (`< ±15°`): chỉ liếc mắt trên tablet.
   - Lệch nhiều (`≥ ±15°`): xoay thân 1 nhịp; trong lúc thân đang xoay, kéo tọa độ mắt (`gaze_x`) dần về `0.0` để tránh hiện tượng mắt và thân cùng bù một độ lệch.
4. **Bảo vệ Odometry, Âm thanh & An toàn:**
   - **Odometry & AMCL:** Lệnh xoay chạy hoàn toàn qua `adam_spine.py` (50Hz) nên `OdomIntegrator` (encoder + IMU) và AMCL cập nhật góc yaw thực tế liên tục, không làm lệch bản đồ hay sai số khi chuyển sang Nav2.
   - **Chống ồn mic/STT:** Chỉ cho phép xoay khi VAD im lặng `≥ 0.8s` (hoặc đang không thu STT). Nếu người dùng đột ngột cất giọng trong lúc đang xoay → gửi `FINAL_CANCEL` dừng ngay.
   - **An toàn va chạm (LiDAR):** Kiểm tra vùng quét LiDAR xung quanh bán kính xoay (`footprint_radius + 0.15m`); nếu có vật cản/người quá sát thì hủy xoay (chỉ giữ Eye-follow).
   - **Ưu tiên Nav2 tuyệt đối:** Mọi lệnh `CMD,` hoặc goal từ Nav2 luôn có quyền cao hơn và lập tức ngắt lệnh xoay mặt.

---

## 2. Kiến trúc luồng dữ liệu

```text
[Pi 5 Vision (IMX500)]
   face_x, face_detected, session_face_present (12 Hz)
          │ MQTT: robot/vision/detections
          ▼
[AI ADAM Backend (Laptop)]
   FaceOrientPolicy (FSM + VAD/TTS/Owner/Cooldown gates)
          │ Kiểm tra navigation_coordinator (Nav2 phải IDLE)
          │ MQTT: robot/navigation/face_turn  &  robot/navigation/face_turn_cancel
          ▼
[ROS2 Bridge (Laptop)]
   adam_nav_bridge.py  ──►  adam_spine_bridge.py
          │ TCP: FACE_TURN,<seq>,<delta_yaw_rad>  /  FINAL_CANCEL
          ▼
[Pi 5: adam_spine.py (50 Hz)]
   - Tự lấy live (odom.x, odom.y, odom.yaw)
   - Kiểm tra LiDAR footprint gate + ESTOP + IMU_VALID
   - Kẹp |delta_yaw| <= 45° (0.785 rad)
   - Ép thẳng vào FinalPoseController (phase = FINAL_YAW, không bao giờ chạy tịnh tiến)
   - Giới hạn tốc độ xoay êm (omega <= 0.4 rad/s) + decel_tail_shaper
   - Trả về FINAL_DONE / FINAL_FAIL
```

> **Lý do dùng lệnh `FACE_TURN` riêng thay vì gửi `FINAL` tuyệt đối:**
> Lệnh `FINAL,seq,gx,gy,gyaw` yêu cầu tọa độ `x, y` tuyệt đối; nếu tọa độ từ backend lệch quá `xy_tol_m` (1.5 cm), `FinalPoseController` sẽ nhảy sang `TURN_TO_POINT` và **cho robot chạy tiến về phía người đứng**. Lệnh `FACE_TURN,seq,delta_yaw` để `adam_spine` tự đọc `odom.x, odom.y` tại chỗ và ép thẳng vào `FINAL_YAW`, đảm bảo **100% chỉ xoay tròn tại chỗ**.

---

## 3. Kế hoạch triển khai chi tiết (5 giai đoạn)

### Giai đoạn 1 — Pi 5 Spine: Thêm lệnh xoay tại chỗ tương đối `FACE_TURN`
- **File chỉnh sửa:**
  - `robot_service/adam_spine/adam_spine.py`
  - `robot_service/adam_spine/test_adam_spine.py`
- **Nội dung:**
  1. Thêm hàm `start_yaw_only(seq, delta_yaw_rad, cur_x, cur_y, cur_yaw, now, max_omega=0.4, yaw_tol_deg=3.5)` trong `FinalPoseController`:
     - Kẹp `delta_yaw_rad` trong `[-0.785, +0.785]` (±45°).
     - Luôn đặt `self._xy_reached = True`, `self.phase = "FINAL_YAW"` (tuyệt đối không vào `TURN_TO_POINT`).
     - Timeout riêng ngắn (~2.5s – 3.0s).
  2. Parse lệnh TCP `FACE_TURN,<seq>,<delta_yaw_rad>` trong `AdamSpineDaemon`:
     - Kiểm tra các interlock sẵn có (`emergency_stop`, `manual_estop`, `lidar_down`, `esp_fault`, `IMU_VALID_FLAG`).
     - Thêm kiểm tra **LiDAR footprint gate**: từ scan gần nhất, nếu có điểm nào `< footprint_radius + 0.15m` trong toàn vòng 360° → trả `FINAL_FAIL,<seq>,lidar_obstacle,...` và không xoay.
     - Trả sự kiện `FINAL_DONE` / `FINAL_FAIL` qua kênh event có sẵn.
  3. Giữ nguyên cơ chế preempt: nhận `CMD,` (từ Nav2) hoặc `FINAL_CANCEL` thì dừng xoay ngay.
- **Kiểm thử (TDD):** Thêm test case vào `test_adam_spine.py` cho: xoay trái/phải thuần túy (`vx == 0`), clamp ±45°, chặn khi có vật cản LiDAR gần, hủy khi nhận `FINAL_CANCEL` hoặc `CMD,` từ Nav2.

### Giai đoạn 2 — ROS2 Bridges: Chuyển tiếp `FACE_TURN` & trạng thái
- **File chỉnh sửa:**
  - `robot_service/ROS2/scripts/adam_spine_bridge.py`
  - `robot_service/ROS2/scripts/adam_nav_bridge.py`
- **Nội dung:**
  1. `adam_spine_bridge.py`: thêm helper `format_face_turn_line(seq, delta_yaw_rad)` và ROS2 topic/service nội bộ nhận yêu cầu `face_turn` / `face_turn_cancel`, forward kết quả `FINAL_DONE` / `FINAL_FAIL` (kèm `actual_yaw` sau khi xoay) ngược lên.
  2. `adam_nav_bridge.py`: lắng nghe thêm 2 topic MQTT:
     - `robot/navigation/face_turn` (payload: `{req_id, delta_yaw_rad, reason}`)
     - `robot/navigation/face_turn_cancel`
     - **Arbiter gate tại bridge:** Từ chối ngay nếu Nav2 đang có goal active (trả status `rejected_nav_busy` về `robot/navigation/face_turn_status`).

### Giai đoạn 3 — AI ADAM Backend: Policy FSM + Điều phối Hội thoại & Eye-follow
- **File mới & chỉnh sửa:**
  - **Mới:** `robot_service/AI ADAM/src/navigation/face_orient_policy.py`
  - **Sửa:** `robot_service/AI ADAM/src/navigation/mqtt_nav_client.py`
  - **Sửa:** `robot_service/AI ADAM/src/navigation/navigation_coordinator.py`
  - **Sửa:** `robot_service/AI ADAM/src/gaze_bridge.py`
  - **Sửa:** `robot_service/AI ADAM/src/assistant.py` / `voice_listener.py` (hook sự kiện bắt đầu/kết thúc hội thoại & trạng thái VAD)
  - **Mới:** `robot_service/AI ADAM/tests/test_face_orient_policy.py`
- **Nội dung:**
  1. Xây dựng `FaceOrientPolicy` với các trạng thái FSM:
     - `IDLE` → (vào hội thoại, lưu `accumulated_yaw = 0.0`) → `SESSION_ACTIVE`
     - `SESSION_ACTIVE`: theo dõi `face_x` của **owner face-pin** (`session_face_present == True`).
       - Đổi `face_x` sang góc ước lượng: `delta_yaw = -atan(face_x * tan(HFOV / 2))` (dấu thực tế xác nhận ở Giai đoạn 4).
       - Nếu `|delta_yaw| > 15°` liên tục `≥ 1.2s` VÀ `nav_active == False` VÀ `vad_silent_s >= 0.8` VÀ hết `cooldown (5.5s)` VÀ `< 3 lượt/phút` → chuyển sang `ROTATING`, gửi MQTT `face_turn`.
     - `ROTATING`:
       - Đặt cờ `motor_busy = True` (tạm chặn STT nhận tiếng ồn động cơ).
       - Báo `GazeBridge` kéo `gaze_x` mượt về `0.0` trong lúc xoay.
       - Nếu VAD phát hiện người dùng đột ngột nói → gửi `face_turn_cancel` ngay.
       - Khi nhận `FINAL_DONE` → cộng dồn `accumulated_yaw += actual_delta_yaw`, chuyển `COOLDOWN` (5.5s), rồi về `SESSION_ACTIVE`.
     - `SESSION_END`:
       - Nếu kết thúc **do lệnh dẫn đường Nav2** → reset `accumulated_yaw = 0.0`, về `IDLE` (không xoay về).
       - Nếu kết thúc **bình thường** và `|accumulated_yaw| > 5°` → đợi 1.5s, gửi 1 lệnh `face_turn` với `delta_yaw = -accumulated_yaw` (chia tối đa 2 nhịp nếu `> 45°`) để quay mặt về đúng hướng đón khách ban đầu, sau đó về `IDLE`.
  2. Ghi log JSONL (góc lệch trước xoay, `delta_yaw` lệnh, góc lệch sau xoay, thời gian xoay, lý do bỏ qua/hủy) phục vụ viết báo cáo & đánh giá luận văn.
  3. Toàn bộ tính năng bọc sau biến môi trường `ADAM_FACE_ORIENT_ENABLED=false` (mặc định OFF).

### Giai đoạn 4 — Kiểm thử & Hiệu chỉnh trên Robot thật (1–2 buổi)
- **Bước 4.1 (Kiểm tra tĩnh — kê bánh lên không chạm đất):**
  - Bật `ADAM_FACE_ORIENT_ENABLED=true`.
  - Đứng lệch phải/trái để xác nhận **đúng chiều xoay** (`face_x` lệch phải → robot xoay phải, không xoay ngược).
  - Kiểm tra khi người đang nói (VAD active) → robot đứng yên; nói giữa chừng → `FINAL_CANCEL` dừng ngay.
- **Bước 4.2 (Đặt xuống sàn — không gian trống):**
  - Hiệu chỉnh `CAMERA_HFOV_DEG` thực tế của IMX500 (đo góc lệch thật vs góc tính ra).
  - Tinh chỉnh `max_omega` (khởi đầu `0.35–0.40 rad/s`) sao cho bánh caster lật êm, không giật thân.
  - Kiểm tra trường hợp: lệch nhẹ (< 15°) chỉ liếc mắt; lệch nhiều (> 15°) xoay 1 nhịp vào giữa; bước sang bên kia → xoay theo; kết thúc hội thoại → tự xoay lại hướng đón khách ban đầu.
- **Bước 4.3 (Kiểm thử tích hợp với Nav2 & An toàn):**
  - Để người đứng sát bên hông (< footprint + 15cm) → xác nhận LiDAR chặn xoay.
  - Sau khi robot xoay 35° theo người nói, ra lệnh dẫn đường tới phòng khác → xác nhận robot không quay về hướng cũ mà đi thẳng theo Nav2, odom/AMCL không bị lệch.

### Giai đoạn 5 — Nghiệm thu & Review chéo (Dual-Agent)
- Chạy toàn bộ test suite (`test_adam_spine.py`, `AI ADAM/tests/`, `test_face_orient_policy.py`).
- Gửi `git diff` cho **Claude** review trọng tâm vào: lệnh `FACE_TURN`, LiDAR gate, Nav2 arbiter, và cơ chế return-to-home-yaw.

---

## 4. Tham số mặc định đề xuất (dễ chỉnh qua ENV)

| Tham số | Giá trị khởi điểm | Ý nghĩa |
|---|---:|---|
| `ADAM_FACE_ORIENT_ENABLED` | `false` | Công tắc bật/tắt tính năng |
| `ADAM_FACE_ORIENT_HFOV_DEG` | `66.0` | Góc nhìn ngang camera IMX500 (đo lại thực tế) |
| `ADAM_FACE_ORIENT_DEADZONE_DEG` | `15.0` | Lệch nhỏ hơn ngưỡng này chỉ liếc mắt |
| `ADAM_FACE_ORIENT_HOLD_S` | `1.2` | Thời gian đứng lệch ổn định trước khi xoay |
| `ADAM_FACE_ORIENT_COOLDOWN_S` | `5.5` | Thời gian nghỉ giữa 2 lần xoay |
| `ADAM_FACE_ORIENT_MAX_STEP_DEG` | `45.0` | Góc xoay tối đa mỗi nhịp |
| `ADAM_FACE_ORIENT_MAX_OMEGA` | `0.38` | Tốc độ góc tối đa (rad/s) cho bánh caster êm |
| `ADAM_FACE_ORIENT_LIDAR_MARGIN_M` | `0.15` | Khoảng trống an toàn thêm ngoài bán kính thân |
| `ADAM_FACE_ORIENT_RETURN_HOME` | `true` | Tự xoay về hướng đón khách sau khi hết hội thoại |
