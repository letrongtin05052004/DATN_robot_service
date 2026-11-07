CHANGES_REQUIRED

# Kiểm kê và khôi phục DATN trên Ubuntu — 26/10/2026

Mốc kiểm kê: 23:42, Asia/Ho_Chi_Minh. **Chưa hoàn tất toàn bộ setup.** pkexec đã xác thực quản trị thành công; gói native và JDK 17 đã cài bằng apt. Vision và ROS2 đã hoàn tất; Android SDK/APK còn đang hoàn thiện. Máy khởi động lại lúc 23:33; đã phục hồi gói apt bị ngắt bằng systemd root job sau xác thực pkexec lần mới. Báo cáo này tách khỏi nghiệm thu robot và không đổi STATE/PLAN/REVIEW cũ.

## Context và phân công

- Đã đọc bàn giao Ubuntu, tổng quan, AGENTS, STATE, phần hiện hành của PLAN/REVIEW/HANDOFF và kế hoạch ROS2. Kiểm kê 690 file source/tài liệu; parse toàn bộ Python trong kiểm kê không có SyntaxError. Manifest và SHA256 nằm ở `artifacts/ubuntu_setup_20261026/source_inventory.json`.
- Laptop chạy backend Python, MQTT bridge, WebSocket 8765, HTTP 8008, SQLite/FTS/Chroma và Ollama. Pi đảm nhiệm âm thanh/camera; Flutter tablet nối WebSocket. ROS2 hiện chỉ có scaffold RViz.
- Codex thực thi cài đặt, launcher và kiểm chứng. Gemini nhận track Audio/Vision nhưng runtime subagent trả `unsupported call: functions`, nên không thực thi shell được. Codex nhận lại execution; Gemini phản biện dependency và kết quả được cung cấp. Không coi kế hoạch của Gemini là bằng chứng cài thành công.
- Git rootless 2.43.0 đọc được lịch sử: `5ffc557` và `46ef5ea`; repo chỉ có hai commit. Workspace có rất nhiều thay đổi/xóa file từ trước. Đã lưu danh sách ban đầu; không reset/clean/checkout diện rộng.

## Kết quả thực tế

| Thành phần | Kết quả tại mốc kiểm kê | Bằng chứng / giới hạn |
| --- | --- | --- |
| Ubuntu | 24.04.5 LTS, Python 3.12.3 | Venv AI tách Python hệ thống/ROS |
| GPU | RTX 3050 Laptop, 4096 MiB, driver 580.178.04 | `nvidia-smi` thành công |
| Backend `.venv` | Cài requirements gốc và pytest, pytest-subtests, websockets, gTTS | Import dependency và `uv pip check` PASS |
| Backend tests | **2087 PASS, 4 skip, 132 subtest PASS** | Lượt cuối sau resolve dependency: 92.64s, chạy trên SQLite snapshot riêng |
| Audio `.venv` | Requirements được đáp ứng, PyAudio 0.2.13 / PortAudio 19.6.0 import PASS | PyAudio lấy từ gói nhị phân Ubuntu, private RPATH; không cần biên dịch C |
| Audio tests | **124 PASS, 6 subtest PASS** | `audio_pytest.xml`; chưa xác minh micro/loa Pi |
| MQTT | Mosquitto system service enabled/active; user broker đã dừng | Pub/sub QoS 1 kiểm lại PASS sau chuyển dịch vụ; chỉ localhost |
| FFmpeg | 6.1.1, xử lý sine thử PASS | Không phát tiếng ra loa |
| SQLite CLI / camera tools | sqlite3 3.45.1, v4l2-ctl 1.26.1 | Camera laptop `/dev/video0`, `/dev/video1`; không phải IMX500 trên Pi |
| Launcher Linux | `start_backend.sh` và self-check PASS | Kiểm cwd, env, arguments có khoảng trắng, từ chối port đang dùng |
| ROS2 Jazzy | Desktop/dev tools/RViz2 cài apt hoàn tất; dpkg không còn gói dở | colcon build/test PASS; 1 test / 0 lỗi, scaffold và launch arguments PASS; DDS pub/sub thật trên local domain 203 PASS |
| Vision | **18 test PASS**, dependency check 73 packages PASS | OpenCV/NumPy, MediaPipe, PyTorch CPU và FER model load PASS; nạp lại sau reboot PASS |
| Flutter | SDK 3.35.7 / Dart 3.9.2 đã cài, archive SHA256 đúng | `pub get` PASS; `analyze`: No issues found; **230 test PASS** |
| Ollama | Runtime CPU/GPU chính thức, qwen2.5:3b và mxbai-embed-large đã cài | Qwen inference và embedding 1024 chiều PASS; GPU CUDA được runner nhận |
| Chroma | **105 tài liệu**, rebuild và kiểm lại PASS lúc 21:35 | Dùng SQLite snapshot; hash DB chính giữ a802... |
| Pi | Hai endpoint lịch sử không truy cập được | `.121` và `.175`, TCP 22/1883 đều timeout; không suy thiết bị đã tắt |

