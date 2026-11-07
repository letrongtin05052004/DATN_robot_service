# ADAM Navigation + Dialogue + Session 1-1 + IMX500 Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tích hợp hoàn chỉnh chức năng tự hành dẫn đường (xoay mặt về phía người đi sau tại đích và tự về trạm `home` khi hết phiên), phân loại ý định Trò chuyện vs. Dẫn đường, hàng đợi thống nhất tối đa 5 mục khi đang di chuyển, đóng băng bộ đếm phiên 45s kết hợp ghim khuôn mặt chủ phiên trên Pi 5 (`OwnerPinRegistry`) và giải phóng CPU Pi 5 qua Sony IMX500 NPU Gating.

**Architecture:** Kiến trúc điều phối tập trung tại `NavigationCoordinator` (`AI ADAM/src/navigation/`) nối với `SessionManager` và `camera_server`, giao tiếp qua hợp đồng MQTT QoS 1 (`retain=False`) tới node cầu nối độc lập `adam_nav_bridge` (`ROS2/scripts/`) và dịch vụ biên trên Pi 5 (`Computer_vision_1/` + `Audio_service/`). Tách riêng phần lõi thuần Python (`adam_nav_bridge_core.py`, `intent_router.py`, `mission_queue.py`, `session_mode_policy.py`) khỏi lớp giao tiếp phần cứng/`rclpy` để kiểm định độc lập và bảo toàn tuyệt đối 100% mã băm baseline hiện hành `ROS2/outputs/grand_tour_design/GRAND_TOUR_MANIFEST.json` (`110/110` `file_hashes` + `3/3` `scenarios` khóa lúc `2026-11-06 22:39`) cùng `iuh_x03_waypoints.yaml`.

**Tech Stack:** Python 3.12, ROS 2 Jazzy (`rclpy`, `nav2_msgs`), Paho-MQTT (v1/v2 compatible), SQLite3, Sony IMX500 / Picamera2, OpenCV SFace ONNX, WebSockets.

**Spec:** `/home/tinle/.gemini/antigravity/brain/7e2c02ff-5514-4bd7-afde-3a29a16bf409/adam_nav_dialogue_architecture.md`

## Global Constraints

- **Bất khả xâm phạm tập file ROS 2 khóa cứng (`GRAND_TOUR_MANIFEST.json` & `STATIC_ACCEPTANCE_CONTRACT.json`):** Tuyệt đối KHÔNG chạm vào bất kỳ file điều khiển/cấu hình nào trong `ROS2/outputs/grand_tour_design/GRAND_TOUR_MANIFEST.json` (`110/110` `file_hashes` + `3/3` `scenarios` khóa lúc `2026-11-06 22:39`) và `ROS2/outputs/STATIC_ACCEPTANCE_CONTRACT.json` (`scripts/dynamic_speed_guard.py`, `src/adam_bringup/config/nav2_iuh_centered.yaml`, `src/adam_bringup/config/iuh_x03_waypoints.yaml`, và các file C++/SO của `adam_corridor_controller`). Tích hợp này giữ nguyên 100% mã băm của `GRAND_TOUR_MANIFEST.json` và `iuh_x03_waypoints.yaml` (`2c966d4f9d0de935...`), không sửa đổi bất kỳ file ROS 2 khóa nào (sự khác biệt giữa `STATIC_ACCEPTANCE_CONTRACT.json` v1.9 ngày `2026-11-04` và workspace Grand Tour ngày `2026-11-05..06` thuộc phạm vi nghiệm thu Grand Tour trước đó và giữ nguyên các ghi chú điều kiện riêng trong `GRAND_TOUR_MANIFEST.json`).
- **Quyết định vận hành của User đã khóa:**
  1. Tới phòng đích: xoay `180°` ngược hướng tiếp cận hành lang đã lượng tử hóa theo trục hành lang (`north`/`west`/`east`) để đối diện người dùng đi phía sau; riêng `home` giữ nguyên góc `3.14159`.
  2. Hết phiên `45s` hoặc chào tạm biệt khi đang ở ngoài `home` (`> 0.5m`): tự động chuyển sang `HOMING` quay về `home`.
  3. Phản hồi khi xếp mục vào hàng đợi lúc đang đi (`3B`): câu TTS xác nhận ngắn (`<= 1.2s`, *"Dạ em đã lưu vào hàng đợi ạ."*), giới hạn tối đa `1` lần phát mỗi `3.0s`, kèm hiển thị trên Tablet.
  4. Cửa sổ chờ gặp lại Chủ Phiên ở đích (`ARRIVED_REACQUIRE`) = `45.0s`; kích thước hàng đợi chờ tối đa = `5` mục (trả lời hết `QA` theo FIFO trước, sau đó hỏi xác nhận `NAV` đầu hàng).
- **Không tự chạy test thực tế hoặc deploy lên Pi 5 trước khi User duyệt báo cáo code:** Chỉ kiểm tra cú pháp tĩnh (`py_compile`) và đối chiếu SHA256 hợp đồng + gửi diff cho Claude review trước khi báo cáo tổng thể cho User.

