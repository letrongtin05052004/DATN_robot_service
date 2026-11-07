# TÀI LIỆU BÀN GIAO & KHÔI PHỤC DỰ ÁN TRÊN GITHUB (`DATN_robot_service`)

> **Cập nhật lần cuối:** `07/11/2026`  
> **Repository:** `https://github.com/letrongtin05052004/DATN_robot_service`  
> **Mục đích:** Tài liệu chuẩn hóa dành cho **AI Agent** (Gemini / Antigravity, Claude Code, Codex, DeepSeek, Cursor) và kỹ sư phát triển. Nếu máy tính gặp sự cố, cài lại hệ điều hành hoặc chuyển sang máy mới, chỉ cần `git clone` dự án về và bảo AI đọc file này là AI nắm trọn vẹn kiến trúc, danh sách phần mềm cần cài, các tệp cần tái tạo và công việc đang làm dở.

---

## 1. Prompt Khôi Phục Nhanh Dành Cho AI (Copy & Paste)

Khi vừa kéo repo từ GitHub về một máy mới (hoặc sau khi cài lại máy), hãy gửi nguyên văn câu lệnh sau cho AI:

```text
Hãy đọc toàn bộ file BAN_GIAO_GITHUB.md ở thư mục gốc của dự án trước tiên, sau đó đọc tiếp AGENTS.md, GEMINI.md, robot_service/tongquanduan.md và robot_service/ROS2/outputs/grand_tour_design/claude_final_verdict_223934.md.
Dựa trên BAN_GIAO_GITHUB.md, hãy:
1. Kiểm tra hiện trạng hệ điều hành, Python, ROS 2 Jazzy, Gazebo Harmonic, Ollama, Mosquitto, Flutter và các file .venv / .env trên máy hiện tại.
2. Liệt kê rõ những thành phần nào đã có sẵn và những thành phần nào đang thiếu (do .gitignore loại trừ khi đẩy lên GitHub).
3. Hỏi xác nhận của tôi trước khi tự động cài đặt khôi phục đầy đủ các môi trường còn thiếu theo đúng quy trình trong BAN_GIAO_GITHUB.md (tuyệt đối tách riêng Python .venv của AI khỏi Python hệ thống của ROS 2).
4. Báo cáo trạng thái kiểm thử (pytest, colcon test, ollama list) và sẵn sàng tiếp tục các hạng mục đang mở ở Mục 6.
```

---

## 2. Tổng Quan Dự Án & Kiến Trúc Hệ Thống

Dự án Đồ Án Tốt Nghiệp (**DATN**) phát triển **Robot dịch vụ thông minh ADAM** hoạt động tại hành lang Khoa Cơ Khí – Tầng 3 Nhà X (**IUH X03**), kết hợp 4 trụ cột:
1. **Trung tâm AI & Điều phối hội thoại (`Laptop Ubuntu 24.04 LTS`):**
   - Chạy `robot_backend.py`, quản lý hội thoại tiếng Việt theo cơ chế **Local-first LLM** (`Ollama qwen2.5:3b`, tùy chọn mở rộng sang `DeepSeek` cloud qua router), **Hybrid RAG** kết hợp `SQLite FTS5/BM25` (`khoa_co_khi.db`) + `ChromaDB` (`mxbai-embed-large`) kèm 3 lớp bảo vệ (`ScopeGuard`, `RetrievalGuard`, `OutputGuard`).
   - Giao tiếp với Tablet qua WebSocket (`ws://<host>:8765`) và với Raspberry Pi 5 / ROS 2 qua **MQTT Broker (`Mosquitto`)**.
2. **Tự hành & Tránh vật cản động (`ROS 2 Jazzy + Gazebo Harmonic + Nav2 MPPI`):**
   - Không gian làm việc `robot_service/ROS2/` mô phỏng chính xác hành lang **IUH X03** và điều khiển tự hành bằng **Nav2 + SLAM Toolbox + Custom Corridor Controller / Predictive Critic + Dynamic Speed Guard**.
   - Cầu nối `adam_nav_bridge.py` chuyển đổi lệnh mục tiêu cấp cao từ MQTT (`robot/navigation/goal`, `cancel`) sang Nav2 Action (`ComputePathToPose` / `NavigateToPose`), tuyệt đối **không** để LLM ghi trực tiếp vào `/cmd_vel`.
