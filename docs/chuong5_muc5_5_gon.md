# 5.5 CHƯƠNG TRÌNH ĐIỀU KHIỂN

Mục này trình bày việc hiện thực hóa các giải thuật ở Mục 4.4 thành chương trình chạy trên bốn thiết bị của robot. Mục 5.5.1 cung cấp bức tranh tổng quan về nền tảng lập trình, kiến trúc phần mềm và truyền thông; các mục 5.5.2 đến 5.5.5 tóm tắt chương trình của từng phân hệ ① ② ③ ④ (tương ứng 1–1 với Mục 4.4.3 đến 4.4.6).

---

## 5.5.1 Tổng quan kiến trúc phần mềm và nền tảng lập trình

Phần mềm của robot được tổ chức thành bốn phân hệ độc lập chạy trên bốn thiết bị, khớp với bốn khối ① ② ③ ④ ở Chương 4. Mỗi phân hệ sử dụng ngôn ngữ và công cụ phù hợp với phần cứng (Bảng 5.1) và chỉ trao đổi dữ liệu qua bốn kênh truyền thông chuẩn hóa là UART, TCP, MQTT và WebSocket (Hình 5.9, Bảng 5.2). Cách tách lớp này giúp khởi động lại hoặc bảo trì từng phân hệ mà không ảnh hưởng đến phần còn lại.

**Bảng 5.1. Tổng quan nền tảng lập trình và khởi chạy của bốn phân hệ**

| Phân hệ | Phần cứng / HĐH | Ngôn ngữ & công cụ | Thư viện / Framework chính | Giao tiếp & khởi chạy |
|---|---|---|---|---|
| **① Điều phối & giám sát** | Laptop (RTX 3050) / Ubuntu 24.04 LTS | Python 3.12; VS Code, `colcon`, RViz2 | ROS 2 Jazzy (Nav2, SLAM Toolbox) · Ollama (`qwen2.5:3b`), SQLite FTS5, ChromaDB · `edge-tts` · FastAPI | MQTT client, TCP :9090, WebSocket :8765, HTTP :8080 · Chạy qua 4 dịch vụ `systemd` (`adam-base`, `adam-nav2`, `adam-ai`, `adam-supervisor`) và Dashboard |
| **② Bộ điều khiển trung tâm** | Raspberry Pi 5 (4 GB) / Raspberry Pi OS | Python 3; VS Code Remote-SSH | Picamera2 + IMX500, MediaPipe, OpenCV · ALSA (I²S) · `pyserial`, `rplidar` · Mosquitto | **MQTT broker :1883**, TCP server :9090, UART 230 400 bps · Tự khởi chạy qua `systemd` khi bật nguồn |
| **③ Giao diện người dùng** | Samsung Galaxy Tab A6 / Android | Dart, Flutter SDK (≥ 3.9); VS Code, Android Studio | Flutter `CustomPainter`, `web_socket_channel` | WebSocket client tới ① (:8765) · Ứng dụng APK, tự kết nối lại sau 2 s |
| **④ Vi điều khiển & truyền động** | ESP32 DevKit / FreeRTOS (lõi Arduino) | C/C++; Arduino IDE 2 / PlatformIO | `esp_timer`, LEDC (PWM), Wire (I²C), ngắt GPIO cho encoder | UART 230 400 bps với ② · Firmware chạy ngay khi cấp nguồn (driver ngắt sẵn cho tới khi có lệnh hợp lệ) |

**[Chèn Hình 5.9. Sơ đồ kiến trúc phần mềm và truyền thông tổng thể]** *(file `docs/so_do_kien_truc_phan_mem.drawio`)*

Trên Hình 5.9, **Raspberry Pi 5 (②)** đóng vai trò điểm trung chuyển dữ liệu của robot (chứa MQTT broker, máy chủ TCP :9090 và nối trực tiếp UART với ESP32), còn **Laptop (①)** là máy khách nên khi mất mạng ② và ④ vẫn tự dừng an toàn. **Tablet (③)** kết nối WebSocket trực tiếp tới ① về mặt logic.

**Bảng 5.2. Tóm tắt các kênh truyền thông giữa các phân hệ**

