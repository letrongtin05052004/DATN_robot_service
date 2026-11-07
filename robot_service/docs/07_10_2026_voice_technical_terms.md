# Sửa thuật ngữ giọng nói AI, AIoT, ESP32, STM32 — 07/10/2026

## Lỗi và phạm vi

- Lúc 15:18:33, `log/voice_listener.log:29343` ghi câu hỏi AIoT thành `hay iot.com điện tử ứng dụng trong ngành nghề nào`; scope từ chối. Lúc 15:19:40 ghi `aot trong cơ điện tử`.
- `clean_voice_input` chưa chuẩn hóa các biến thể này; taxonomy cơ điện tử thiếu alias AIoT/ESP32/STM32.

## Sửa

- `AI ADAM/src/assistant.py`: chỉ chuẩn hóa biến thể rõ của AI, AIoT, ESP32, STM32; giữ đại từ `ai`, IoT thông thường, URL và PLC. Chạy hai lần không đổi kết quả.
- `AI ADAM/src/scope_taxonomy.py`: thêm alias chuyên ngành trong cơ điện tử; giữ chính sách chặn chủ đề ngoài phạm vi và prompt injection.
- `AI ADAM/tests/test_voice_technical_terms.py`: test log lỗi, cách đọc, phân loại scope/ngôn ngữ, idempotence và trường hợp không được sửa.

## Kiểm chứng

- Ma trận liên quan: 320 passed, 2 skipped, 3 subtests passed.
- Toàn backend: 578 passed, 2 skipped, 47 subtests passed; `git diff --check` sạch.
- Chưa chạy thử microphone/loa/Pi; không bật tiến trình ngoài Mosquitto theo yêu cầu trước. Google STT vẫn có thể nghe sai âm chưa có trong danh sách; nếu tái diễn, thu transcript mới để thêm rule hẹp thay vì biến mọi IoT thành AIoT.
