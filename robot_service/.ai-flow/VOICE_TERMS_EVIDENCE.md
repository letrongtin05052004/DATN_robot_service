# Evidence hẹp thuật ngữ giọng nói

- `voice_listener.py:201–214`: Google `recognize_google(audio, language="vi-VN")`, log raw; `:244–246` publish raw vào backend. Không có phrase hint hay thuật ngữ.
- `robot_backend.py:894–905`: `clean_voice_input(question)` trước input language guard; `assistant.py:843,889` làm sạch lần nữa rồi scope classify.
- `assistant.py:170–202`: lọc filler, thay PLC; chưa có AIoT/ESP32/STM32. `scope_taxonomy.py:33–41`: domain cơ điện tử không có AIoT, ESP32, STM32; `:163–167` KNOWLEDGE_TOPICS có ESP32/STM32 nhưng scope guard dùng DOMAIN_TAXONOMY.
- Repro local: raw `hay iot.com điện tử ứng dụng trong ngành nghề nào` giữ nguyên, language allowed, scope rejected; `esp 32 là gì` / `stm 32 là gì` language allowed nhưng scope rejected. `Thế có học được aiot không` được trả lời đúng nhờ ngữ cảnh hội thoại, không phải bảo đảm AIoT đơn lẻ.
- Cảnh báo: `hay iot trong cơ điện tử` có thể là liên từ `hay` + IoT, không ép thành AIoT vô điều kiện; URL `iot.com` thực không được tự đổi nếu ngoài pattern sai lệch đã ghi log.