3. **Thị giác & Âm thanh biên (`Raspberry Pi 5` - `pi5@192.168.1.121`):**
   - **Vision (`Computer_vision_1/`):** Cảm biến thông minh **Sony IMX500 NPU** chạy mạng `MobileNetSSD v2 FPNLite 320x320` ngay trên silicon cảm biến để đóng/mở cổng phân cấp (*Hierarchical Vision Gating*), chỉ đánh thức `MediaPipe FaceLandmarker` + `FER CNN` + `SFace ONNX` trên CPU khi có người đứng đủ gần (giảm ~92% CPU lúc rảnh).
   - **Audio (`Audio_service/`):** Thu âm mic I2S `INMP441` kèm Adaptive VAD gửi lên `robot/audio/input` (QoS 1) và phát giọng nói TTS (`Azure Speech` / `Edge TTS`) qua `robot/audio/output` đồng bộ trạng thái `queued ➔ playing ➔ played/failed` theo `message_id`.
4. **Giao diện khuôn mặt biểu cảm (`Tablet Android / Flutter`):**
   - Ứng dụng `Adam_face_tablet/apptest/` hiển thị **50 trạng thái cảm xúc** (`AdamEmotion`), đồng bộ khẩu hình miệng (lip-sync), phụ đề theo `message_id` và ánh nhìn mắt (gaze tracking) theo người đối diện.

---

## 3. Bản Đồ Cấu Trúc Thư Mục Trên GitHub

```text
DATN/                                      # Root Git Repository (nhánh main)
├── BAN_GIAO_GITHUB.md                     # [FILE NÀY] Cẩm nang khôi phục & bàn giao tổng thể cho AI
├── AGENTS.md / GEMINI.md / CLAUDE.md      # Quy chế điều phối Đa Agent (Gemini, Claude, Codex, DeepSeek)
├── DUAL_AGENT.md / GPT6.md / DEEPSEEK.md  # Hướng dẫn vai trò từng AI Agent
├── scripts/                               # Cầu nối gọi Claude CLI & fallback sang Codex (ask_claude.sh, claude_bridge.py)
├── setup_codex.sh                         # Script dựng cấu hình ~/.codex + 9Router trên Ubuntu
├── ubuntu_codex_9router_setup.md          # Tài liệu chi tiết cài đặt Codex CLI + 9Router
├── .agents/skills/                        # Bộ kỹ năng Superpowers (TDD, debugging, planning, verification...)
│
├── robot_service/                         # Monorepo lõi của Robot ADAM
│   ├── tongquanduan.md                    # Kiến trúc nền tảng & ranh giới an toàn
│   ├── ban_giao_cho_ubuntu.md             # Lịch sử chuyển đổi từ Windows sang Ubuntu
│   ├── start_backend.sh                   # Script khởi chạy Backend chính trên Ubuntu Linux
│   ├── AI ADAM/                           # Backend hội thoại trung tâm, LLM Router, Hybrid RAG, STT/TTS
│   │   ├── robot_backend.py               # Entrypoint chạy server trung tâm (port 8008 & WS 8765)
│   │   ├── requirements.txt               # Thư viện Python cho Backend
│   │   ├── .env.example                   # Mẫu biến môi trường cần copy sang .env
│   │   ├── data/khoa_co_khi.db            # Cơ sở dữ liệu chuẩn SQLite (nguồn gốc để build lại ChromaDB)
│   │   └── src/                           # Toàn bộ logic router, retrieval, guards, session, camera_server
│   │
│   ├── ROS2/                              # Workspace ROS 2 Jazzy (Tự hành, SLAM, Nav2, Gazebo IUH X03)
│   │   ├── install_simulation_deps.sh     # Cài đặt nhanh các gói apt Gazebo Harmonic + Nav2 + SLAM
│   │   ├── src/
│   │   │   ├── adam_bringup/              # Launch files, cấu hình Nav2 MPPI, EKF, bản đồ & thế giới Gazebo
│   │   │   ├── adam_description/          # Mô hình URDF/Xacro & STL meshes cho ROS 2
│   │   │   ├── adam_corridor_controller/  # Bộ điều khiển hành lang & MPPI Predictive Critic (C++)
│   │   │   └── adam_dynamic_obstacles/    # Tác nhân người đi bộ & vật cản động trong mô phỏng
│   │   ├── scripts/                       # adam_nav_bridge.py, dynamic_speed_guard.py, grand_tour_director.py...
│   │   ├── maps/                          # Bản đồ đo đạc & bản đồ SLAM thực tế hành lang IUH X03
│   │   └── outputs/                       # Báo cáo nghiệm thu, hợp đồng tĩnh/động & kết quả Grand Tour
│   │
│   ├── Computer_vision_1/                 # Phân hệ thị giác (IMX500 NPU Gating + MediaPipe + FER + SFace ONNX)
│   ├── Audio_service/                     # Phân hệ âm thanh trên Raspberry Pi 5 (VAD, Mic/Loa, MQTT Audio ACK)
│   ├── Adam_face_tablet/apptest/          # Ứng dụng Flutter hiển thị 50 biểu cảm khuôn mặt trên Tablet
│   ├── tools/                             # Script cài đặt tự động Ubuntu 24.04 (setup_ubuntu_system.sh...)
│   └── docs/                              # Báo cáo kỹ thuật chuyên sâu (IMX500 benchmark, unclipping, emotion...)
│
├── urdf_adam/                             # Hồ sơ thiết kế cơ khí gốc (.stp CAD hoàn chỉnh, LiDAR A1M8, URDF, STL)
├── adam-greeting-all-emotions/            # Demo âm thanh & lời chào 50 cảm xúc của ADAM
├── adam-tone-demo*                        # Các bản thử nghiệm ngữ điệu giọng nói TTS
└── ảnh phòng/                             # Ảnh chụp thực tế không gian hành lang & phòng ốc IUH X03
```

