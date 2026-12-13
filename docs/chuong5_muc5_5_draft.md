# 5.5 CHƯƠNG TRÌNH ĐIỀU KHIỂN

> **Ghi chú cho người biên tập (xóa khi dán vào Word):**
> - Số hình, bảng đánh tiếp theo phần trước Mục 5.5 (Hình 5.1–5.8 đã dùng ở 5.1–5.4). Khi dán vào Word, dùng *Insert Caption* để Word tự đánh lại số.
> - Thứ tự 5.5.2 → 5.5.5 tương ứng 1–1 với 4.4.3 → 4.4.6 (phân hệ ① ② ③ ④).
> - Mọi thông số đã đối chiếu với mã nguồn (xem bảng kiểm chứng ở cuối file).

Mục này trình bày cách nhóm hiện thực hóa các giải thuật ở Mục 4.4 thành chương trình chạy trên bốn thiết bị của robot. Mục 5.5.1 cho bức tranh tổng quan, gồm nền tảng lập trình, kiến trúc phần mềm, kênh truyền thông và trình tự khởi chạy. Các mục từ 5.5.2 đến 5.5.5 lần lượt mô tả chương trình của từng phân hệ ① ② ③ ④. Lưu đồ giải thuật không được nhắc lại mà chỉ tham chiếu tới Mục 4.4.

---

## 5.5.1 Tổng quan kiến trúc phần mềm và nền tảng lập trình

Phần mềm của robot gồm bốn phân hệ chạy trên bốn thiết bị độc lập, đúng với bốn khối ① ② ③ ④ của sơ đồ giải thuật tổng thể (Hình 4.33). Mỗi phân hệ dùng ngôn ngữ và nền tảng phù hợp với phần cứng của nó (Bảng 5.1). Các phân hệ chỉ trao đổi dữ liệu qua bốn loại kênh truyền thông đã chuẩn hóa là UART, TCP, MQTT và WebSocket (Hình 5.9, Bảng 5.2). Nhờ vậy, một phân hệ có thể khởi động lại hoặc thay thế mà không phải sửa mã nguồn của các phân hệ còn lại.

**Bảng 5.1. Nền tảng lập trình của bốn phân hệ**

| Phân hệ | Phần cứng / Hệ điều hành | Ngôn ngữ & công cụ phát triển | Thư viện / Framework chính | Vai trò giao tiếp |
|---|---|---|---|---|
| **① Điều phối và giám sát trung tâm** | Laptop (GPU RTX 3050) / Ubuntu 24.04 LTS | Python 3.12; VS Code, colcon, RViz2 | ROS 2 Jazzy, Nav2, SLAM Toolbox · Ollama (qwen2.5:3b, mxbai-embed-large), SQLite FTS5, ChromaDB · edge-tts · FastAPI, uvicorn · paho-mqtt, websockets | MQTT client · TCP client :9090 · WebSocket server :8765 · HTTP :8008 (nội bộ AI), :8080 (Dashboard) |
| **② Bộ điều khiển trung tâm** | Raspberry Pi 5 (4 GB) / Raspberry Pi OS | Python 3; VS Code Remote-SSH, VNC Viewer | Picamera2 + IMX500, MediaPipe, OpenCV, mô hình phân loại cảm xúc · ALSA (I²S) · pyserial, rplidar · Mosquitto, paho-mqtt | **MQTT broker :1883** · TCP server :9090 · UART 230 400 bps |
| **③ Giao diện người dùng** | Samsung Galaxy Tab A6 / Android | Dart, Flutter SDK (≥ 3.9); VS Code + Android Studio (máy ảo AVD) | Flutter CustomPainter, web_socket_channel | WebSocket client tới ① :8765 |
| **④ Vi điều khiển và truyền động** | ESP32 DevKit / FreeRTOS (lõi Arduino-ESP32) | C/C++; Arduino IDE 2 hoặc PlatformIO (nền `espressif32@6.12.0`, bo `esp32dev`) | esp_timer, LEDC (PWM), Wire (I²C cho MPU6050), ngắt GPIO cho encoder | UART 230 400 bps với ② |

**[Chèn Hình 5.9. Sơ đồ kiến trúc phần mềm và truyền thông tổng thể]**

```mermaid
flowchart LR
  subgraph P1["① LAPTOP · Ubuntu 24.04 · ROS 2 Jazzy"]
    direction TB
    AI["robot_backend.py<br/>Hội thoại · RAG · LLM · TTS"]
    NAVB["adam_nav_bridge.py<br/>MQTT ⇄ Nav2"]
    NAV2["Nav2: AMCL · SmacPlanner2D<br/>Regulated Pure Pursuit"]
    BR["adam_spine_bridge.py<br/>/scan · /odom · /cmd_vel"]
    DB["Dashboard CDT14 (FastAPI :8080)<br/>+ Supervisor tự phục hồi"]
    NAVB <--> NAV2 <--> BR
  end
  subgraph P2["② RASPBERRY PI 5 · Python 3"]
    direction TB
    MQ[("Mosquitto<br/>broker :1883")]
    AUD["Audio_service<br/>VAD · phát loa · khóa micro"]
    VIS["Computer_vision_1<br/>người · mặt · cảm xúc"]
    SP["adam_spine.py<br/>UART · LiDAR · an toàn · odometry"]
    HL["pi_health · self_healing"]
    AUD <--> MQ
    VIS --> MQ
    HL --> MQ
  end
  subgraph P3["③ TABLET · Flutter / Dart"]
    APP["Ứng dụng mặt robot<br/>biểu cảm · phụ đề · chạm"]
  end
  subgraph P4["④ ESP32 · C/C++ · FreeRTOS"]
    FW["Firmware điều khiển 2 bánh<br/>PI + FF · CRC16 · watchdog"]
  end
  AI <-->|"MQTT :1883<br/>WAV, nhận diện, ACK"| MQ
  NAVB <-->|"MQTT<br/>goal · cancel · status"| MQ
  DB <-->|"MQTT<br/>pin · sức khỏe Pi"| MQ
  BR <-->|"TCP :9090<br/>SCAN2, ODOM ⇄ CMD"| SP
  AI <-->|"WebSocket :8765<br/>biểu cảm, phụ đề ⇄ chạm"| APP
  SP <-->|"UART 230 400 bps<br/>VEL + CRC16 ⇄ $T 50 Hz, $B 1 Hz"| FW
```