| Kênh | Giao thức / cổng | Nội dung chính | Cơ chế tin cậy |
|---|---|---|---|
| **② ⇄ ④** | UART 230 400 bps | ② → ④: `VEL` ($\omega^*_l, \omega^*_r$) + CRC16, ký tự dừng khẩn · ④ → ②: `$T` (**50 Hz**: encoder, tốc độ, $g_z$, lỗi, PWM) và `$B` (**1 Hz**: pin) | CRC16-CCITT; watchdog tại ④: **150 ms** dừng mềm, **480 ms** ngắt driver |
| **② ⇄ ①** *(tự hành)* | TCP :9090 | ② → ①: `SCAN2` (360 tia 1°), `ODOM`, `STATE` · ① → ②: `CMD` ($\omega^*_l, \omega^*_r$), dừng khẩn / reset | Watchdog tại ②: **150 ms** giảm dần, **350 ms** cắt hẳn; LiDAR mất > **0,5 s** dừng khẩn |
| **② ⇄ ①** *(hội thoại, giám sát)* | MQTT (broker trên ② :1883) | Âm thanh thu/phát & `ack`, kết quả nhận diện, pin, sức khỏe Pi | QoS 1 cho âm thanh; lọc trùng theo mã gói; không lưu tin cũ (non-retained) |
| **① nội bộ** *(điều phối ⇄ Nav2)* | MQTT (:1883) | Mục tiêu dẫn đường (`goal`, `cancel`), trạng thái (`status`, `moving`) | QoS 1 cho trạng thái; tín hiệu đang di chuyển có thời hạn hiệu lực |
| **① ⇄ ③** | WebSocket :8765 | ① → ③: biểu cảm, hướng nhìn, khẩu hình, phụ đề, pin · ③ → ①: `wake_up`, `stop_speaking` | Tablet tự kết nối lại sau **2 s** khi mất mạng |

---

## 5.5.2 Phân hệ ①: Hệ thống điều phối và giám sát trung tâm (Laptop)

Phân hệ ① gồm ba chương trình Python tương ứng với ba chương trình con C1, C2, C3 ở Mục 4.4.3:

- **Điều phối hội thoại AI (`robot_backend.py`):** Quản lý phiên tương tác qua MQTT và chạy máy chủ WebSocket :8765 cho Tablet. Nhận dạng tiếng nói tiếng Việt qua SpeechRecognition (dự phòng Azure Speech); hỏi đáp tri thức (C1) kết hợp lọc phạm vi, tra cứu lai **SQLite FTS5 + ChromaDB** (mô hình nhúng `mxbai-embed-large`, ngưỡng liên quan 0,20) và sinh câu trả lời ưu tiên cục bộ bằng **Ollama `qwen2.5:3b`** (ngữ cảnh 4096 token, tối đa 384 token/câu, dự phòng DeepSeek); tổng hợp giọng nói bằng `edge-tts` (`vi-VN-NamMinhNeural`) kèm mốc thời gian từng từ để đồng bộ khẩu hình.
- **Tự hành trên ROS 2 Jazzy (`ROS2/`):** Biên dịch bằng `colcon`, gồm mô hình URDF (`adam_description`, LiDAR đặt trước tâm trục bánh 0,165 m) và gói khởi chạy (`adam_bringup`). Trên robot thật, nhóm **không dùng `ros2_control`** (`use_ros2_control:=false`) vì vòng kín tốc độ đã chạy trên ESP32 và lớp an toàn chạy trên Pi; thay vào đó dùng hai cầu nối Python là `adam_spine_bridge.py` (TCP ⇄ `/scan`, `/odom`, `/cmd_vel`, dùng $r = 0,0507\text{ m}, b = 0,399\text{ m}$) và `adam_nav_bridge.py` (MQTT ⇄ Nav2). Bản đồ tầng 3 tòa X kèm 15 điểm đến (Hình 5.10) được lập bằng SLAM Toolbox và định vị bằng AMCL theo cây tọa độ `map → odom → base_footprint → base_link → laser_frame`. Các tham số Nav2 cốt lõi tóm tắt ở Bảng 5.3.
- **Giám sát và quản trị (C3):** Gồm **Dashboard CDT14** (FastAPI + uvicorn :8080, hiển thị bản đồ, pin, trạng thái nguồn dữ liệu, hỗ trợ chuyển AUTO/MANUAL, lái tay có watchdog 300 ms, dừng khẩn và khóa lệnh khi nguồn cảm biến quá hạn — Hình 5.11) và dịch vụ **Supervisor tự phục hồi** (`adam-supervisor`, tự xóa bản đồ chi phí / làm mới định vị khi kẹt và thông báo bằng giọng nói).