## Review Focus

1. **Lệnh `"Dừng lại"` khi đang di chuyển bị hiểu nhầm là `"Tạm biệt"` đóng phiên:** Trong `voice_listener.py` và `assistant._is_real_goodbye`, cụm `"dừng lại"` vốn nằm trong danh sách kết thúc hội thoại. `InteractionCoordinator` bắt buộc chặn `"dừng lại"` ở tầng `T0` trước `process_question` khi đang ở trạng thái điều hướng (`GUIDING_*` / `HOMING`), chuyển sang `PAUSED` thay vì xóa phiên.
2. **Rơi câu nói khi đang di chuyển hoặc vừa phát câu xác nhận hàng đợi:** `camera_server.publish_voice_query` mặc định từ chối câu mới khi `voice_query` đang bận hoặc `speaking=True`. Khi `navigation_active=True`, `camera_server` phải đẩy câu nói vào hàng đệm điều hướng (`_NAV_UTTERANCE_QUEUE`) để không làm mất lệnh `"Dừng lại"` hoặc câu hỏi thứ 2–5 của người dùng.
3. **Mất kết nối MQTT hoặc Bridge tắt đột ngột khi `moving=True` / `PINNED`:** Cả `IMX500GatingController` (`moving` lease `3.5s`), `Audio_service` (`nav_listen` lease `3.5s`) và `FaceIdentity` (`pin` lease `120s`, renew `30s`) phải tự động hết hạn về trạng thái an toàn theo `time.monotonic()`.
4. **Người dùng đứng sát sau lưng robot (`<= 0.15m`) làm kẹt cú xoay 180° tại cửa phòng:** Nếu Nav2 trả `ABORTED`/`FAILED` nhưng khoảng cách Euclid tới tâm waypoint `<= 0.15m`, `adam_nav_bridge_core` phải trả `SUCCEEDED` kèm `reason="arrived_degraded_turn_blocked"` để robot không xoay ép vào người dùng và vẫn vào `ARRIVED_REACQUIRE`.
5. **Phòng Lầu 2 (`X02.02`) hoặc đại từ `"tới đó"` không có ngữ cảnh:** `RoomRegistry` đánh dấu `X02.02` là `navigable=False` (chỉ đường bộ qua cầu thang/thang máy, không phát goal MQTT); đại từ `"tới đó"` khi `last_mentioned_room is None` phải hỏi lại người dùng chứ không đoán bừa.

---

### Task 1: Merge `feat/imx500-vision-gating` & Bổ sung `OwnerPinRegistry` + `Moving Lease` trên Pi 5 Codebase

**Files:**
- Merge: `feat/imx500-vision-gating` -> `main`
- Modify: `robot_service/Computer_vision_1/face_identity.py`
- Modify: `robot_service/Computer_vision_1/imx500_gating.py`
- Modify: `robot_service/Computer_vision_1/emotion_detection.py`
- Modify: `robot_service/Audio_service/config.py`
- Modify: `robot_service/Audio_service/main.py`
- Create: `robot_service/Computer_vision_1/tests/test_owner_pin_and_moving_lease.py`

- [x] **Step 1:** Merge nhánh `feat/imx500-vision-gating` vào `main`.
- [x] **Step 2:** Nâng cấp `FaceIdentity` trong `face_identity.py` thêm `handle_pin_command(payload, now)` hỗ trợ `pin | renew | unpin` với `lease_s` (mặc định `120.0s`), miễn trừ TTL `60.0s` và miễn trừ giới hạn `16` templates cho `face_id` đang ghim.
- [x] **Step 3:** Nâng cấp `IMX500GatingController` trong `imx500_gating.py` hỗ trợ `parse_navigation_moving_event(raw_payload)` và `set_robot_moving(moving, now=None, lease_seconds=None)` tự hết hạn khi quá lease.
- [x] **Step 4:** Nối MQTT topic `robot/vision/identity/pin` ⇄ `robot/vision/identity/pin_status` (bỏ qua `msg.retain == True`) và lease `3.5s` cho `robot/navigation/moving` trong `emotion_detection.py`; thêm chế độ `nav_listen` có lease `3.5s` vào `Audio_service/main.py`.
- [x] **Step 5:** Tạo bộ unit test đầy đủ tại `Computer_vision_1/tests/test_owner_pin_and_moving_lease.py`.

---

### Task 2: Xây dựng Cầu Nối Điều Hướng `adam_nav_bridge_core.py` & `adam_nav_bridge.py` (ROS 2 ⇄ MQTT)

**Files:**
- Create: `robot_service/ROS2/scripts/adam_nav_bridge_core.py`
- Create: `robot_service/ROS2/scripts/adam_nav_bridge.py`
- Modify: `robot_service/ROS2/src/adam_bringup/CMakeLists.txt`
- Create: `robot_service/ROS2/tests/test_adam_nav_bridge_core.py`

