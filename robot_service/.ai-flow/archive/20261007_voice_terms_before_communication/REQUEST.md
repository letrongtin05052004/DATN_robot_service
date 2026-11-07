# REQUEST — nhận thuật ngữ AI, AIoT, ESP32, STM32 từ giọng nói (07/10/2026)

- Người dùng phản ánh lúc 15:18:33 hỏi AIoT nhưng Adam nghe sai, từ chối; muốn hiểu tốt hơn AI, AIoT, ESP32, STM32.
- Log `log/voice_listener.log:29330–29358`: 15:17:42 nhận `Thế có học được aiot không`, trả lời AIoT đúng 15:18:03; 15:18:33 nhận `hay iot.com điện tử ứng dụng trong ngành nghề nào`, bị từ chối 15:18:56; 15:19:05 nhận `hay iot trong cơ điện tử ứng dụng như thế nào`, trả lời IoT; 15:19:40 nhận `mình hỏi là aot trong cơ điện tử sẽ ứng dụng như thế nào`.
- `clean_voice_input` đang sửa PLC nhưng chưa sửa các transcript thuật ngữ mới. Repro: câu lỗi 15:18:33 vẫn bị `InputScopeGuard` từ chối; `esp 32 là gì` và `stm 32 là gì` cũng bị scope từ chối. Taxonomy chủ đề đã có ESP32/STM32 nhưng domain guard chưa có token.
- Chỉ chuẩn hóa biến thể STT rõ trong ngữ cảnh chuyên môn, không đổi IoT thành AIoT hoặc chữ `hay` thông thường; không vô tình sửa URL/thông tin ngoài phạm vi. Giữ language guard, blocked topics, SQL/RAG, TTS/caption, voice pin và tiến trình dừng.
- Test biến thể tích cực và âm tính (AI khác AIoT khác IoT, mã ESP/STM độc lập, tên riêng/URL và blocked topics), chạy toàn backend. Nêu rõ cải thiện transcript sau STT, không tuyên bố tăng độ chính xác Google STT acoustic khi chưa có mic test.