Hình 5.9 cho thấy ba điểm then chốt của kiến trúc:
- **Raspberry Pi 5 là điểm trung chuyển dữ liệu của robot.** Pi chứa bộ môi giới tin nhắn MQTT, máy chủ TCP cho dữ liệu tự hành, và là thiết bị duy nhất nói chuyện trực tiếp với ESP32.
- **Laptop chỉ là máy khách của các kênh trên.** Khi laptop mất kết nối, ② và ④ vẫn tự dừng an toàn (Mục 4.4.4.3).
- **Máy tính bảng nối trực tiếp tới chương trình điều phối ở ① qua WebSocket.** Về mặt mạng vật lý, Tablet có thể đi qua mạng của robot, nhưng về logic nó là máy khách của ①.

**Bảng 5.2. Kênh truyền thông giữa các phân hệ**

| Kênh | Chiều | Giao thức / cổng | Nội dung chính | Cơ chế tin cậy |
|---|---|---|---|---|
| ② → ④ | Lệnh | UART 230 400 bps (`/dev/adam_esp32`) | Khung `VEL` gồm tốc độ góc hai bánh (*ω*ₗ, *ω*ᵣ, rad/s) kèm mã CRC16; một ký tự riêng để dừng khẩn tức thời | CRC16-CCITT; watchdog tại ④: **150 ms** dừng mềm, **480 ms** báo lỗi và ngắt bộ dẫn động |
| ④ → ② | Phản hồi | UART 230 400 bps | `$T` **mỗi 20 ms (50 Hz)**: số xung, tốc độ hai bánh, *g*_z, trạng thái, mã lỗi, PWM · `$B` **mỗi 1 s (1 Hz)**, hoặc ngay khi đổi trạng thái sạc/cảnh báo: điện áp, % pin | Mã CRC16 (4 ký tự HEX) cuối mỗi khung |
| ② ⇄ ① (tự hành) | Hai chiều | TCP :9090 (máy chủ trên ②) | ② → ①: `SCAN2` (360 ô góc 1°), `ODOM`, `STATE` · ① → ②: `CMD` (*ω*ₗ, *ω*ᵣ), dừng khẩn / đặt lại, căn hướng cuối, quay về phía người dùng | Watchdog tại ②: **150 ms** bắt đầu giảm dần, **350 ms** cắt hẳn; LiDAR quá **0,5 s** thì dừng khẩn |
| ② ⇄ ① (hội thoại, giám sát) | Hai chiều | MQTT, broker Mosquitto trên ② :1883 | `robot/audio/input` (đoạn nói WAV 16 kHz) · `robot/audio/output` (âm thanh phản hồi) · `robot/audio/ack` (đã nhận / đang phát / xong / lỗi / hủy) · `robot/vision/detections` · `robot/system/battery` · `robot/system/pi_health` | QoS 1 cho âm thanh; lọc gói trùng theo mã định danh; không lưu giữ (retain) bản tin cũ |
| ① nội bộ qua broker | Hai chiều | MQTT | `robot/navigation/goal`, `robot/navigation/cancel` (điều phối → Nav2) · `robot/navigation/status`, `robot/navigation/moving` (Nav2 → điều phối, thị giác, âm thanh) | QoS 1 cho trạng thái; tín hiệu "đang di chuyển" có thời hạn hiệu lực |
| ① ⇄ ③ | Hai chiều | WebSocket `ws://<IP laptop>:8765` | ① → ③: trạng thái, cảm xúc, hướng nhìn, khẩu hình, phụ đề kèm mốc thời gian từng từ, pin · ③ → ①: `wake_up`, `stop_speaking` | ③ tự kết nối lại sau **2 s** khi mất kết nối |

**Bảng 5.3. Trình tự khởi chạy các phân hệ**