- [x] **Step 1:** Viết `adam_nav_bridge_core.py` (thuần Python, không import `rclpy`): đọc allowlist từ `iuh_x03_waypoints.yaml` (chỉ đọc), kiểm tra schema/TTL/retained/dedup `request_id`, tính góc `compute_user_facing_yaw(waypoint, path_xy)` lượng tử hóa theo trục hành lang + cộng `π` (giữ nguyên `home`), và phân loại `ARRIVED_DEGRADED` khi lỗi ở khoảng cách `<= 0.15m`.
- [x] **Step 2:** Viết `adam_nav_bridge.py` kết nối Paho-MQTT (tương thích v1 & v2) với ROS 2 `ComputePathToPose` + `NavigateToPose`, kiểm tra lifecycle Nav2 `ACTIVE`, phát `robot/navigation/status` (QoS 1, `retain=False`) và heartbeat `robot/navigation/moving` (`1 Hz`, `lease_s=3.5`), tự cancel goal nếu đứt kết nối broker quá hạn.
- [x] **Step 3:** Đăng ký cài đặt `adam_nav_bridge.py` và `adam_nav_bridge_core.py` trong `ROS2/src/adam_bringup/CMakeLists.txt`.
- [x] **Step 4:** Tạo bộ unit test tại `ROS2/tests/test_adam_nav_bridge_core.py`.

---

### Task 3: Xây dựng Bộ Điều Phối Trung Tâm `AI ADAM/src/navigation/` & Đóng Băng Phiên 45s

**Files:**
- Create: `robot_service/AI ADAM/src/navigation/__init__.py`
- Create: `robot_service/AI ADAM/src/navigation/room_registry.py`
- Create: `robot_service/AI ADAM/src/navigation/intent_router.py`
- Create: `robot_service/AI ADAM/src/navigation/mission_queue.py`
- Create: `robot_service/AI ADAM/src/navigation/session_mode_policy.py`
- Create: `robot_service/AI ADAM/src/navigation/mqtt_nav_client.py`
- Create: `robot_service/AI ADAM/src/navigation/tablet_nav_adapter.py`
- Create: `robot_service/AI ADAM/src/navigation/navigation_coordinator.py`
- Modify: `robot_service/AI ADAM/src/config.py`
- Modify: `robot_service/AI ADAM/src/conversation/session_manager.py`
- Modify: `robot_service/AI ADAM/src/camera_server.py`
- Modify: `robot_service/AI ADAM/robot_backend.py`
- Create: `robot_service/AI ADAM/tests/test_navigation_room_and_intent.py`
- Create: `robot_service/AI ADAM/tests/test_navigation_queue_and_coordinator.py`

- [x] **Step 1:** Triển khai `room_registry.py` (ánh xạ 14 phòng Lầu 3 + chặn `X02.02` Lầu 2 + ánh xạ tên/chức vụ giảng viên sang phòng làm việc + chuẩn hóa STT mã phòng).
- [x] **Step 2:** Triển khai `intent_router.py` (T0 Control Gate `< 5ms` có cooldown `2s` + T1 phân biệt `NAVIGATE` / `REPLACE_NAV` / `QA_INFO` / `AMBIGUOUS_DIRECTION` + phân giải đại từ `"tới đó"`).
- [x] **Step 3:** Triển khai `mission_queue.py` (giới hạn 5 mục chờ, khử trùng lặp, xả hết `QA` theo FIFO trước rồi hỏi xác nhận `NAV` đầu hàng) và `session_mode_policy.py` (quản lý đóng băng timer `45s`/`15s`, cửa sổ `reacquire_window=45.0s`, máy trạng thái `HOMING`, và giới hạn câu xác nhận `3B` `1 lần / 3s`).
- [x] **Step 4:** Triển khai `mqtt_nav_client.py`, `tablet_nav_adapter.py` và `navigation_coordinator.py` điều phối khép kín từ lúc nhận lệnh -> ghim SFace template -> phát goal -> nhận hàng đợi lúc chạy -> tới nơi nhận lại chủ phiên -> trả lời hàng đợi -> tự về `home` khi đóng phiên.
- [x] **Step 5:** Nối dây mỏng (`< 80` dòng) vào `session_manager.py`, `camera_server.py` và `robot_backend.py`; tạo 2 bộ unit test cho toàn bộ các ca kiểm thử.

---

### Task 4: Kiểm Tra Tĩnh, Đối Chiếu Hợp Đồng SHA256 & Phản Biện Độc Lập Bởi Claude

- [x] **Step 1:** Chạy `python3 -m py_compile` cho toàn bộ file mới/sửa đổi và kiểm tra SHA256 của `iuh_x03_waypoints.yaml` cùng toàn bộ 113 mục trong baseline hiện hành `ROS2/outputs/grand_tour_design/GRAND_TOUR_MANIFEST.json` khớp 100% (không chạm vào bất kỳ file nào trong `STATIC_ACCEPTANCE_CONTRACT.json`).
- [x] **Step 2:** Gửi toàn bộ `git diff` + các file mới sang **Claude** qua `./scripts/ask_claude.sh` để review khắt khe và sửa triệt để mọi góp ý trước khi báo cáo tổng thể cho User.
