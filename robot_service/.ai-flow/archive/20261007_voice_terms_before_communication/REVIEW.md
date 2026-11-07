CHANGES_REQUIRED

# Verification thực tế — thuật ngữ giọng nói 07/10/2026

- Logic transcript: `AI ADAM> venv/Scripts/python.exe -m pytest tests/test_voice_technical_terms.py tests/test_plc_voice_terms.py tests/test_scope_routing.py -q`: 120 passed, 3 subtests passed. Rule 15:18:33 và scope đúng với chuỗi giả định.
- Thử thật qua loa và `boosted_mic` Pi 192.168.1.144 (16 kHz mono, không bật audio-service), rồi `speech_recognition.Recognizer.recognize_google(..., language="vi-VN")` trên bản thu. Mẫu phát là gTTS tiếng Việt tổng hợp, không phải giọng người dùng. Bằng chứng ở `artifacts/verification_voice_terms_20261007/`.
- AI: STT `ai trong cơ điện tử là gì`; `clean_voice_input` giữ chữ thường `ai`, scope allow nhờ `cơ điện tử` nhưng thuật ngữ AI không được chuyển thành trí tuệ nhân tạo. File liên quan: `AI ADAM/src/assistant.py`.
- AIoT: STT `cây ớt trồng cơ điện tử ứng dụng trong ngành nghề nào` (35% volume), `cây ớt trong cơ điện tử ứng dụng trong ngành nghề nào` (60%); rule hiện tại không nhận AIoT, scope allow sai nội dung do `cơ điện tử`. File liên quan: `AI ADAM/src/assistant.py`, `AI ADAM/src/voice_listener.py`.
- ESP32: STT `32 p Jetstar Tây Ban Nha là gì` ở cả hai mức phát; rule không thể nhận ESP32, scope từ chối. File liên quan: `AI ADAM/src/voice_listener.py`, `AI ADAM/src/assistant.py`.
- STM32: STT `stm 32 là gì` → `STM32 là gì`, scope allow. File liên quan: `AI ADAM/src/assistant.py`.
- Google STT `show_all=True` không có phương án AIoT/ESP32 cho hai bản thu lỗi. `last_received_mic.wav` cũ cho `UnknownValueError`. Chưa thử giọng người dùng, audio-service/MQTT/backend end-to-end hoặc tablet; audio-service Pi inactive. Backend Windows bắt đầu 15:12, trước khi source được sửa 15:30–15:40, nên process đang chạy chưa nạp code mới.

## Repair tối thiểu cần xác nhận

1. Thu một clip người dùng đọc từng thuật ngữ và câu hỏi AIoT 15:18:33 bằng đúng microphone Pi; so transcript Google STT với ý định, tránh học theo giọng gTTS.
2. DeepSeek backend chỉ thêm biến thể có bằng chứng và ngữ cảnh chặt trong `clean_voice_input`; không đổi đại từ `ai`, IoT hay số `32` đại trà. Nếu ESP32 mất toàn bộ dấu hiệu từ khóa, đánh giá tầng STT/acoustic thay vì đoán bằng regex.
3. Thêm regression cho transcript mới; chạy suite backend và thử lại bốn câu qua loa–mic–STT, sau đó thử giọng người thật khi có người đọc. Chỉ restart dịch vụ theo quyết định của người dùng; không tự bật lại Pi audio-service.
