PASS

## Verification 2026-10-05 — API và audio delivery

- API thật qua 9router ("ds/deepseek-chat", "cloud_first"), câu hỏi Cơ điện tử/Tự động hóa: scope allow, provider gọi 1 lần, output guard PASS, không có "OUTPUT_LANGUAGE_FALLBACK". "RobotBackendService.process_question" phát 3 segment, ACK "queued/playing/played" đầy đủ.
- Pi "pi5@192.168.1.144": "audio-service.service" active, đúng 1 process; hash "Audio_service/main.py" local/Pi đều "7bc496d00a685f510432af09565a08ce2103383ba9b8f5c5876221db7fa4c689". Bản cũ sao lưu "/home/pi5/Audio_service/main.py.bak.codex-20261005-voice".
- MQTT smoke gửi trùng một ID và ID mới: mỗi ID chỉ 1 "Starting playback", 1 ACK "played"; tiến trình Audio_service thứ hai bị singleton lock từ chối. Ba ID từ turn thật mỗi ID cũng đúng 1 "Starting playback" và 1 ACK "played".
- Local: scope/language/TTS 161 PASS; backend delivery 32 PASS; Audio_service 22 PASS; voice lifecycle 27 PASS, 2 skipped. Tổng 242 PASS, 2 skipped. Helper 28 PASS. "git diff --check" trên file sửa thuộc task PASS.
- Ngoại lệ có sẵn: "git diff --check" toàn repo FAIL vì trailing whitespace tại "AI ADAM/src/voice_listener.py:270" ngoài ownership task; không sửa thay đổi không liên quan. Backend executor DeepSeek dùng CLI trực tiếp; 9router hoạt động cho runtime robot và trả "/v1/models" HTTP 200.

## Review trước đó (task khác)

## Verification cuối — iteration 1

### Language guard và fallback

- Policy không còn fix riêng case “Nguyễn Kỳ Vĩ”; classifier phân tách marker ASCII/accented/ambiguous theo tín hiệu toàn câu.
- Corpus positive bao phủ `dù/mẹ/lệ/má/sẽ/thế/thêm/nó`, tên riêng, câu ngoài phạm vi và câu không dấu.
- Corpus negative bao phủ Anh/Pháp/Tây Ban Nha, script ngoại ngữ, mixed function/content clauses và `déjà vu`.
- Corpus probe độc lập ngoài test suite: PASS 21/21.
- Backend/TTS/WebSocket fallback regression: PASS; output fallback trung tính, không đổ lỗi cho input tiếng Việt.

### Voice query lifecycle

- `camera_server.publish_voice_query` không overwrite pending query và reject khi `thinking/speaking`.
- `camera_server.claim_voice_query` clear pending + set `thinking=True` trong cùng lock, rồi publish status ngoài lock.
- Listener, HTTP, tablet, robot backend và Streamlit consumer đều dùng API lifecycle; không còn dedup timeout/timestamp cục bộ.
- Duplicate đến nhanh/chậm trong pending/busy không tạo turn thứ hai; cùng câu được hỏi lại sau idle không phụ thuộc timeout.

### Validation

- `pytest tests/test_vietnamese_language_policy.py tests/test_deepseek_tts_delivery.py -q`: PASS — 129 tests.
- `pytest tests/test_voice_listener_dedup.py tests/test_voice_query_lifecycle.py tests/test_scenario_distribution_and_voice.py tests/test_audio_delivery_reliability.py -q`: PASS — 57 tests, 2 optional/hardware tests skipped.
- `pytest tests/test_runtime_emotion_orchestration.py -q`: PASS — 14 tests.
- Tổng: 200 tests PASS; 2 skipped; chỉ có warning deprecation `aifc/audioop` từ dependency.

## Phạm vi

- Backend voice/language và regression tests; không sửa Flutter hoặc Audio_service protocol.
- Các direct write `voice_query` còn lại chỉ nằm trong init/reset hoặc bên trong API trung tâm.