| Bước | Phân hệ | Chương trình / dịch vụ | Chức năng |
|---|---|---|---|
| 1 | ④ | Firmware `esp32_dual_motor_firmware.ino` | Chạy ngay khi cấp nguồn. Bộ dẫn động bị **ngắt** cho tới khi nhận lệnh hợp lệ đầu tiên |
| 2 | ② | systemd: `alsa-mic-init`, `audio-service` (`Audio_service/main.py`), `mosquitto`, `adam_spine.py`, chương trình thị giác `emotion_detection.py`, `adam-pi-health` | Tự khởi động khi Pi bật nguồn; tự chạy lại khi tiến trình lỗi |
| 3 | ① | systemd: `adam-base` (`real_lidar.launch.py`: robot_state_publisher + `adam_spine_bridge.py`) | Nối TCP với ②, công bố `/scan`, `/odom`, cây TF |
| 4 | ① | systemd: `adam-nav2` (`real_navigation.launch.py`) | Bản đồ, AMCL, Nav2, `adam_nav_bridge.py`. Được bật/tắt theo chế độ AUTO/MANUAL chọn trên Dashboard |
| 5 | ① | systemd: `adam-ai` (`robot_backend.py`, HTTP :8008 + WebSocket :8765); `adam-supervisor`; Dashboard (`run_gateway.sh`, :8080) | Điều phối hội thoại, tự phục hồi, giao diện quản trị |
| 6 | ③ | Ứng dụng Android | Nhập địa chỉ IP của laptop một lần (lưu lịch sử), sau đó tự kết nối |

---

## 5.5.2 Phân hệ ①: Hệ thống điều phối và giám sát trung tâm (Laptop)

Phân hệ ① gồm ba chương trình, tương ứng với ba chương trình con C1, C2, C3 ở Mục 4.4.3.

### a) Chương trình điều phối hội thoại AI

Chương trình được viết bằng Python, gói trong thư mục `AI ADAM`. Tệp khởi chạy là `robot_backend.py`. Các mô-đun chính:
- **`robot_backend.py`:** quản lý phiên tương tác, nhận đoạn nói và kết quả nhận diện qua MQTT, rẽ nhánh hỏi đáp / dẫn đường / dừng–hủy theo lưu đồ Hình 4.34–4.35, và chạy máy chủ WebSocket :8765 cho Tablet (`src/ws_server.py`).
- **Nhận dạng tiếng nói:** dịch vụ nhận dạng tiếng Việt trực tuyến qua thư viện SpeechRecognition (`src/voice_listener.py`), có phương án dự phòng Azure Speech (`src/azure_stt_fallback.py`).
- **Hỏi đáp tri thức** (chương trình con C1):
  - `src/scope_guard.py` lọc phạm vi câu hỏi.
  - `src/retrieval.py` tra cứu lai: tìm theo từ khóa bằng SQLite FTS5 và tìm theo nghĩa bằng ChromaDB, với vector nhúng tạo bởi mô hình `mxbai-embed-large`. Kết quả chỉ được dùng khi đạt ngưỡng liên quan 0,20.
  - `src/llm_router.py` định tuyến mô hình ngôn ngữ ở chế độ *ưu tiên cục bộ*: mặc định dùng Ollama `qwen2.5:3b` với ngữ cảnh 4096 token và tối đa 384 token cho mỗi câu trả lời; khi mô hình cục bộ không đáp ứng thì chuyển sang dịch vụ DeepSeek.
- **Tổng hợp giọng nói** (`src/tts_stream.py`): dùng edge-tts với giọng `vi-VN-NamMinhNeural`, có phương án dự phòng Azure Speech. Bên cạnh âm thanh, mô-đun còn tạo mốc thời gian của từng từ và hình miệng để Tablet đồng bộ phụ đề và khẩu hình (Mục 4.4.5).

Cơ sở tri thức được xây dựng một lần từ tài liệu chính thức của Khoa (chương trình đào tạo, sơ đồ phòng tòa X, quy chế học vụ). Tài liệu được chuẩn hóa, chia đoạn, rồi lưu đồng thời vào chỉ mục từ khóa SQLite và kho vector ChromaDB (Hình 5.10).

**[Chèn Hình 5.10. Quy trình xây dựng cơ sở dữ liệu tri thức lai]** *(giữ Hình 5.18 của bản cũ)*

### b) Chương trình tự hành trên ROS 2 Jazzy

Mã nguồn tự hành nằm trong không gian làm việc `ROS2/` và được biên dịch bằng `colcon`. Các gói dùng trên robot thật:
- **`adam_description`:** mô hình URDF của robot, với chuỗi khung tọa độ `base_footprint` → `base_link` → `laser_frame`; LiDAR đặt lệch 0,165 m về phía trước so với tâm trục bánh.
- **`adam_bringup`:**
  - Các tệp launch cho robot thật: `real_slam.launch.py` để lập bản đồ, `real_lidar.launch.py`, `real_navigation.launch.py`.
  - Cấu hình Nav2 `config/real/nav2_real_params.yaml`.
  - Bản đồ tầng 3 tòa X kèm vùng cấm đi (keepout) và tệp 15 điểm đến `floor_x3_waypoints.yaml`.
  - Hai cầu nối viết bằng Python:
    - **`adam_spine_bridge.py`:** máy khách TCP tới ②. Nó đổi khung `SCAN2` thành chủ đề `/scan`, đổi khung `ODOM` thành chủ đề `/odom` và biến đổi `odom → base_footprint`. Theo chiều ngược lại, nó đổi `/cmd_vel` (*v*\*, *ω*\*) thành (*ω*\*ₗ, *ω*\*ᵣ) theo công thức (4.10), dùng *r* = 0,0507 m, *b* = 0,399 m, rồi gửi khung `CMD` xuống ②.
    - **`adam_nav_bridge.py`:** nhận mục tiêu và lệnh hủy từ chương trình điều phối qua MQTT, chuyển thành mục tiêu Nav2, rồi báo trạng thái `robot/navigation/status` và tín hiệu đang di chuyển `robot/navigation/moving` (1 Hz).

