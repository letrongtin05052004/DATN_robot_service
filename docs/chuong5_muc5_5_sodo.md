# 5.5 CHƯƠNG TRÌNH ĐIỀU KHIỂN

Mục này hiện thực hóa các giải thuật ở Mục 4.4 thành chương trình chạy trên bốn thiết bị của robot. Thay vì diễn giải dài dòng bằng văn bản, kiến trúc phần mềm của toàn hệ thống và từng phân hệ ① ② ③ ④ được trình bày trực quan bằng sơ đồ kèm các bảng thông số cốt lõi.

---

## 5.5.1 Tổng quan kiến trúc phần mềm và nền tảng lập trình

Phần mềm được tách thành bốn phân hệ độc lập chạy trên bốn thiết bị, giao tiếp qua bốn kênh chuẩn hóa (UART, TCP, MQTT, WebSocket) như Hình 5.9 và Bảng 5.1. Raspberry Pi 5 (②) giữ vai trò điểm trung chuyển dữ liệu (chứa MQTT broker :1883, máy chủ TCP :9090 và nối trực tiếp UART với ESP32), nên khi Laptop (①) mất kết nối thì ② và ④ vẫn tự dừng an toàn.

**[Chèn Hình 5.9. Sơ đồ kiến trúc phần mềm và truyền thông tổng thể]** *(file `docs/so_do_kien_truc_phan_mem.drawio`)*