**Bảng 5.3. Tham số cấu hình cốt lõi của ngăn xếp điều hướng Nav2 trên robot thật**

| Khối Nav2 | Plugin / thuật toán | Tham số chính |
|---|---|---|
| Định vị | `AMCL` (mô hình vi sai, 360 tia) | 600–2500 hạt; ngưỡng cập nhật 0,03 m / 0,03 rad |
| Bản đồ chi phí | Cục bộ (4 × 4 m, 5 Hz) & Toàn cục + vùng cấm | Bán kính thân 0,255 m, ô 0,05 m; giãn nở cục bộ 0,55 m ($k=4,0$), toàn cục 1,15 m ($k=4,5$) |
| Lập đường | `SmacPlanner2D` + `SimpleSmoother` | Dung sai 0,25 m; hệ số chi phí 2,0; tối đa 2,5 s |
| Bám đường | `RegulatedPurePursuitController` (10 Hz) | Tốc độ mong muốn **0,58 m/s**; nhìn trước 0,40–0,85 m; giảm tốc khi cua ($R < 0,65\text{ m}$); kiểm tra va chạm 1,1 s |
| Giới hạn chuyển động | `VelocitySmoother` (20 Hz) | $v_{\max} = 0,58\text{ m/s}$, $\omega_{\max} = 1,80\text{ rad/s}$; gia tốc 0,90 / 1,35 m/s² |
| Đích & va chạm | Kiểm tra đích + `CollisionMonitor` | Sai số đích **0,06 m**; vùng dừng phía trước **0,40 m**, vùng giảm tốc **0,70 m** (còn 75 %) |

**[Chèn Hình 5.10. Bản đồ tầng 3 tòa X kèm 15 điểm đến]** *(giữ Hình 5.16 cũ)*
**[Chèn Hình 5.11. Giao diện Dashboard giám sát và quản trị CDT14]** *(chụp màn hình mới)*

---

## 5.5.3 Phân hệ ②: Bộ điều khiển trung tâm (Raspberry Pi 5)

Phân hệ ② chạy bốn tiến trình Python song song dưới dạng dịch vụ `systemd` (quản lý từ xa qua VS Code Remote-SSH) cùng bộ môi giới MQTT **Mosquitto** (cổng 1883), tóm tắt trong Bảng 5.4:

**Bảng 5.4. Các tiến trình và phân bổ xử lý trên Raspberry Pi 5**

| Tiến trình | Tệp chính | Nhiệm vụ & thông số hiện thực | Khớp Mục 4.4 |
|---|---|---|---|
| **Lõi điều khiển nhúng** | `adam_spine.py` | Chạy thuần Python (không ROS): gửi `TELEM 1`, đọc `$T`/`$B` và gửi `VEL + CRC16` qua UART; gom quét RPLIDAR A1M8 thành 360 tia 1°; tính odometry ghép encoder + $g_z$; mở TCP :9090 và thực thi an toàn (vật cản < 0,20 m, nhả > 0,25 m sau 0,30 s; mất LiDAR > 0,5 s; watchdog 150/350 ms) | C6, odometry C2 |
| **Thu – phát âm thanh** | `Audio_service/main.py` | Giao tiếp I²S (INMP441 & MAX98357A) qua ALSA ở 16 kHz, 16 bit; tách đoạn tiếng nói theo năng lượng; phát loa theo hàng đợi kèm báo `ack`; chế độ **bán song công** khóa micro khi loa phát và mở lại sau 0,10 s | C5 |
| **Thị giác máy tính** | `emotion_detection.py` | Xử lý hai tầng trên ảnh 640 × 480: **IMX500** chạy SSD MobileNetV2 320×320 tìm hộp người; **CPU Pi** lọc cổng kích hoạt (tin cậy ≥ 0,55, diện tích ≥ 6 %, giữ 0,5 s; khóa khi di chuyển) rồi chạy MediaPipe + nhận diện danh tính + phân loại 7 cảm xúc + hướng nhìn | C4 |
| **Sức khỏe & tự phục hồi** | `pi_health_publisher.py`, `self_healing_pi.py` | Gửi tải CPU, nhiệt độ Pi mỗi 2 s; theo dõi sụt áp, mã lỗi ESP32 và khôi phục kết nối USB LiDAR khi an toàn | C3 |