Trên robot thật, nhóm **không dùng `ros2_control`**: tham số `use_ros2_control:=false` trong launch. Gói `adam_hardware` chỉ dùng trong mô phỏng Gazebo. Lý do: vòng điều khiển tốc độ bánh đã chạy kín trên ESP32 (Mục 5.5.5), còn lớp an toàn chạy trên Pi. Laptop chỉ cần gửi vận tốc đặt qua mạng.

Bản đồ được lập bằng SLAM Toolbox ngay trên robot thật. Khi vận hành, robot định vị bằng AMCL trên bản đồ tĩnh. Cây TF đầy đủ là `map → odom → base_footprint → base_link → laser_frame`, trong đó `map → odom` do AMCL cung cấp và `odom → base_footprint` do `adam_spine_bridge.py` cung cấp (Hình 5.11). Bảng 5.4 tổng hợp các tham số Nav2 dùng trên robot thật.

**[Chèn Hình 5.11. Cây biến đổi tọa độ TF của robot]** *(giữ Hình 5.14 cũ)*
**[Chèn Hình 5.12. Bản đồ tầng 3 tòa X kèm 15 điểm đến]** *(giữ Hình 5.16 cũ)*

**Bảng 5.4. Tham số cấu hình ngăn xếp điều hướng Nav2 trên robot thật**

| Khối Nav2 | Plugin / Tham số | Giá trị | Lý do lựa chọn |
|---|---|---|---|
| **Định vị (AMCL)** | Mô hình chuyển động / mô hình cảm biến | Vi sai / trường khả năng (*likelihood field*), 360 tia | Khớp robot hai bánh vi sai và LiDAR 360° |
| | Số hạt | 600 – 2500 | Đủ hội tụ trong hành lang dài, vẫn nhẹ cho CPU |
| | Ngưỡng cập nhật | 0,03 m / 0,03 rad | Cập nhật thường xuyên khi robot đi chậm |
| **Bản đồ chi phí** | Bán kính thân robot / độ phân giải ô | 0,255 m / 0,05 m | Khớp kích thước khung robot |
| | Cục bộ: kích thước, tần số, lớp vật cản | 4 × 4 m, 5 Hz, lớp voxel | Phát hiện vật cản động quanh robot |
| | Cục bộ: giãn nở *R* / *k* | 0,55 m / 4,0 | Giữ khoảng cách an toàn khi bám đường |
| | Toàn cục: giãn nở *R* / *k*; bộ lọc vùng cấm | 1,15 m / 4,5; KeepoutFilter | Đường đi ưu tiên giữa hành lang, tránh khu vực cấm |
| **Lập đường toàn cục** | `SmacPlanner2D` (dung sai 0,25 m, hệ số chi phí di chuyển 2,0, tối đa 2,5 s) + `SimpleSmoother` | — | Tìm đường theo chi phí trên lưới 2D, làm mượt đường gấp khúc |
| **Bám đường cục bộ** | `RegulatedPurePursuitController`, tần số điều khiển 10 Hz | — | Bám đường êm, dễ chỉnh tham số, phù hợp hành lang |
| | Vận tốc mong muốn | **0,58 m/s** | Giới hạn trên của dải tốc độ yêu cầu |
| | Điểm nhìn trước | 0,60 m (0,40 – 0,85 m theo tốc độ) | Ổn định khi chạy thẳng, vẫn ôm được khúc cua |
| | Giảm tốc khi cua / gần vật cản | Bán kính cong < 0,65 m; tốc độ tối thiểu 0,45 m/s | Giảm vọt lố khi rẽ |
| | Tiếp cận đích | 0,16 m/s trong 0,40 m cuối | Dừng chính xác |
| | Quay tại chỗ trước khi đi | Khi lệch > 0,55 rad, quay với 1,75 rad/s | Tránh đi vòng khi hướng ban đầu lệch nhiều |
| | Kiểm tra va chạm trên đường | 1,1 s phía trước | Dừng trước vật cản xuất hiện đột ngột |
| **Kiểm tra đích / tiến độ** | Sai số vị trí cho phép | 0,06 m (hướng cuối do ② căn chỉnh) | Khớp yêu cầu ở Bảng 4.18 |
| | Kiểm tra tiến độ | Phải đi ≥ 0,08 m trong 15 s | Phát hiện robot bị kẹt |
| **Làm mượt vận tốc** | *v*ₘₐₓ / *ω*ₘₐₓ (tần số 20 Hz) | 0,58 m/s / 1,80 rad/s | Khớp giới hạn bánh ở ④ (12 rad/s) |
| | Gia tốc / giảm tốc | 0,90 / 1,35 m/s²; 3,2 / 3,4 rad/s² | Robot cao, tránh chúi khi tăng giảm tốc |
| **Giám sát va chạm** | Vùng dừng / vùng giảm tốc (LiDAR đã lọc thân robot) | Đa giác phía trước tới 0,40 m: dừng · tới 0,70 m: giảm còn 75 % | Lớp an toàn của Nav2, bổ sung cho phản xạ 0,20 m ở ② |

### c) Chương trình giám sát và quản trị

Chương trình này hiện thực hóa chương trình con C3 (Mục 4.4.3.3), gồm hai tiến trình tách biệt để một tiến trình lỗi không kéo theo tiến trình kia:

- **Dashboard CDT14** (`cdt14_dashboard/`): máy chủ web FastAPI chạy bằng uvicorn trên cổng **8080**, giao diện HTML/JavaScript mở bằng trình duyệt. Dashboard kết nối đồng thời tới ROS 2, MQTT và chương trình điều phối để:
  - Hiển thị bản đồ, vị trí robot, đường đi Nav2, pin và tình trạng từng nguồn dữ liệu, kèm phân loại Bình thường / Cảnh báo / Quá hạn theo (4.11) với ngưỡng ghi trong `config.py`.
  - Cho phép quản trị viên gửi điểm đến, chuyển chế độ AUTO/MANUAL, lái tay (có watchdog 300 ms), nhấn dừng khẩn và đặt lại.
  - Phân quyền Quan sát / Vận hành và ghi nhật ký thao tác.
  - Khi nguồn ESP32, odometry hoặc LiDAR Quá hạn, Dashboard khóa lệnh chuyển động và ép vận tốc về 0 (cấp 2, Bảng 4.23).
- **Supervisor tự phục hồi** (dịch vụ `adam-supervisor`): theo dõi lỗi phần mềm và lỗi truyền động, thực hiện các bước phục hồi có kiểm soát như xóa bản đồ chi phí hay làm mới định vị, rồi thông báo bằng giọng nói tiếng Việt qua chương trình điều phối.

**[Chèn Hình 5.13. Giao diện Dashboard giám sát và quản trị]** *(chụp màn hình mới)*

---

## 5.5.3 Phân hệ ②: Bộ điều khiển trung tâm (Raspberry Pi 5)

Phân hệ ② gồm bốn chương trình Python chạy song song dưới dạng dịch vụ systemd. Nhóm lập trình và theo dõi các chương trình này từ xa qua VS Code Remote-SSH. Mosquitto chạy ngay trên Pi làm bộ môi giới MQTT cho cả hệ thống. Bảng 5.5 tổng hợp các tiến trình trên Pi.

**Bảng 5.5. Các tiến trình chạy trên Raspberry Pi 5**

| Tiến trình | Thư mục / tệp | Chức năng chính | Chương trình con (Mục 4.4) |
|---|---|---|---|
| Lõi điều khiển nhúng | `adam_spine/adam_spine.py` | Giao tiếp UART với ESP32; thu LiDAR; phản xạ an toàn; tính odometry; máy chủ TCP :9090 | C6, phần odometry của C2 |
| Âm thanh | `Audio_service/main.py` | Thu âm, tách đoạn tiếng nói; phát loa; khóa micro khi loa phát | C5 |
| Thị giác | `Computer_vision_1/emotion_detection.py` | Phát hiện người, khuôn mặt, danh tính, cảm xúc, hướng nhìn | C4 |
| Sức khỏe thiết bị | `adam_spine/pi_health_publisher.py`, `self_healing_pi.py` | Gửi tải CPU, nhiệt độ chip mỗi 2 s; phân loại lỗi và tự phục hồi | C3 (nguồn dữ liệu) |

**a) Lõi điều khiển nhúng `adam_spine.py`.** Đây là chương trình quan trọng nhất trên Pi. Nó chạy thuần Python, không cần ROS, để nhẹ và khởi động nhanh. Chương trình gồm các luồng song song:
- **Luồng UART:** gửi lệnh `TELEM 1` để ESP32 bật chế độ phản hồi gọn; đọc khung `$T`, `$B`; gửi khung `VEL` kèm CRC16.
- **Luồng LiDAR:** đọc RPLIDAR A1M8; quy mỗi lượt quét về 360 ô góc 1° (bỏ điểm gần hơn 0,10 m); tính khoảng cách nhỏ nhất (bỏ các tia rơi vào thân robot) cho phản xạ an toàn.
- **Bộ tích phân odometry:** tính theo công thức (4.8) với mỗi khung `$T`, kết hợp encoder và *g*_z, có cơ chế giữ góc khi đứng yên.
- **Máy chủ TCP :9090:** gửi `SCAN2`, `ODOM`, `STATE` lên ①; nhận `CMD` và áp dụng các kiểm tra an toàn của chương trình con C6, gồm vật cản < 0,20 m (nhả > 0,25 m sau 0,30 s), LiDAR quá 0,5 s, watchdog 150/350 ms. Khi có sự cố, chương trình gửi ngay ký tự dừng khẩn xuống ESP32.

**b) Âm thanh `Audio_service`.**
- Micro INMP441 và mạch khuếch đại MAX98357A nối với Pi qua chuẩn I²S, được cấu hình bằng ALSA (dịch vụ `alsa-mic-init` chạy trước).
- Âm thanh được thu ở 16 kHz, đơn kênh, 16 bit, khối 512 mẫu. Bộ phát hiện tiếng nói theo năng lượng dùng các tham số ở Mục 4.4.4.2.
- Âm thanh phản hồi nhận qua MQTT được đưa vào **hàng đợi phát**. Mỗi gói được báo trạng thái qua `robot/audio/ack`, để ① và ③ đồng bộ phụ đề, khẩu hình.
- Chế độ mặc định là **bán song công**: micro khóa khi loa phát, và chỉ mở lại khi hàng đợi rỗng, ① rảnh, và đã qua 0,10 s.

**c) Thị giác `Computer_vision_1`.** Ảnh 640 × 480 được xử lý theo hai tầng như Bảng 5.6. Kết quả được gửi lên ① qua `robot/vision/detections`.

**Bảng 5.6. Phân bổ xử lý thị giác giữa camera IMX500 và CPU Raspberry Pi**

