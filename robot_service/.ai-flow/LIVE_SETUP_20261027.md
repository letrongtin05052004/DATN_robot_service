# Kiểm kê laptop – Pi 5 – tablet, 27/10/2026

Trạng thái: PASS cho kết nối và chạy thử laptop–Pi–tablet; chưa nghiệm thu toàn bộ robot. APK mới đã cài và mở thành công.

## Cấu hình đang dùng

- Laptop Wi-Fi `192.168.1.115`; USB tethering `192.168.42.238`.
- Pi `192.168.1.239`, tài khoản `pi5`, Debian 13.6, Python 3.13.5.
- MQTT dùng broker hiện có trên Pi, port 1883. `.env` backend đã đổi `MQTT_BROKER_IP=192.168.1.239`; bản trước lưu kín trong artifacts.
- Tablet Samsung SM-P585Y, Android 8.1.0, ADB serial `5200488e4fd8b481`, USB peer `192.168.42.129`; WebSocket `ws://192.168.42.238:8765`.

## Đã xác minh

- Laptop: ba venv Python 3.12.3 có 135/10/73 gói tương thích qua `uv pip check --python ...`. Venv dùng uv, không có pip module riêng; không cần pip để vận hành. Kết quả bộ test đầy đủ trước đó xem UBUNTU_SETUP_20261026.md.
- Pi: audio-service và Mosquitto active/enabled, ALSA/PyAudio/PortAudio import thành công. Giữ nguyên gain, routing và Python hệ thống của audio-service đang hoạt động.
- Camera IMX500 mở được bằng Picamera2. Vision venv có system-site-packages để dùng libcamera/Picamera2; MediaPipe, FER/TFLite và camera chạy thực tế. Tracking khoảng 13–17 FPS, CNN khoảng 5–6 FPS.
- Đã thêm `/etc/systemd/system/adam-vision.service`, bật tự khởi động, headless; không sửa mã xử lý thị giác trên Pi.
- Backend persistent user unit `~/.config/systemd/user/adam-backend.service`, phụ thuộc `adam-ollama.service`, enabled; loginctl Linger=yes để chạy cả khi chưa đăng nhập desktop. HTTP chỉ localhost8008; WebSocket port8765.
- SSH dùng key riêng `~/.ssh/adam_pi5_ed25519`, khóa công khai đã thêm vào Pi. Host key ghim trong artifacts/known_hosts; không lưu mật khẩu.
- Đã cài `android-sdk-platform-tools-common` và `ssh-askpass-gnome`; ADB authorized sau khi người dùng xác nhận trên tablet.
- Kiểm tra MQTT thực: nhận 536 packet vision, 1 packet mic (910380 bytes); gửi MP3 thử 0.5 giây, nhận ACK queued/playing/played. Không lưu nội dung mic trong bằng chứng kiểm tra này.
- Chạm app cũ trên tablet gửi `wake_up`; backend tạo lời chào qua Edge TTS (58896 bytes), Pi ACK queued/playing/played; backend gửi WebSocket thành công và kết thúc turn. Đây là bằng chứng đường chạm–backend–TTS–loa–ACK–WS; không thay thế đo đồng bộ miệng/phụ đề bằng quan sát và âm học.
- Pi khoảng 58–60°C, `throttled=0x0`, không có failed system unit tại mốc kiểm tra.
- SQLite hash giữ nguyên so với đầu phiên: `a8021c253f41a9b37c2d56a921e0a57c45c250177d4e604fa03773fd7969d278`. Không khẳng định DB chưa từng bị thay đổi trong phiên setup ngày trước; xem báo cáo cũ.

## APK

- Gradle build debug thành công trên Ubuntu. JVM dùng IPv4 để tránh lỗi Maven IPv6.
- App source khai báo versionCode10, tablet cũ có versionCode23. Đã build bằng `--build-number=24 --build-name=1.0.16` để Android không chặn hạ phiên bản; không sửa pubspec.
- Android chặn cập nhật vì debug signing key Windows khác Ubuntu. APK cũ đã sao lưu `tablet_before_0.apk`.
- Người dùng đã đồng ý gỡ app cũ và cài bản mới, biết dữ liệu riêng có thể bị xóa. Gỡ và cài mới thành công sau package verifier Android; không tắt verifier. Tablet đã chạy `com.example.apptest` versionName1.0.16, versionCode24 và tự nối lại WebSocket từ 192.168.42.129:57927.

- Kiểm tra lại trên APK mới: chạm màn hình gửi wake_up, backend tạo 58896 bytes TTS và tablet nhận Subtitle buffered cùng message_id `adam_msg_1793071232875_3fe3cb`. Pi trả đủ queued/playing/played cho cùng message_id; backend kết thúc turn thành công. Log tablet dùng fallback timing (`hasTimeline=false`), chưa có native word timing trong lượt này.

## Giới hạn còn phải ghi rõ

- Pi vision `pip check` không sạch: metadata gói hệ thống/type stubs thiếu dependency và `nvidia-cusparselt-cu13` không hỗ trợ platform. Vision thực đang chạy được; chưa thay cả môi trường đang hoạt động để tránh ảnh hưởng camera. Không gọi toàn bộ dependency Pi PASS.
- STT nhận được một số câu thực từ mic nhưng có packet nhiễu/không hiểu. Chưa đo chất lượng nghe, wake word hoặc hội thoại dài trong phòng thực.
- Không thử motor; SLAM/Nav2/điều hướng tự hành chưa triển khai/nghiệm thu. Không đổi G01–G12, STATE/PLAN/REVIEW lịch sử.
- IP Pi hiện theo LAN; nếu DHCP đổi cần cập nhật `.env`. USB tethering cần được bật khi vận hành tablet.
- Gemini chỉ rà soát evidence và đề xuất kiểm tra; agent không có shell. Mọi thao tác cài đặt/kiểm chứng thực do Codex thực hiện. Không tính tư vấn như kiểm thử độc lập.

## Bằng chứng và vận hành

Thư mục `.ai-flow/artifacts/live_setup_20261027/`: `apk_build.log`, `apk_build_24.log`, `backend.log`, `live_check.json`, `check_live.py`, `pi_inventory.log`, `tablet_before_0.apk`, `sqlite_sha256.txt`.

Kiểm tra lại không ghi âm ra file: `"AI ADAM/.venv/bin/python" .ai-flow/artifacts/live_setup_20261027/check_live.py` (phát tiếng thử 0.5 giây).

Backend: `systemctl --user status adam-backend adam-ollama`; Pi: `systemctl status adam-vision audio-service mosquitto`.


## Cập nhật sau sửa setup

Đã đổi Pi sang PyTorch CPU và bổ sung Haar cascade, sửa Edge native word timing end-to-end, cập nhật tablet APK25. Kết quả và giới hạn chính xác xem [SETUP_FIX_20261027.md](SETUP_FIX_20261027.md). Các dòng thiếu timing/CUDA ở trên mô tả mốc trước sửa.