---

## 4. Những Gì Đã Bị `.gitignore` (Cần Tái Tạo Khi Tải Từ GitHub Về)

Để kho GitHub gọn nhẹ (~254 MB thay vì 14 GB) và an toàn bảo mật, file `.gitignore` đã **chủ động loại trừ** các thành phần dưới đây. **AI bắt buộc phải kiểm tra và tạo lại chúng khi khôi phục máy mới:**

| Thành phần bị loại trừ | Lý do không đẩy lên GitHub | Cách khôi phục chuẩn xác |
| :--- | :--- | :--- |
| `robot_service/AI ADAM/.env` | Bảo mật API Key & cấu hình IP nội bộ | Copy từ `robot_service/AI ADAM/.env.example` sang `.env` và điền khóa nếu dùng Cloud/Azure. |
| Khóa trong `setup_codex.sh` | Đã thay bằng `YOUR_9ROUTER_API_KEY` | Điền lại API key nội bộ của 9Router vào `~/.codex/config.toml` sau khi chạy `./setup_codex.sh`. |
| 3 thư mục `.venv/` Python | Nặng >4.5 GB, phụ thuộc nhị phân OS | Tạo mới 3 `.venv` riêng cho `AI ADAM`, `Computer_vision_1`, `Audio_service` (xem Mục 5.3). |
| `AI ADAM/vector_db/` | Chỉ mục dẫn xuất ChromaDB | Sinh lại tự động từ file gốc `AI ADAM/data/khoa_co_khi.db` bằng model `mxbai-embed-large` (xem Mục 5.4). |
| `ROS2/build/`, `install/`, `log/` | Sản phẩm biên dịch C++/CMake | Chạy `colcon build --symlink-install` trong `robot_service/ROS2` (xem Mục 5.2). |
| `apptest/build/`, `.dart_tool/` | Cache biên dịch Flutter (>2.1 GB) | Chạy `flutter pub get` trong `robot_service/Adam_face_tablet/apptest` (xem Mục 5.5). |
| File `*.mcap`, `*.db3`, `*.mp4` | File ghi ROSBag & video thô (>50–166 MB/file) | Không ảnh hưởng code chạy; toàn bộ báo cáo `.md`, `tour_summary.json` và manifest vẫn còn nguyên. |

---

## 5. Quy Trình Cài Đặt Khôi Phục Toàn Bộ Môi Trường (Ubuntu 24.04 LTS)