| Tầng | Mô hình / mô-đun | Nơi thực thi | Chức năng |
|---|---|---|---|
| Phát hiện người | SSD MobileNetV2 FPN-Lite 320 × 320 | Bộ xử lý nơ-ron trên cảm biến IMX500 | Tìm hộp bao người |
| Cổng kích hoạt | `imx500_gating.py` | CPU Pi | Tin cậy ≥ 0,55, diện tích ≥ 6 %, duy trì ≥ 0,5 s; khóa khi robot di chuyển |
| Mặt, danh tính, cảm xúc | MediaPipe Face Landmarker + nhận diện danh tính (`face_identity.py`) + mô hình phân loại 7 cảm xúc | CPU Pi | Căn chỉnh mặt, kiểm tra chất lượng *Q* ≥ 0,38, phân loại và xác nhận cảm xúc |
| Hướng nhìn, cử chỉ | `gaze_tracking.py`, `gesture_detector.py` | CPU Pi | Gửi hướng nhìn để mắt robot nhìn theo người dùng |

**d) Sức khỏe thiết bị.**
- `pi_health_publisher.py` (dịch vụ `adam-pi-health`) gửi tải CPU và nhiệt độ chip lên `robot/system/pi_health` mỗi 2 s.
- `self_healing_pi.py` chạy bên trong `adam_spine.py`: phân loại mã lỗi của ESP32, theo dõi sụt áp nguồn Pi và pin yếu, và chỉ cho phép tự phục hồi khi đủ điều kiện an toàn. Một ví dụ là khôi phục kết nối USB của LiDAR.

---

## 5.5.4 Phân hệ ③: Giao diện người dùng (Tablet)

Ứng dụng khuôn mặt robot (`Adam_face_tablet/apptest`) được viết bằng Dart trên nền Flutter. Nhóm phát triển trên VS Code với tiện ích Flutter, chạy thử trên máy ảo Android Studio, rồi đóng gói thành tệp APK để cài lên Samsung Galaxy Tab A6. Ứng dụng gồm ba khối:

- **Vẽ khuôn mặt** (`lib/adam/`): khuôn mặt được vẽ hoàn toàn bằng mã qua Flutter CustomPainter, gồm mắt, lông mày, miệng và phụ kiện, chứ không dùng ảnh động có sẵn. Nhờ vậy, mỗi biểu cảm chỉ là một bộ tham số, và việc chuyển giữa hai biểu cảm chỉ là nội suy tham số (Mục 4.4.5). Ứng dụng còn tự sinh hành vi chớp mắt, liếc mắt khi không có tương tác.
- **Dịch vụ kết nối** (`lib/services/robot_socket_service.dart`):
  - Kết nối WebSocket tới `ws://<IP laptop>:8765` và **tự kết nối lại sau 2 s** khi mất mạng.
  - Phân loại gói nhận được: trạng thái, cảm xúc, hướng nhìn, khẩu hình, phụ đề kèm dòng thời gian, pin.
  - Đồng bộ phụ đề và hình miệng theo mốc thời gian của từng từ (công thức 4.16).
- **Thao tác chạm** (`lib/screens/adam_screen.dart`): chạm khi robot đang nói thì gửi `stop_speaking` và lập tức đóng miệng, chuyển sang trạng thái lắng nghe; chạm khi robot đang rảnh thì gửi `wake_up`.

Địa chỉ IP của laptop được nhập một lần trên màn hình cấu hình và được lưu lịch sử, nên không cần nhập lại.

**[Chèn Hình 5.14. Giao diện chính khuôn mặt robot]** *(giữ Hình 5.21 cũ)*
**[Chèn Hình 5.15. Giao diện cấu hình địa chỉ IP]** *(giữ Hình 5.22 cũ)*

---

## 5.5.5 Phân hệ ④: Vi điều khiển và truyền động (ESP32)

Firmware được viết bằng C/C++ trên lõi Arduino-ESP32, chạy trên hệ điều hành thời gian thực FreeRTOS, và được biên dịch, nạp bằng Arduino IDE 2 hoặc PlatformIO. Mã nguồn nằm trong thư mục `firmware_esp32/`:

| Tệp | Nội dung |
|---|---|
| `esp32_dual_motor_firmware.ino` | Chương trình chính: đọc encoder, vòng điều khiển 20 ms, nhận lệnh, gửi phản hồi |
| `dual_v2_core.h` | Máy trạng thái, xử lý lệnh vận tốc, phát hiện lỗi |
| `pi_aw_controller.h`, `decel_tail_shaper.h` | Bộ điều khiển PI + FF chống bão hòa; khâu định hình tốc độ đặt giới hạn gia tốc và độ giật |
| `nav_protocol.h` | Khung `VEL`, `$T`, `$B` và mã CRC16-CCITT |
| `mpu6050_task.h`, `battery_task.h` | Đọc cảm biến quán tính; đo và ước lượng pin |
| `firmware_config.h` | Hệ số điều khiển, giới hạn và thông số pin |

Các điểm hiện thực chính:

- **Đọc encoder bằng ngắt GPIO.** Hai kênh A, B của mỗi encoder gây ngắt ở mọi sườn xung. Hàm ngắt tra bảng giải mã cầu phương 16 trạng thái để tăng hoặc giảm bộ đếm, đồng thời đếm các chuyển trạng thái không hợp lệ để chẩn đoán nhiễu.
- **Điều khiển vòng kín PI + FF** theo công thức (4.17), chu kỳ 20 ms. Có hai bộ hệ số cho dải tốc độ thấp và cao (Bảng 5.7), chuyển mượt khi robot đi từ 0,30 đến 0,40 m/s. PWM được xuất bằng bộ LEDC, giới hạn 470 đơn vị, mỗi chu kỳ đổi tối đa 27 đơn vị. Chiều quay được xuất riêng.
- **Xác thực lệnh và an toàn.**
  - Khung `VEL` phải đúng định dạng và đúng mã CRC16-CCITT mới được chấp nhận (Hình 5.16).
  - Watchdog có hai mức: 150 ms thì dừng mềm; 480 ms thì một bộ định thời độc lập (quét mỗi 10 ms) chuyển sang trạng thái lỗi và kéo chân cho phép của bộ dẫn động xuống mức thấp.
  - Ký tự dừng khẩn từ ② được xử lý ngay trong vòng đọc UART.
- **Cảm biến quán tính MPU6050** được đọc qua I²C ở 100 Hz và hiệu chuẩn độ lệch không khi robot đứng yên. Ở chế độ vận hành bằng lệnh vận tốc, **chỉ giá trị *g*_z được gửi lên ② trong khung `$T`** để tính odometry. Cảm biến không tham gia vòng điều khiển bánh.
- **Đo pin.** Điện áp được đo qua bộ chia áp 100 kΩ / 10 kΩ (tỉ lệ 11) và quy đổi theo đường đặc tính bộ pin 6 cell Li-ion: 19,8 V ứng với 0 %, 24,2 V ứng với 100 %. Trạng thái sạc được **ước lượng** từ diễn biến điện áp. Kết quả được gửi trong khung `$B`.

**Bảng 5.7. Hệ số bộ điều khiển PI + FF trên ESP32**

| Dải / Bánh | *K*_p | *K*_i | *K*_aw | Hệ số FF *a* (PWM/vòng/phút) | Bù ma sát tĩnh *c*₀ (PWM) | Gia tốc *A* (vòng/phút/s) | Độ giật *J* (vòng/phút/s²) |
|---|---|---|---|---|---|---|---|
| Thấp – Bánh 1 | 3,24 | 1,20 | 0,50 | 3,1300 | 45,90 | 320 | 1500 |
| Thấp – Bánh 2 | 3,33 | 0,40 | 0,50 | 3,2473 | 58,15 | 320 | 1500 |
| Cao – Bánh 1 | 4,35 | 1,20 | 0,80 | 3,0300 | 46,00 | 320 | 1500 |
| Cao – Bánh 2 | 4,44 | 0,40 | 0,80 | 3,2473 | 58,15 | 320 | 1500 |

> **Ghi chú về kích thước bánh xe.** Tệp `firmware_config.h` khai báo đường kính bánh 0,100 m và vết bánh 0,400 m theo thiết kế cơ khí. Các thông số này chỉ dùng ở các chế độ chạy thử theo quãng đường. Ở chế độ vận hành, ESP32 nhận trực tiếp tốc độ góc (rad/s) nên không cần kích thước bánh. Việc quy đổi giữa vận tốc robot và tốc độ góc bánh được thực hiện ở ② và ① với giá trị **đã hiệu chuẩn thực nghiệm *r* = 0,0507 m, *b* = 0,399 m**.

**[Chèn Hình 5.16. Mã nguồn hàm xác thực khung VEL và CRC16-CCITT]** *(giữ Hình 5.11 cũ)*

---

## Ghi chú cho người biên tập (không đưa vào luận văn)

### Hình và bảng: giữ / thay / bỏ so với bản Word cũ

| Bản cũ | Xử lý | Bản mới |
|---|---|---|
| Bảng 5.1 (công cụ lập trình) | **Thay** (sửa "PCNT" thành ngắt GPIO, thêm cột giao tiếp) | Bảng 5.1 |
| Hình 5.9 (Arduino IDE) | **Bỏ**, hoặc dời xuống 5.5.5 nếu muốn giữ ảnh công cụ | — |
| *(thiếu Hình 5.10)* | **Thêm mới**: sơ đồ kiến trúc phần mềm | Hình 5.9 |
| Bảng 5.2 (kênh truyền thông) | **Thay** (watchdog 150/350 & 150/480 ms; `$T` 50 Hz; `$B` 1 Hz; thêm kênh MQTT dẫn đường) | Bảng 5.2 |
| — | **Thêm mới**: trình tự khởi chạy | Bảng 5.3 |
| Hình 5.11 (mã VEL + CRC16) | **Giữ**, dời xuống 5.5.5 | Hình 5.16 |
| Bảng 5.3 (hệ số PI + FF) | **Giữ**, thêm cột độ giật | Bảng 5.7 |
| Hình 5.12 (VNC Viewer) | **Bỏ** | — |
| Bảng 5.4 (phân bổ thị giác) | **Giữ**, thêm dòng hướng nhìn và cử chỉ | Bảng 5.6 |
| Hình 5.13 (mã `on_message`) | **Bỏ** | — |
| Hình 5.14 (cây TF) | **Giữ** | Hình 5.11 |
| Hình 5.15 (bản đồ Gazebo) | **Bỏ**, trừ khi Chương 6 so sánh mô phỏng với thực tế | — |
| Hình 5.16 (bản đồ X3 + 15 điểm) | **Giữ** | Hình 5.12 |
| Bảng 5.5 (Nav2, còn "Điền sau", ghi Navfn/DWB) | **Thay toàn bộ** bằng tham số thật | Bảng 5.4 |
| Hình 5.17 (cấu hình DWB) | **Bỏ** (DWB không còn dùng) | — |
| Hình 5.18 (quy trình RAG) | **Giữ** | Hình 5.10 |
| — | **Thêm mới**: chụp màn hình Dashboard | Hình 5.13 |
| — | **Thêm mới**: bảng tiến trình trên Pi | Bảng 5.5 |
| Hình 5.19 (Flutter + Android Studio) | **Bỏ** (đã nêu bằng lời) | — |
| Hình 5.20 (mã `sendAction`) | **Bỏ** | — |
| Hình 5.21, 5.22 (giao diện mặt, cấu hình IP) | **Giữ** | Hình 5.14, 5.15 |