```mermaid
flowchart LR
  subgraph P1["① LAPTOP · Ubuntu 24.04 · ROS 2 Jazzy"]
    direction TB
    AI["robot_backend.py<br/>Hội thoại · RAG · LLM · TTS"]
    NAVB["adam_nav_bridge.py<br/>MQTT ⇄ Nav2"]
    NAV2["Nav2 · AMCL · SmacPlanner2D<br/>Regulated Pure Pursuit"]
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

**Bảng 5.1. Tổng quan nền tảng lập trình và giao tiếp của bốn phân hệ**

| Phân hệ | Phần cứng / HĐH | Ngôn ngữ & công cụ | Nền tảng / Thư viện chính | Kênh giao tiếp & cơ chế tin cậy |
|---|---|---|---|---|
| **① Điều phối & giám sát** | Laptop (RTX 3050) / Ubuntu 24.04 | Python 3.12 · VS Code, `colcon`, RViz2 | ROS 2 Jazzy (Nav2, SLAM Toolbox), Ollama (`qwen2.5:3b`), SQLite FTS5 + ChromaDB, `edge-tts`, FastAPI | MQTT client, TCP :9090, WebSocket :8765, HTTP :8080 · 4 dịch vụ `systemd` (`adam-*`) + Dashboard |
| **② Bộ điều khiển trung tâm** | Raspberry Pi 5 / Raspberry Pi OS | Python 3 · VS Code Remote-SSH | Picamera2 + IMX500, MediaPipe, OpenCV, ALSA (I²S), `pyserial`, `rplidar`, Mosquitto | **MQTT broker :1883** (QoS 1), TCP :9090 (watchdog 150/350 ms), UART 230 400 bps · `systemd` |
| **③ Giao diện người dùng** | Samsung Galaxy Tab A6 / Android | Dart · Flutter SDK (≥ 3.9), VS Code | Flutter `CustomPainter`, `web_socket_channel` | WebSocket client tới ① (:8765), tự kết nối lại sau **2 s** |
| **④ Vi điều khiển** | ESP32 DevKit / FreeRTOS (Arduino) | C/C++ · Arduino IDE 2 / PlatformIO | `esp_timer`, LEDC (PWM), Wire (I²C), ngắt GPIO | UART 230 400 bps: `VEL + CRC16` (watchdog 150/480 ms) ⇄ `$T` **50 Hz**, `$B` **1 Hz** |

---

## 5.5.2 Phân hệ ①: Hệ thống điều phối và giám sát trung tâm (Laptop)

Phân hệ ① gồm ba nhánh chạy song song (Hội thoại AI, Tự hành ROS 2 Jazzy và Giám sát – Quản trị), tương ứng các chương trình con C1–C3 (Mục 4.4.3). Trên robot thật không dùng `ros2_control` (`use_ros2_control:=false`) mà nối trực tiếp qua hai cầu nối Python `adam_spine_bridge.py` ($r = 0,0507\text{ m}, b = 0,399\text{ m}$) và `adam_nav_bridge.py`. Cấu trúc chương trình thể hiện ở Hình 5.10 và các tham số Nav2 cốt lõi ở Bảng 5.2.

**[Chèn Hình 5.10. Sơ đồ cấu trúc chương trình phân hệ ① trên Laptop]** *(Tab 1, `docs/so_do_chuong_trinh_4_phan_he.drawio`)*

```mermaid
flowchart TB
  subgraph AI["A. Hội thoại AI (robot_backend.py)"]
    direction TB
    A1["Quản lý phiên & MQTT client<br/>(nhận WAV, nhận diện, ACK)"] --> A2["Nhận dạng tiếng nói (STT)<br/>SpeechRecognition / Azure"]
    A2 --> A3["Hỏi đáp RAG + LLM<br/>SQLite FTS5 + ChromaDB<br/>Ollama qwen2.5:3b (ngưỡng 0,20)"]
    A3 --> A4["Tổng hợp giọng nói (TTS)<br/>edge-tts + mốc thời gian từ"]
    A4 --> A5["Máy chủ WebSocket :8765<br/>(gửi ③ Tablet biểu cảm / phụ đề)"]
  end
  subgraph NAV["B. Tự hành ROS 2 Jazzy (ROS2/)"]
    direction TB
    B1["adam_nav_bridge.py<br/>(MQTT goal/cancel ⇄ Nav2)"] --> B2["Định vị AMCL + Bản đồ X3<br/>(600–2500 hạt, 15 điểm đến)"]
    B2 --> B3["Lập & Bám đường Nav2<br/>SmacPlanner2D + Regulated Pure Pursuit<br/>(v_max = 0,58 m/s)"]
    B3 --> B4["Làm mượt & Giám sát va chạm<br/>(dừng 0,40 m · giảm tốc 0,70 m)"]
    B4 --> B5["adam_spine_bridge.py<br/>(TCP :9090 ⇄ /scan, /odom, /cmd_vel)"]
  end
  subgraph MON["C. Giám sát & Quản trị"]
    direction TB
    C1["Dashboard CDT14<br/>FastAPI + uvicorn :8080<br/>(bản đồ, pin, AUTO/MANUAL)"] <--> C2["Kiểm soát độ tươi & E-stop<br/>(khóa lệnh quá hạn, WD 300 ms)"]
    C2 <--> C3["Supervisor tự phục hồi<br/>(adam-supervisor: xóa costmap,<br/>làm mới định vị)"]
  end
  A1 <-->|"MQTT mục tiêu / trạng thái"| B1
  B1 <-->|"trạng thái Nav2 / lệnh"| C1