Các file test XML/log/freeze nằm trong `.ai-flow/artifacts/ubuntu_setup_20261026/`, được Git ignore. Gói native rootless nằm ở `~/.local/share/adam-system`; wrapper ở `~/.local/bin`. Đây là lớp rootless tạo trước khi có quyền root; hiện các gói native cần thiết cũng đã cài bằng apt vào hệ thống. Wrapper FFmpeg/curl/sqlite ưu tiên `/usr/bin` nếu sau này đã cài gói hệ thống.

Backend cần resolve chung requirements và dependency kiểm thử. Cài gTTS riêng từng lượt từng gây xung đột Click với huggingface-hub mới; đã resolve lại cùng lúc, chọn huggingface-hub 1.16.1 và `uv pip check` PASS. Freeze cuối lưu trong artifacts. Lệnh tái lập dependency:

```bash
cd /home/tinle/DATN/robot_service
uv pip install --python 'AI ADAM/.venv/bin/python' -r 'AI ADAM/requirements.txt' pytest pytest-subtests websockets gTTS
```

## SQLite: thay đổi phát hiện và giới hạn chứng cứ

- SHA256 lúc nhận: `b93fae4a26cb7395e28e1c4a50836484f53084a0ed3d8543959248338819d8df`.
- Sau lần full test đầu, SHA256 thành `a8021c253f41a9b37c2d56a921e0a57c45c250177d4e604fa03773fd7969d278`, mtime 20:50:40. Source retrieval gọi `ensure_schema(refresh_search=True)`, có bước chuẩn hóa/link dữ liệu và rebuild FTS; đây là đường ghi DB cần lưu ý khi chạy test mặc định.
- `PRAGMA integrity_check` vẫn `ok`; số bản ghi từng bảng không đổi: phòng 15, nhân sự 86, ngành 4, bộ môn 7, liên kết nhân sự/ngành 123, domains 3, topics 19, blocked topics 9, web document 1, version 1, chunks 7; các bảng workflow rỗng vẫn rỗng.
- Không có snapshot byte trước test để so sánh toàn bộ giá trị; **không khẳng định DB nguyên vẹn từng byte hoặc mọi giá trị không đổi**. Các Git blob cùng kích thước cũng không khớp hash ban đầu.
- Đã tạo `knowledge_after_tests.db` và `backend_test_snapshot.db` trong artifacts, bản sao đầu đặt quyền 0600. Lần full test thứ hai dùng `SQLITE_DB_PATH` trỏ snapshot; PASS và hash DB chính không đổi.
- Tác vụ rebuild Chroma dùng snapshot riêng để schema/FTS không ghi thêm vào DB chính; `data/db_hash.txt` sẽ cập nhật như dữ liệu chỉ mục dẫn xuất sau khi build thành công.

## File thêm/khôi phục và cấu hình

