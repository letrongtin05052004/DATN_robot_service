# Bàn giao dự án ADAM từ Windows sang Ubuntu

> **Hướng dẫn sử dụng:** Khi đã chuyển thư mục `robot_service` sang hệ điều hành Ubuntu, bạn có thể yêu cầu AI đọc trực tiếp file `ban_giao_cho_ubuntu.md` này (ví dụ: *"Hãy đọc file `ban_giao_cho_ubuntu.md` và thực hiện theo toàn bộ hướng dẫn bên trong"*), hoặc copy khối Prompt bên dưới gửi cho AI.

---

## Prompt bàn giao cho AI trên Ubuntu

```text
Bạn đang tiếp nhận dự án robot dịch vụ ADAM vừa được chuyển từ máy Windows (D:\robot_service) sang hệ điều hành Ubuntu Linux. Thư mục này đã được lọc sạch các môi trường ảo Windows (.venv/venv cũ, build cache, logs, video nặng) nhưng giữ nguyên 100% mã nguồn, tài liệu (docs/), lịch sử Git (.git) và hồ sơ điều phối tiến độ (.ai-flow, .agents, .cursor).

Hãy thực hiện tuần tự các bước sau (báo cáo bằng tiếng Việt):

### BƯỚC 1: Đọc hiểu ngữ cảnh, kiến trúc và tiến độ đang dang dở
Hãy đọc các file sau trước khi thao tác:
1. `tongquanduan.md` (Entrypoint kiến trúc tổng quan ngày 22/10/2026: phân tách rõ SOURCE, DESIGN, EVIDENCE và NOT VERIFIED).
2. `AGENTS.md` (Quy tắc phối hợp giữa Codex, DeepSeek và Antigravity).
3. `.ai-flow/STATE.json`, `.ai-flow/REVIEW.md`, `.ai-flow/PLAN.md`, `.ai-flow/HANDOFF_20261019.md` và `.ai-flow/ROS2_20261022/PLAN.md` để nắm trạng thái hiện tại (đang ở phase `verification` iteration 152, các mục G01–G12 đang OPEN, và hiện trạng khung ROS2 Jazzy `adam_bringup`).
4. Kiểm tra `git status` và `git log --oneline -n 5` để xác nhận lịch sử Git. Không thực hiện thao tác Git có tính phá hủy.

### BƯỚC 2: Kiểm tra hệ điều hành Ubuntu và cài đặt gói hệ thống cần thiết
1. Kiểm tra phiên bản Ubuntu (`lsb_release -a`), Python hệ thống (`python3 --version`), khả năng kết nối mạng, trạng thái Ollama (`ollama list`), MQTT Broker (`mosquitto`), ROS2 (`ros2` / `/opt/ros/jazzy`) và Flutter (nếu có).
2. Cài đặt các gói thư viện hệ thống Linux cần thiết cho âm thanh, xử lý ảnh và mạng (nếu chưa có):
   - `python3-venv`, `python3-pip`, `python3-dev`, `build-essential`
   - `ffmpeg`, `portaudio19-dev`, `alsa-utils`, `libasound2-dev`
   - `libgl1`, `libglib2.0-0`, `v4l-utils`
   - `mosquitto`, `mosquitto-clients`, `sqlite3`

### BƯỚC 3: Tái thiết lập môi trường ảo Python (.venv) chuẩn Ubuntu (tách biệt với Python ROS2)
Lưu ý quan trọng từ `tongquanduan.md`: Phải tách `.venv` của AI khỏi Python hệ thống của ROS2 để tránh xung đột interpreter/package.
1. **Backend chính (`AI ADAM/`):**
   - Tạo môi trường ảo mới tại `AI ADAM/.venv` (`python3 -m venv "AI ADAM/.venv"`).
   - Cài đặt đầy đủ thư viện từ `AI ADAM/requirements.txt` (và bổ sung `pytest` để chạy test).
   - Nếu chưa có `AI ADAM/.env`, hãy copy từ `AI ADAM/.env.example` và cấu hình phù hợp với môi trường Ubuntu hiện tại.
   - Kiểm tra CSDL `AI ADAM/data/khoa_co_khi.db` và tái tạo chỉ mục ChromaDB (`AI ADAM/vector_db`) từ dữ liệu SQLite khi cần.
2. **Thị giác máy tính (`Computer_vision_1/`):**
   - Tạo `Computer_vision_1/.venv` và cài đặt từ `Computer_vision_1/requirements.txt` (lưu ý tương thích Linux cho OpenCV, MediaPipe, ONNX/TFLite/FER).
3. **Dịch vụ âm thanh (`Audio_service/`):**
   - Tạo `Audio_service/.venv` và cài đặt từ `Audio_service/requirements.txt`.

### BƯỚC 4: Tạo script khởi chạy cho Ubuntu (thay thế launcher Windows)
- Hiện tại `start_backend.ps1` và `start_backend_runner.bat` đang dùng `Win32_Process` và đường dẫn `.venv\Scripts\python.exe` của Windows nên không chạy được trên Linux.
- Hãy viết thêm script khởi chạy chuẩn Linux (ví dụ `start_backend.sh`, cấp quyền `chmod +x`) tương đương chức năng kiểm tra port `8008`/`8765`, nạp biến môi trường (`MQTT_BROKER_IP`) và chạy `AI ADAM/.venv/bin/python "AI ADAM/robot_backend.py"`, đồng thời giữ nguyên 2 file `.ps1`/`.bat` cũ để không làm bẩn lịch sử Git.

### BƯỚC 5: Kiểm tra Ollama, ROS2 và chạy bộ test xác nhận môi trường
1. Kiểm tra Ollama local có sẵn model mặc định `qwen2.5:3b` và embedding `mxbai-embed-large` theo `AI ADAM/src/config.py` chưa; nếu thiếu hãy hướng dẫn hoặc kéo về (`ollama pull`).
2. Nếu máy đã cài ROS2 Jazzy, kiểm tra scaffold `ROS2/src/adam_bringup` theo hướng dẫn tại `ROS2/readme.md` và chạy `python3 ROS2/tests/check_scaffold.py`.
3. Chạy kiểm thử đơn vị (pytest) trên môi trường Ubuntu mới cài cho:
   - `AI ADAM/tests`
   - `Audio_service/tests`
   - `Computer_vision_1/tests`
4. Cuối cùng, tổng hợp báo cáo cho tôi:
   - Những môi trường/dịch vụ nào đã cài đặt và PASS trên Ubuntu.
   - Những điểm nào cần cấu hình cứng/IP thực tế (như IP của Raspberry Pi 5, MQTT Broker, API key nếu dùng DeepSeek/Azure).
   - Tóm tắt các task đang mở trong `.ai-flow/` để tôi chọn hướng làm tiếp.
```