### Bảng kiểm chứng thông số theo code

| Thông số | Giá trị | Nguồn |
|---|---|---|
| Ubuntu, Python, ROS | 24.04.5 LTS; 3.12.3; Jazzy | `lsb_release`, `/opt/ros/jazzy` trong dịch vụ `adam-base` |
| Dịch vụ laptop | `adam-base`, `adam-nav2`, `adam-ai` (:8008 + :8765), `adam-supervisor` | `/etc/systemd/system/adam-*.service` |
| Dashboard | FastAPI + uvicorn, :8080 | `cdt14_dashboard/requirements.txt`, `run_gateway.sh:25–26` |
| Dịch vụ Pi có trong repo | `audio-service`, `alsa-mic-init`, `adam-pi-health` (chu kỳ 2 s) | `Audio_service/*.service`, `adam_spine/adam-pi-health.service` |
| UART, cổng TCP, MQTT | `/dev/adam_esp32`; 9090; 1883 | `adam_spine.py:60–61, 102` |
| Chế độ phản hồi gọn; `$T` 20 ms; `$B` 1 s | `TELEM 1` | `adam_spine.py:1269`; `esp32_dual_motor_firmware.ino` (khối gửi phản hồi, dòng ~387–420) |
| Khung TCP | `SCAN2`, `ODOM`, `STATE`, `CMD`, `ESTOP`/`RESET`, `FINAL`, `FACE_TURN` | `adam_spine.py:906, 918, 2428–2706, 2928` |
| MQTT broker IP phía laptop | biến `MQTT_BROKER_IP` (mặc định IP của Pi) | `AI ADAM/src/config.py:95` |
| LLM, nhúng, chế độ, ngữ cảnh, độ dài | qwen2.5:3b; mxbai-embed-large; local_first; 4096; 384 | `AI ADAM/src/config.py:37–52` |
| Kho vector, ngưỡng liên quan | `vector_db/chroma_db`; 0,20 | `config.py:71, 75` |
| TTS | edge-tts, `vi-VN-NamMinhNeural`, dự phòng Azure | `src/tts_stream.py:7, 41, 92` |
| STT | SpeechRecognition (Google, vi-VN), dự phòng Azure | `src/voice_listener.py:637`, `src/azure_stt_fallback.py` |
| Không dùng ros2_control trên robot thật | `use_ros2_control:=false` | `real_navigation.launch.py:51`, `real_slam.launch.py:49` |
| LiDAR lệch 0,165 m | `lidar_x:=0.165` | `real_navigation.launch.py:51` |
| 15 điểm đến | `floor_x3_waypoints.yaml` | `config/floor_x3_waypoints.yaml` |
| Toàn bộ Bảng 5.4 | — | `config/real/nav2_real_params.yaml` (AMCL 1–35; controller 68–122; costmap 129–215; planner 223–242; smoother 244–252; velocity_smoother 288–297; collision_monitor 323–356) |
| Tự kết nối lại 2 s | `Duration(seconds: 2)` | `robot_socket_service.dart:1533` |
| Bảng 5.7 | khớp `LOW_TUNING`, `HIGH_TUNING` | `firmware_esp32/firmware_config.h` |
| Chế độ chống bão hòa dùng khi vận hành | bám theo PWM thực xuất (`AW_MODE_TRACKING`) | `dual_v2_core.h:1015`, `pi_aw_controller.h:347–351` |
| Watchdog ESP32, bộ định thời 10 ms | 150 / 480 ms | `dual_v2_core.h:44`, `.ino` (hàm `watchdog`, `esp_timer_start_periodic(...,10000)`) |
| Pi watchdog, LiDAR, vật cản | 150/350 ms; 0,50 s; 0,20/0,25 m, 0,30 s | `adam_spine.py:1029–1045` |
| Chia áp, dải pin | 11; 19,8–24,2 V | `firmware_config.h` (`battery_config`) |

### Điểm cần người dùng xác nhận
1. **Tên dịch vụ systemd trên Pi** của `adam_spine.py`, chương trình thị giác và `mosquitto`. Repo chỉ có tệp dịch vụ của âm thanh và pi_health. Hãy chạy `systemctl list-units 'adam*' 'audio*' 'mosquitto*'` trên Pi rồi sửa Bảng 5.3 cho khớp.
2. **Công cụ nạp firmware thực tế**: Arduino IDE 2 hay PlatformIO. Nếu chỉ dùng một công cụ thì xóa công cụ còn lại ở Bảng 5.1 và Mục 5.5.5.
3. **Đường mạng vật lý của Tablet** (cắm USB vào laptop, vào Pi, hay qua Wi-Fi): cần thống nhất với sơ đồ khối ở Chương 4. Về logic, Tablet luôn là máy khách WebSocket của ①.
4. **Hình 5.13 Dashboard**: cần chụp màn hình mới khi robot đang chạy.
