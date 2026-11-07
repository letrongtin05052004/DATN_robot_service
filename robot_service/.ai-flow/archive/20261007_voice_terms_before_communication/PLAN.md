# PLAN — thuật ngữ voice AI/AIoT/ESP32/STM32

## Evidence, phạm vi

- `log/voice_listener.log:29342–29347` ghi STT `hay iot.com điện tử ứng dụng trong ngành nghề nào`, scope từ chối dù user hỏi AIoT. Lượt 15:17:42 `aiot` đúng được trả lời; 15:19:40 nhận `aot trong cơ điện tử`. Đây là sai transcript và thiếu alias, không phải lỗi TTS.
- `robot_backend.py:894` và `assistant.py:843` đều gọi `clean_voice_input` trước language/scope. `DOMAIN_TAXONOMY['co_dien_tu']` thiếu `aiot`, `esp32`, `stm32`; `KNOWLEDGE_TOPICS` có hai mã sau nhưng không tham gia scope. DeepSeek advisory live xác nhận impact; Codex spot-check `scope_guard.py:201–258`.

## Ownership và thứ tự

1. DeepSeek backend sở hữu `AI ADAM/src/assistant.py`: chuẩn hóa biến thể STT rõ cho AI (`ây ai`/`a i`), AIoT (`ai o ti`, `aot` trong ngữ cảnh cơ điện tử, đúng artifact `hay iot.com điện tử` 15:18:33), ESP32/STM32 dạng tách chữ/số; token biên từ. Tôn trọng `hay IoT` là liên từ + IoT, `iot.com` URL thật, `ai` đại từ, mã trong từ dài, số 32 độc lập. Giữ PLC cũ. Không thay Google STT hay audio.
2. DeepSeek sở hữu `AI ADAM/src/scope_taxonomy.py`: thêm alias chuyên ngành `aiot`, `esp32`, `stm32`, `tri tue nhan tao` vào domain cơ điện tử, không mở `iot` hoặc `ai` thường trần trụi. Blocked topics/injection vẫn xét trước. Nếu một alias gây false positive trong test âm tính, ưu tiên rule ngữ cảnh hẹp thay vì mở guard toàn cục.
3. DeepSeek sở hữu test mới `AI ADAM/tests/test_voice_technical_terms.py`, có thể cập nhật `AI ADAM/tests/test_scope_routing.py` nếu cần. Kiểm raw log 15:18:33 và 15:19:40 sau clean, scope/lang allowed; AI/AIoT/ESP32/STM32 standalone và biến thể đọc; negative IoT, URL, đại từ `ai`, ESP32/STM32 embedded, blocked/injection; idempotence (backend clean hai lần) và không phá PLC. Không Flutter/Pi track. Codex verification sau bàn giao.

## Acceptance và lệnh test

- Transcript 15:18:33 thành câu AIoT trong cơ điện tử và được scope allow; `aot trong cơ điện tử` được hiểu AIoT. `hay IoT trong cơ điện tử` không tự biến thành AIoT; `https://iot.com` không đổi. Câu hỏi kỹ thuật rõ về AI, AIoT, ESP32, STM32 đi được tới assistant; lời ngoài phạm vi/injection vẫn chặn.
- `AI ADAM> venv/Scripts/python.exe -m pytest tests/test_voice_technical_terms.py tests/test_plc_voice_terms.py tests/test_scope_routing.py tests/test_vietnamese_language_policy.py tests/test_voice_listener_dedup.py tests/test_voice_query_lifecycle.py -q`; sau đó `venv/Scripts/python.exe -m pytest tests -q`; repo `git diff --check`.
- Không bật service; chưa thể xác nhận STT acoustic hoặc nghe thử mic/loa. Báo cáo `.ai-flow/REVIEW.md` và `docs/07_10_2026_voice_technical_terms.md`.