```

**Bảng 5.2. Tham số cấu hình cốt lõi của ngăn xếp điều hướng Nav2 trên robot thật**

| Khối Nav2 | Thuật toán / Plugin | Tham số chính |
|---|---|---|
| Định vị | `AMCL` (vi sai, 360 tia) | 600–2500 hạt; cập nhật 0,03 m / 0,03 rad |
| Bản đồ chi phí | Cục bộ (4 × 4 m, 5 Hz) & Toàn cục + Keepout | Bán kính thân 0,255 m; giãn nở cục bộ 0,55 m ($k=4,0$), toàn cục 1,15 m ($k=4,5$) |
| Lập & bám đường | `SmacPlanner2D` + `RegulatedPurePursuit` (10 Hz) | $v_{\max} = \mathbf{0,58\text{ m/s}}$, $\omega_{\max} = 1,80\text{ rad/s}$; nhìn trước 0,40–0,85 m; gia tốc 0,90 / 1,35 m/s² |
| Đích & va chạm | Kiểm tra đích + `CollisionMonitor` | Sai số đích **0,06 m**; vùng dừng **0,40 m**, vùng giảm tốc **0,70 m** (còn 75 %) |

**[Chèn Hình 5.11. Bản đồ tầng 3 tòa X kèm 15 điểm đến]** *(giữ Hình 5.16 cũ)*
**[Chèn Hình 5.12. Giao diện Dashboard giám sát và quản trị CDT14]** *(chụp màn hình mới)*

---

## 5.5.3 Phân hệ ②: Bộ điều khiển trung tâm (Raspberry Pi 5)

Phân hệ ② chạy bốn tiến trình Python song song dưới dạng dịch vụ `systemd` cùng Mosquitto broker :1883, hiện thực hóa các chương trình con C4–C6 (Mục 4.4.4). Toàn bộ luồng xử lý từ cảm biến/loa/UART tới Laptop được mô tả trực quan trên Hình 5.13.

**[Chèn Hình 5.13. Sơ đồ cấu trúc chương trình phân hệ ② trên Raspberry Pi 5]** *(Tab 2, `docs/so_do_chuong_trinh_4_phan_he.drawio`)*

```mermaid
flowchart LR
  CAM["Camera IMX500<br/>(SSD MobileNetV2 320×320)"] --> VIS["Computer_vision_1<br/>Cổng ≥0,55; ≥6% → MediaPipe,<br/>danh tính, 7 cảm xúc, hướng nhìn"]
  MIC["Micro INMP441 &<br/>Loa MAX98357A (I²S)"] <--> AUD["Audio_service<br/>VAD 16 kHz · Hàng đợi phát + ACK<br/>Bán song công (khóa mic, mở sau 0,10 s)"]
  LID["RPLIDAR A1M8<br/>(USB · 360 tia 1°)"] --> SPI["adam_spine.py (thuần Python)<br/>Quét LiDAR · Odometry (enc + gz)<br/>An toàn (<0,20 m; mất >0,5 s; WD 150/350 ms)"]
  ESP["④ ESP32<br/>(UART 230 400 bps)"] <-->|"$T 50Hz / $B ⇄ VEL"| SPI
  HL["pi_health & self_healing<br/>CPU/nhiệt độ (2 s) · khôi phục USB"]

  MQ[("Mosquitto<br/>MQTT Broker :1883")]
  TCP["TCP Server :9090<br/>(SCAN2, ODOM ⇄ CMD)"]
  LAP["① Laptop<br/>(Wi-Fi)"]

  VIS --> MQ
  AUD <--> MQ
  HL --> MQ
  SPI <--> TCP
  MQ <-->|"MQTT"| LAP
  TCP <-->|"TCP"| LAP
```

---

## 5.5.4 Phân hệ ③: Giao diện người dùng (Tablet)

Ứng dụng Flutter trên Tablet hiện thực hóa chương trình con C7 (Mục 4.4.5): vẽ khuôn mặt tham số hóa bằng `CustomPainter`, đồng bộ phụ đề/khẩu hình qua WebSocket :8765 và phản hồi hai thao tác chạm (`wake_up`, `stop_speaking`) như Hình 5.14 và Hình 5.15.

**[Chèn Hình 5.14. Sơ đồ luồng xử lý ứng dụng Flutter trên Tablet]** *(Tab 3, `docs/so_do_chuong_trinh_4_phan_he.drawio`)*

```mermaid
flowchart LR
  LAP["① Laptop<br/>WebSocket :8765"] <-->|"WS"| WS["RobotSocketService<br/>Tự kết nối lại sau 2 s<br/>Phân loại gói JSON"]
  WS --> FACE["CustomPainter (lib/adam)<br/>Vẽ mặt tham số hóa · nội suy biểu cảm<br/>Tự chớp mắt / liếc mắt khi rảnh"]
  WS --> SUB["Đồng bộ phụ đề & khẩu hình<br/>Theo mốc thời gian từng từ<br/>Hiển thị trạng thái & pin"]
  FACE --> USR["Người dùng"]
  SUB --> USR
  USR -->|"chạm"| TCH["Thao tác chạm (adam_screen.dart)<br/>Đang nói → stop_speaking<br/>Đang rảnh → wake_up"]
  TCH -->|"gửi lệnh"| WS