> **Yêu cầu nền tảng chuẩn:** **Ubuntu 24.04 LTS (Noble Numbat)**, `Python 3.12`, quyền `sudo`, kết nối Internet.  
> **Quy tắc sống còn:** Tuyệt đối **KHÔNG** cài chung thư viện AI (`tensorflow`, `mediapipe`, `langchain`...) vào Python hệ thống của ROS 2 (`/usr/bin/python3`). Luôn dùng `.venv` độc lập cho từng phân hệ Python AI.

### Bước 5.1: Cài đặt gói hệ thống Linux, Mosquitto MQTT & ROS 2 Jazzy Desktop
Dự án đã viết sẵn script tự động chuẩn hóa cho Ubuntu 24.04:
```bash
cd ~/DATN/robot_service
sudo bash tools/setup_ubuntu_system.sh --ros
```
*(Script này tự động cài `build-essential`, `ffmpeg`, `portaudio19-dev`, `alsa-utils`, `libasound2-dev`, `v4l-utils`, `mosquitto`, `sqlite3`, `cmake`, `ninja-build`, `openjdk-17-jdk-headless`, kho apt chính thức của `ros-jazzy-desktop`, `ros-dev-tools` và bật dịch vụ `mosquitto`).*

### Bước 5.2: Cài đặt Gazebo Harmonic, Nav2, SLAM Toolbox & Biên dịch ROS 2
```bash
cd ~/DATN/robot_service/ROS2
bash install_simulation_deps.sh

source /opt/ros/jazzy/setup.bash
rosdep update --rosdistro jazzy
rosdep install --from-paths src --ignore-src --rosdistro jazzy -r -y
colcon build --symlink-install
```
Kiểm tra sau khi build:
```bash
source ~/DATN/robot_service/ROS2/install/setup.bash
python3 tests/check_scaffold.py
colcon test
colcon test-result --verbose
```

### Bước 5.3: Tạo lại 3 Môi trường ảo Python (`.venv`) và file `.env`

1. **Backend trung tâm (`AI ADAM`):**
   ```bash
   cd ~/DATN/robot_service/"AI ADAM"
   python3 -m venv .venv
   .venv/bin/pip install --upgrade pip
   .venv/bin/pip install -r requirements.txt pytest

   # Khởi tạo file cấu hình .env nếu chưa có
   cp -n .env.example .env
   ```
   Kiểm tra các biến trong `AI ADAM/.env`:
   - `LOCAL_LLM_MODEL=qwen2.5:3b`
   - `EMBEDDING_MODEL=mxbai-embed-large`
   - `LLM_ROUTING_MODE=local_first`
   - `MQTT_BROKER_IP=127.0.0.1` *(đổi thành IP máy chạy Broker thực tế nếu kết nối với Pi 5, ví dụ IP Laptop trên mạng LAN hoặc `192.168.1.121` / `192.168.1.175` tùy cấu hình mạng hiện hành)*.
   - Nếu dùng giọng đọc Azure / LLM phụ trợ: bổ sung `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION`, `DEEPSEEK_ENABLED`, `DEEPSEEK_API_KEY`.

2. **Thị giác máy tính trên Ubuntu (`Computer_vision_1`):**
   ```bash
   cd ~/DATN/robot_service/Computer_vision_1
   python3 -m venv .venv
   .venv/bin/pip install --upgrade pip
   # Nếu có constraints-ubuntu-cpu.txt thì dùng kèm để tránh kéo bản CUDA nặng không cần thiết
   if [ -f constraints-ubuntu-cpu.txt ]; then
     .venv/bin/pip install -r requirements.txt -c constraints-ubuntu-cpu.txt --extra-index-url https://download.pytorch.org/whl/cpu pytest pytest-subtests
   else
     .venv/bin/pip install -r requirements.txt pytest
   fi
   ```
   *(Lưu ý: Trên **Raspberry Pi 5**, cần cài thêm gói hệ thống `sudo apt install -y imx500-all python3-picamera2` và tạo venv với `--system-site-packages` để truy cập driver phần cứng `Picamera2` + firmware NPU `/usr/share/imx500-models/imx500_network_ssd_mobilenetv2_fpnlite_320x320_pp.rpk`).*