- `start_backend.sh`: chạy foreground trong `AI ADAM`, dùng `.venv/bin/python`, kiểm port 8008/8765. `.env` do `src.config` nạp, ưu tiên biến shell. Giữ nguyên launcher Windows.
- `tools/check_linux_launcher.py`: self-check chạy backend giả trong thư mục tạm, không kích hoạt robot thật.
- `tools/setup_ubuntu_system.sh`: cài gói apt cần thiết; `--ros` thêm nguồn ROS chính thức và Jazzy desktop/dev tools, rồi chạy build/test ROS dưới tài khoản người gọi. Chuyển broker user sang broker hệ thống khi cài apt.
- `tools/complete_ubuntu_user_setup.sh`: track `vision`, `flutter`, `ollama`, `ros`; log và status riêng; lỗi trả `CHANGES_REQUIRED`, không bỏ assertion.
- `Computer_vision_1/constraints-ubuntu-cpu.txt`: giữ requirements gốc; neo torch 2.2.2+cpu / torchvision 0.17.2+cpu, NumPy <2, Pillow 10.2, OpenCV/contrib 4.11 để đáp ứng facenet-pytorch. Chưa gọi bộ này PASS trước import/model smoke.
- Khôi phục file đã thiếu `artifacts/deploy_20261008/communication_live_runner.py` đúng nội dung HEAD để test import được; bổ sung gTTS vào venv. Không khôi phục hàng loạt file khác.
- Tạo `AI ADAM/.env` từ example vì trước đó chưa có, quyền 0600; MQTT=127.0.0.1, local Qwen, cloud DeepSeek disabled. Không ghi key vào tài liệu/log.
- Source ứng dụng, requirements gốc, launcher Windows và STATE/PLAN/REVIEW lịch sử giữ hash ban đầu. SQLite là ngoại lệ đã ghi rõ ở trên.

## Tác vụ chạy thật và cách kiểm tra

Dịch vụ enabled/active: `mosquitto.service` cấp hệ thống và `adam-ollama.service` cấp user. `adam-mosquitto.service` đã disable để tránh chiếm port.

Flutter SDK/analyze/230 test PASS lúc 21:23:01. Ollama inference/embedding/Chroma kiểm lại PASS lúc 21:35:02; log `ollama_recheck.log`. Lượt wrapper cũ từng báo EOF do file thay đổi khi đang chạy; lượt re-run pull bị TLS timeout dù model đã có. Kiểm chứng lại độc lập thành công; helper hiện kiểm model đã có trước khi pull.

Backend thực tế đã khởi động với SQLite snapshot: HTTP `/status` 200, WebSocket nhận welcome đúng và MQTT system broker pub/sub QoS1 PASS. Bằng chứng: `backend_startup.log`, `runtime_smoke.json`. Backend đã dừng sau smoke, không giữ chạy nền. DB chính hash a802... không đổi.

Tác vụ còn chạy: `adam-setup-vision-resume.service`, `adam-setup-android.service`, và root `tools/setup_ubuntu_system.sh --ros` (log `system_setup.log`). Job systemd user không phụ thuộc cửa sổ chat nhưng không bảo đảm sau logout/reboot. Vision download có resume và checksum SHA256, dùng cache wheel qua `--find-links`.

```bash
cat /home/tinle/DATN/robot_service/.ai-flow/artifacts/ubuntu_setup_20261026/*.status
systemctl --user status adam-setup-vision-resume adam-setup-android adam-ollama
systemctl status mosquitto
```

Android: đã cài OpenJDK 17.0.20.1 và command-line tools 12.0, nhận license SDK. `tools/setup_android.sh` đang cài platform 36, build-tools 35.0.0, NDK 27.0.12077973 và platform-tools rồi build APK debug. Các phiên bản lấy từ Flutter SDK/Gradle source thực tế. **Chưa có APK PASS tại mốc này.**

## Quyền quản trị và gói hệ thống

Sau khi người dùng yêu cầu tiếp tục full access, `sudo -n` vẫn cần mật khẩu. Đã dùng pkexec với hộp thoại xác thực hệ thống, xác thực thành công và chạy script dưới root; không nhận/lưu mật khẩu trong chat. Gói hệ thống âm thanh/ảnh/build/MQTT/SQLite và JDK 17 đã cài qua apt. Jazzy đang cài từ nguồn chính thức; sau đó script sẽ rosdep, colcon build/test dưới tài khoản tinle. Không cần người dùng chạy lại lệnh sudo trong khi job này còn hoạt động.

