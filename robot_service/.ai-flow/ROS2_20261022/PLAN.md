# planning — khung ROS2 và tổng quan ADAM

## Technical Context Brief

- Repo hiện gồm backend Python `AI ADAM/`, audio Pi, Vision MediaPipe/FER, tablet Flutter và công cụ/evidence kiểm thử. SQLite `khoa_co_khi.db` là nguồn tri thức, Chroma là chỉ mục; Qwen/Ollama và client cloud được cấu hình qua môi trường.
- `nháp.svg` thể hiện IMX500, laptop, ROS2 Bridge, SLAM/Nav2, LiDAR/ultrasonic và truyền động. Đây là thiết kế, không chứng minh driver hay tự hành đã hoạt động.
- MQTT audio/vision hiện hữu; WebSocket tablet 8765 và HTTP backend 8008. Mặc định broker trong source khác checkpoint Pi 192.168.1.175. Broker trên laptop là đích kiến trúc, không tự di chuyển broker.
- Hồ sơ cũ `.ai-flow/STATE.json` đang verification152, G01–G12 còn mở. Không sửa trạng thái/hồ sơ cũ. Hồ sơ riêng này chỉ nghiệm thu tài liệu và scaffold.

## Ownership và thứ tự

1. Codex khảo sát sơ đồ, source quan trọng, hồ sơ hiện hành; DeepSeek scout read-only các file được chỉ định, không đọc secrets.
2. DeepSeek viết duy nhất `/tongquanduan.md` sau khi nhận context được kiểm; không có backend runtime track hay executor backend trong task này.
3. Sau DeepSeek bàn giao, Gemini tạo duy nhất `ROS2/**`: README tiếng Việt, hướng dẫn AI, một package `adam_bringup` dùng ament_cmake và launch RViz chỉ quan sát, hợp đồng tích hợp MQTT dự kiến, chỗ lưu map/config được mô tả rõ, một self-check stdlib. Không tạo bridge/driver giả hoặc cấu hình Nav2 đoán thông số robot.
4. Codex kiểm chứng; sửa lỗi trả đúng owner, tuần tự. Gemini thay Antigravity theo chỉ định người dùng; không Flutter track. Không gọi Claude vì người dùng chỉ định ba agent.

## Acceptance criteria

Ownership amendment repair1: Gemini đã bàn giao 10 file và dừng ghi. DeepSeek đã sửa tổng quan; Codex giao lại toàn bộ `ROS2/**` cho DeepSeek xử lý các lỗi review còn lại để tập trung lượt sửa/test. Gemini giữ vai trò đóng góp thiết kế/scaffold, không còn writer đang chạy. Không mở rộng phạm vi hoặc có runtime track.

Sau DeepSeek repair bàn giao, Codex sở hữu cleanup câu chữ cuối trong `ROS2/readme.md` và `ROS2/AGENTS.md` (khái niệm node/service và chuỗi controller); không sửa code ứng dụng.

- Tổng quan phân biệt source hiện có, kết quả kiểm thử có phạm vi và kiến trúc dự kiến; không khẳng định runtime đang chạy nếu chưa kiểm tra trực tiếp.
- Khung ROS2 Jazzy trên Ubuntu 24.04 LTS có package build được theo cấu trúc chuẩn và launch chỉ RViz; lệnh cài/build/test rõ ràng, không vô tình kích hoạt vận tốc.
- README giải thích node/topic/service/action, DDS khác MQTT, SLAM tạo bản đồ và AMCL định vị bản đồ có sẵn, TF map/odom/base_link/sensor; ai sở hữu mỗi TF; LiDAR/encoder/IMU/ultrasonic còn cần xác nhận.
- Backend chỉ gửi mục tiêu có kiểm soát; không LLM trực tiếp cmd_vel. Hợp đồng đề xuất phải có version/id/time/TTL/allowlist/cancel/status, chống lặp và retained command; broker ACL/TLS, watchdog MCU và dừng khẩn độc lập. Không gọi cancel là dừng khẩn.
- Không ghi đè runtime source, env, dữ liệu, cấu hình đang dùng hay hồ sơ cũ. Không giả PASS Ubuntu/Nav2/phần cứng.

## Verification

Windows: `python ROS2/tests/check_scaffold.py`; `git diff --check -- tongquanduan.md ROS2 .ai-flow/ROS2_20261022`; kiểm tra đường dẫn tài liệu và diff theo ownership.

Ubuntu (chưa có trong phiên Windows): `source /opt/ros/jazzy/setup.bash`, `rosdep install --from-paths src --ignore-src -r -y`, `colcon build --symlink-install`, `colcon test`, `colcon test-result --verbose`, `source install/setup.bash`, `ros2 launch adam_bringup inspect.launch.py`. Không coi kiểm tra cú pháp Windows là build ROS2.

## Rủi ro / ngoài phạm vi

Chưa biết chassis, driver MCU, encoder, loại LiDAR, extrinsics, footprint, giới hạn vận tốc hoặc topology Ubuntu/Pi. Chỉ khung quan sát; chưa điều hướng. Tách venv AI khỏi Python hệ thống ROS2; ưu tiên tài nguyên tự hành hơn LLM và đo tải trước vận hành. Không dừng/khởi động runtime hoặc truy cập thiết bị trong task này.