3. **Dịch vụ âm thanh (`Audio_service`):**
   ```bash
   cd ~/DATN/robot_service/Audio_service
   python3 -m venv .venv
   .venv/bin/pip install --upgrade pip
   .venv/bin/pip install -r requirements.txt pytest
   ```

### Bước 5.4: Cài đặt Ollama, kéo Model Local & Tái tạo Vector DB (`ChromaDB`)
1. Cài đặt Ollama (nếu máy chưa có `ollama`) và kéo đúng 2 model mặc định của dự án:
   ```bash
   ollama pull qwen2.5:3b
   ollama pull mxbai-embed-large
   ollama list
   ```
2. Tái tạo thư mục `AI ADAM/vector_db/` từ dữ liệu gốc `AI ADAM/data/khoa_co_khi.db` *(Lưu ý: Đảm bảo `robot_backend.py` đang TẮT trước khi chạy lệnh này)*:
   ```bash
   cd ~/DATN/robot_service/"AI ADAM"
   .venv/bin/python -c "
   from langchain_ollama import OllamaEmbeddings
   from src import config
   from src.db_manager import build_vector_db, calculate_md5, save_hash
   idx = build_vector_db(config.SQLITE_DB_PATH, OllamaEmbeddings(model=config.EMBEDDING_MODEL))
   save_hash(calculate_md5(config.SQLITE_DB_PATH))
   print('Rebuild ChromaDB thành công, tổng số tài liệu:', idx._collection.count())
   "
   ```
   *(Hoặc dùng script tự động: `bash ~/DATN/robot_service/tools/complete_ubuntu_user_setup.sh ollama`).*

### Bước 5.5: Khôi phục Flutter SDK cho ứng dụng khuôn mặt Tablet (`Adam_face_tablet`)
Dự án tương thích chuẩn với **Flutter Linux `3.35.7` stable**:
```bash
# Tự động tải Flutter 3.35.7 vào ~/.local/share/adam-flutter-3.35.7, chạy pub get & flutter test:
bash ~/DATN/robot_service/tools/complete_ubuntu_user_setup.sh flutter
```
Để xuất file cài đặt APK cho máy tính bảng Android:
```bash
cd ~/DATN/robot_service/Adam_face_tablet/apptest
flutter pub get
flutter build apk --release
```

### Bước 5.6: Khôi phục Công cụ Phối hợp Đa Agent (Tùy chọn cho môi trường Dev)
- **Claude Code CLI (Official):** Chạy `claude auth login` và kiểm tra cầu nối bằng `./scripts/ask_claude.sh --check`.
- **Codex CLI + 9Router:** Chạy `./setup_codex.sh`, sau đó mở `~/.codex/config.toml` thay `YOUR_9ROUTER_API_KEY` bằng khóa 9Router nội bộ thực tế (chi tiết xem tại `ubuntu_codex_9router_setup.md`).

### Bước 5.7: Lệnh Khởi Chạy Nhanh Khi Vận Hành
- **Chạy Backend hội thoại trung tâm:**
  ```bash
  ~/DATN/robot_service/start_backend.sh
  ```
- **Chạy kiểm thử Unit Test toàn dự án Python:**
  ```bash
  ~/DATN/robot_service/"AI ADAM"/.venv/bin/python -m pytest ~/DATN/robot_service/"AI ADAM"/tests -q
  ~/DATN/robot_service/Computer_vision_1/.venv/bin/python -m pytest ~/DATN/robot_service/Computer_vision_1/tests -q
  ~/DATN/robot_service/Audio_service/.venv/bin/python -m pytest ~/DATN/robot_service/Audio_service/tests -q
  ```
- **Chạy cầu nối điều hướng MQTT ⟷ Nav2 (trong môi trường đã source ROS 2):**
  ```bash
  source /opt/ros/jazzy/setup.bash
  source ~/DATN/robot_service/ROS2/install/setup.bash
  python3 ~/DATN/robot_service/ROS2/scripts/adam_nav_bridge.py
  ```

---

## 6. Trạng Thái Tiến Độ Mới Nhất (`07/11/2026`) & Các Việc Cần Làm Tiếp

