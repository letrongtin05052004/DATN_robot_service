# Báo cáo Pi smoke check — Emotion Fusion

Ngày chạy: 2026-10-01  
Phạm vi: read-only connectivity/service check, không deploy/restart.

## Kết quả

- Host lấy từ cấu hình runtime phản hồi TCP SSH/22: PASS.
- Host phản hồi TCP MQTT/1883: PASS.
- SSH key-only `BatchMode` theo convention user trong repo: PASS.
- Nền tảng trả về: Raspberry Pi hostname `pi5`, Linux aarch64.
- `mosquitto`: `active`.
- Hai tên service tham khảo `adam-robot.service` và `audio-service.service`: `inactive`; không có hành động thay đổi nào được thực hiện.

## Giới hạn

- Không deploy source mới, không restart service, không sudo.
- Chưa xác minh UI tablet hoặc 27 emotion trên phần cứng thật; cần một đợt deploy/field acceptance riêng nếu người dùng muốn đưa bản mới vào vận hành.
- Báo cáo không chứa key, mật khẩu hoặc token.