```
**[Chèn Hình 5.15. Giao diện hiển thị khuôn mặt robot trên máy tính bảng]** *(giữ Hình 5.21 cũ)*

---

## 5.5.5 Phân hệ ④: Vi điều khiển và truyền động (ESP32)

Firmware C/C++ trên FreeRTOS hiện thực hóa chương trình con C8 (Mục 4.4.6): đọc encoder bằng ngắt GPIO (không dùng PCNT), điều khiển vòng kín **PI + bù thuận (FF)** chu kỳ 20 ms theo hai dải hệ số (Bảng 5.3), bảo vệ bằng CRC16-CCITT và watchdog 150/480 ms, đồng thời gửi `$T` (kèm $g_z$ từ MPU6050) ở 50 Hz và `$B` (pin 6S) ở 1 Hz như Hình 5.16.

**[Chèn Hình 5.16. Sơ đồ kiến trúc firmware điều khiển trên ESP32]** *(Tab 4, `docs/so_do_chuong_trinh_4_phan_he.drawio`)*

```mermaid
flowchart LR
  PI["② Raspberry Pi 5<br/>UART 230 400 bps"] -->|"VEL"| CRC["nav_protocol.h<br/>Giải mã VEL + CRC16<br/>Xử lý ký tự E-stop"]
  CRC --> WD["dual_v2_core.h<br/>Watchdog 150 ms (dừng mềm)<br/>480 ms (ngắt driver · timer 10 ms)"]
  WD --> CTRL["PI + FF + chống bão hòa (20 ms)<br/>Gia tốc 320 · độ giật 1500<br/>LEDC PWM (max 470, bước 27)"]
  CTRL -->|"PWM/DIR"| DRV["Bộ dẫn động &<br/>Động cơ 1, 2"]
  DRV --> ENC["Encoder 1, 2<br/>Ngắt GPIO (16 trạng thái)"]
  ENC -->|"ω đo"| CTRL
  ENC -->|"counts, rpm"| TX["Đóng gói $T (50 Hz) & $B (1 Hz)<br/>+ mã CRC16-CCITT"]
  IMU["MPU6050 (I²C 100 Hz)<br/>Hiệu chuẩn lệch 0 → xuất gz"] -->|"gz"| TX
  BAT["Đo điện áp pin (chia áp 11×)<br/>6S Li-ion 19,8–24,2 V"] -->|"pin"| TX
  TX -->|"$T / $B"| PI
```

**Bảng 5.3. Hệ số bộ điều khiển PI + FF trên ESP32**

| Dải / Bánh | $K_p$ | $K_i$ | $K_{aw}$ | Hệ số FF $a$ (PWM/vòng/phút) | Bù ma sát $c_0$ (PWM) |
|---|---|---|---|---|---|
| Thấp – Bánh 1 | 3,24 | 1,20 | 0,50 | 3,1300 | 45,90 |
| Thấp – Bánh 2 | 3,33 | 0,40 | 0,50 | 3,2473 | 58,15 |
| Cao – Bánh 1 | 4,35 | 1,20 | 0,80 | 3,0300 | 46,00 |
| Cao – Bánh 2 | 4,44 | 0,40 | 0,80 | 3,2473 | 58,15 |

*(Ghi chú: Firmware dùng kích thước thiết kế $D = 0,100\text{ m}, B = 0,400\text{ m}$ cho chế độ chạy thử; khi vận hành ESP32 nhận thẳng `rad/s`, còn quy đổi động học dùng giá trị hiệu chuẩn $r = 0,0507\text{ m}, b = 0,399\text{ m}$ ở ① và ②.)*