AI tiếp nhận dự án phải nắm rõ ranh giới giữa những gì **ĐÃ ĐẠT** và những gì **CÒN ĐANG MỞ**:

### 6.1. Các mốc kỹ thuật ĐÃ HOÀN THÀNH
1. **Backend `AI ADAM` & Giao thức Audio/Tablet:** Đã hoàn thiện kiến trúc Local-first (`qwen2.5:3b` + `ChromaDB`/`SQLite FTS5`), 3 tầng Guard chống bịa đặt/rò rỉ dữ liệu, quản lý phiên trong RAM, đồng bộ khẩu hình & phụ đề theo `message_id` qua WebSocket `8765` với 50 cảm xúc trên Tablet.
2. **Tối ưu phần cứng Sony IMX500 NPU trên Raspberry Pi 5 (`02/11/2026`):** Đã triển khai và đo kiểm trực tiếp trên Pi 5 (`192.168.1.121`), giảm tải CPU tiến trình `adam-vision.service` khi không có người gần từ **55.90% xuống còn 4.50%** (`-91.95%`), giữ nguyên độ nhạy khi có người bước vào vùng tương tác (xem chi tiết tại `robot_service/docs/IMX500_HIERARCHICAL_GATING_BENCHMARK.md`).
3. **Tự hành ROS 2 Jazzy & Nghiệm thu Grand Tour trên mô phỏng IUH X03 (`06–07/11/2026`):**
   - Đã xây dựng hoàn chỉnh mô hình hành lang IUH X03, bộ điều khiển hành lang `adam_corridor_controller`, `dynamic_speed_guard.py`, `grand_tour_director.py` và cầu nối `adam_nav_bridge.py`.
   - Phiên nghiệm thu **`grand_tour_acceptance_20261106_223934`** đạt phán quyết **ACCEPT cho kịch bản Grand Tour (3/3 vòng R1, R2, R3 PASS liên tiếp)**: sai số về trạm Home chỉ `7.16 – 9.59 cm` ($\le 10$ cm), khoảng hở tường $\ge 0.129$ m, khoảng hở người $\ge 0.273$ m, quãng lùi = `0 m` (`vx_min = 0.0`), recovery = `0`.

### 6.2. Các công việc ĐANG MỞ cần tiếp tục triển khai
1. **Hoàn tất nghiệm thu Hợp đồng Tổng của phân hệ Tự hành ROS 2** *(chi tiết đọc tại `robot_service/ROS2/outputs/grand_tour_design/claude_final_verdict_223934.md`)*:
   - Ghi nhận phê duyệt khóa cấu hình YAML (`vx_min: 0.0`) và cập nhật sổ ghi minh bạch đầy đủ lịch sử các lần chạy.
   - Chạy lại **hồi quy Suite 4 Case động** (Opposing, Crossing, Following...) và **hồi quy vật cản tĩnh** (bao gồm kịch bản chặn kín hành lang) do YAML `vx_min`, `critic .so` và `dynamic_scenarios.py` mới được cập nhật.
   - Chạy bộ kiểm thử đơn vị C++ (`gtest` tường mỏng, mutation, replay) cho `critic .so` và theo dõi biên an toàn hộp tĩnh (`~0.108–0.113 m`) cũng như hiện tượng đánh lái sau khi xoay (Issue P1).
2. **Ghép nối Liên thông End-to-End & Triển khai Phần cứng Cơ khí Thật:**
   - Kết nối luồng ra lệnh điều hướng bằng giọng nói/giao diện từ `robot_backend.py` qua MQTT tới `adam_nav_bridge.py`.
   - Khi đưa lên khung gầm robot thực tế: hiệu chuẩn odometry bánh xe, IMU/EKF, LiDAR `/scan` vật lý, bộ giám sát MCU watchdog độc lập và mạch dừng khẩn phần cứng (E-Stop) đúng quy tắc an toàn tại `robot_service/ROS2/readme.md`.
3. **Đóng các mục kiểm định tổng thể (`G01–G12` trong `robot_service/.ai-flow/`):** Đo kiểm tải tài nguyên đồng thời (CPU/RAM/GPU/nhiệt độ) khi chạy song song cả 3 khối: ROS 2 Nav2 + Ollama LLM + MQTT/WebSocket Backend.