Laptop hiện có IP DHCP `192.168.1.226`. Cần xác nhận IP Pi thật, thiết bị âm thanh INMP441/MAX98375A và camera IMX500. Tablet dùng `ws://192.168.1.226:8765` khi backend đã chạy; MQTT LAN cho Pi cần cấu hình broker/listener/quyền truy cập trước khi đổi endpoint. Không dùng IP cũ như trạng thái live.

STT Google / Edge TTS cần mạng. Azure key/region chỉ cần nếu dùng Azure; DeepSeek API key chỉ cần khi bật cloud. Không bắt buộc cloud key cho tuyến Ollama local.

## Các task robot còn mở

STATE lịch sử vẫn `verification`, iteration 152, REVIEW `CHANGES_REQUIRED`, G01–G12 OPEN. Setup Ubuntu không đóng các gate này:

- G01–G03: thuật ngữ, phát âm, phụ đề canonical và trường hợp phủ định/đại từ.
- G04–G06: đính chính, memory/recall dài, reset và cách ly session.
- G07–G08: so sánh đủ đối tượng, giữ ràng buộc kỹ thuật/số lượng.
- G09: đo đồng bộ tiếng, miệng, phụ đề trên phần cứng.
- G10–G11: matrix hội thoại/kỹ thuật/độ ồn và safety/source guard.
- G12: rollout đúng hash cuối và smoke phần cứng sau khi các gate trước PASS.

ROS2 bridge, SLAM/Nav2, motor driver và thông số chassis/cảm biến chưa triển khai; build scaffold không chứng minh robot tự hành.

## Phục hồi sau gián đoạn và reboot 23:33

- Vision đã hoàn tất lúc 22:00:27: 18 test PASS, FER model load PASS, dependency check 73 packages PASS. Kiểm import/model sau reboot PASS.
- Android từng có file status PASS lúc 22:00:47 dù chưa có APK; không dùng status đó để kết luận. Đã sửa trap INT/TERM trả 130/143 trên helper để không ghi PASS khi bị dừng, đánh dấu CHANGES_REQUIRED rồi tiếp tục cài.
- Root apt bị ngắt lúc unpack ROS. Thêm phục hồi `dpkg --configure -a` / `apt-get --fix-broken install` vào script hệ thống. pkexec xác thực lại và chạy qua systemd root unit `adam-setup-system`; unit hoàn tất thành công lúc 23:39:57. 2784 package trong dpkg, không có package ở trạng thái cài dở.
- ROS Jazzy desktop/dev tools/RViz2 đã cài hoàn tất. `rosdep`, `colcon build`, scaffold check, `colcon test` và launch arguments PASS; 1 test, 0 errors/failures. DDS pub/sub native PASS trên ROS_DOMAIN_ID=203, discovery localhost, không tạo topic điều khiển robot.
- Android: NDK r27 và Gradle 8.12 đã tải/checksum đúng. Sửa thư mục NDK bị lồng và bổ sung metadata local package để sdkmanager nhận bản giải nén. Các archive platform-tools, platform 36 và build-tools 35 đang tải có resume/checksum Google, sau đó cài bằng metadata từ kho Google và kiểm bằng sdkmanager/Flutter/build APK. Chưa có APK tại 23:42.

Cập nhật 23:59: APK chưa có. Gradle báo `Network is unreachable` khi tải Kotlin plugin từ Maven Central. Kiểm tra cùng URL: IPv4 HTTP 200, IPv6 không kết nối được. Script Android đã đặt `-Djava.net.preferIPv4Stack=true` cho JVM và chạy lại bằng `adam-setup-android-ipv4.service`. Chưa coi Android build PASS. Backend hiện dừng sau smoke; chỉ Mosquitto và Ollama chạy nền. Kết nối Pi/tablet và phần cứng chưa nghiệm thu.


Cập nhật 27/10/2026: Android SDK/APK đã build thành công, cài lại tablet với xác nhận người dùng; backend nối MQTT Pi192.168.1.239, vision/mic/loa chạy thực. Chi tiết mới nhất và giới hạn: [LIVE_SETUP_20261027.md](LIVE_SETUP_20261027.md). Không dùng trạng thái APK đang chờ ngày26 để đánh giá hiện tại.