---

## 5.5.4 Phân hệ ③: Giao diện người dùng (Tablet)

Ứng dụng trên Samsung Galaxy Tab A6 (`Adam_face_tablet`) được viết bằng **Dart/Flutter** (đóng gói APK), hiện thực hóa chương trình con C7 (Mục 4.4.5):
- **Vẽ khuôn mặt tham số hóa:** Dùng Flutter `CustomPainter` vẽ trực tiếp mắt, lông mày, miệng nên chuyển biểu cảm mượt bằng nội suy tham số và tự sinh chớp mắt/liếc mắt khi rảnh.
- **Kết nối & đồng bộ:** Kết nối WebSocket tới `ws://<IP laptop>:8765` (lưu lịch sử IP, tự kết nối lại sau **2 s**), đồng bộ phụ đề và khẩu hình miệng theo mốc thời gian từng từ.
- **Thao tác chạm:** Chạm khi robot đang nói → gửi `stop_speaking` và đóng miệng tức thời; chạm khi robot đang rảnh → gửi `wake_up`.

**[Chèn Hình 5.12. Giao diện hiển thị khuôn mặt robot trên máy tính bảng]** *(giữ Hình 5.21 cũ)*

---

## 5.5.5 Phân hệ ④: Vi điều khiển và truyền động (ESP32)

Firmware (`firmware_esp32/`) được viết bằng **C/C++ trên FreeRTOS (lõi Arduino-ESP32)**, nạp bằng Arduino IDE 2 / PlatformIO, hiện thực hóa chương trình con C8 (Mục 4.4.6):
- **Đọc cảm biến:** Đọc hai encoder bằng **ngắt GPIO** ở mọi sườn xung (giải mã cầu phương 16 trạng thái); đọc **MPU6050** qua I²C ở 100 Hz (chỉ gửi $g_z$ trong `$T` lên ②, không tham gia vòng điều khiển tốc độ bánh); đo điện áp pin 6S Li-ion (19,8–24,2 V) qua bộ chia áp tỉ lệ 11 và ước lượng % pin / trạng thái sạc gửi trong `$B`.
- **Điều khiển tốc độ hai bánh:** Vòng kín **PI + bù thuận (FF) + chống bão hòa tích phân** chu kỳ 20 ms với hai bộ hệ số thấp/cao (Bảng 5.5, chuyển mượt trong dải 0,30–0,40 m/s), giới hạn gia tốc 320 vòng/phút/s, độ giật 1500 vòng/phút/s²; xuất PWM qua LEDC (giới hạn 470, bước đổi tối đa 27/chu kỳ).
- **An toàn phần cứng:** Xác thực mọi khung `VEL` bằng **CRC16-CCITT**; watchdog hai mức (**150 ms** dừng mềm, **480 ms** ngắt chân cho phép driver bằng bộ định thời độc lập 10 ms) và xử lý tức thời ký tự dừng khẩn từ ②.

**Bảng 5.5. Hệ số bộ điều khiển PI + FF trên ESP32**

| Dải / Bánh | $K_p$ | $K_i$ | $K_{aw}$ | Hệ số FF $a$ (PWM/vòng/phút) | Bù ma sát $c_0$ (PWM) |
|---|---|---|---|---|---|
| Thấp – Bánh 1 | 3,24 | 1,20 | 0,50 | 3,1300 | 45,90 |
| Thấp – Bánh 2 | 3,33 | 0,40 | 0,50 | 3,2473 | 58,15 |
| Cao – Bánh 1 | 4,35 | 1,20 | 0,80 | 3,0300 | 46,00 |
| Cao – Bánh 2 | 4,44 | 0,40 | 0,80 | 3,2473 | 58,15 |

*(Ghi chú: Firmware khai báo kích thước thiết kế $D = 0,100\text{ m}, B = 0,400\text{ m}$ cho chế độ chạy thử; khi vận hành ESP32 nhận trực tiếp tốc độ góc `rad/s`, còn quy đổi động học dùng giá trị hiệu chuẩn $r = 0,0507\text{ m}, b = 0,399\text{ m}$ ở ① và ②.)*
