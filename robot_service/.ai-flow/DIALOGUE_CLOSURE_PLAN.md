# Chốt sửa hội thoại — 14/10/2026

## Phạm vi cố định

User yêu cầu giảm tồn đọng, sửa mục chưa đạt và ba việc đầu chưa làm. GPT thay Claude lập phương án/verification; Gemini chính backend; DeepSeek coding tuần tự qua guarded executor. Không gọi Claude/Muse. Không sửa Flutter/Vision/timer/gain/VAD, không mở bài giọng người thật/tiếng ồn. Các lỗi lịch sử thiếu raw chỉ giữ ghi chú, không tạo dự án điều tra mới.

## Technical Context Brief

- Pipeline: WAV MQTT → SpeechRecognition Google → analyze_stt_result/semantic repair → QueryEnvelope → assistant resolver → guarded LLM → TTS/ACK/tablet.
- Evidence thật: `artifacts/e2e_marker_live_20261014/REPORT.md`. M4 WAV đủ14.496s. Replay Google nguyên WAV trả đúng câu cuối như cũ; nhận riêng0–5s ra vế đầu phản biện. Raw provider chỉ chứa một result, không phải parser bỏ result. Đây là mất nội dung tại recognizer khi nhận nguyên câu dài/nhiều khoảng nghỉ, không phải semantic filter xóa chữ; không quy cho tiếng ồn.
- Resolver khuyến nghị thiếu cách chốt “thì chọn”; cần gắn cue với chính tên ngành, không bắt nhầm kỹ năng cơ khí. Phải giữ clarify khi chưa kết luận, phiên mới, điều kiện hai lựa chọn, hoặc phủ định.
- assistant có semantic rewrite và attach previous user query sau structural resolver. Không được biến câu hỏi kỹ thuật đủ chủ thể thành bản ghép câu trước. History vẫn dùng để hiểu hội thoại, không dùng làm câu hỏi giả.
- Prompt self-reference đang buộc tóm tắt/đính chính cả câu hỏi xin tư vấn mới; cần phân biệt đối tượng được khuyên (ngành) với kỹ năng mới hỏi. MCU là lựa chọn kiến trúc, không bắt buộc riêng với mọi robot; không thêm câu trả lời hardcode.

## Ownership / thứ tự

Amendment điều phối: DeepSeek đã bàn giao batch1 nhưng test dùng nhầm API fixture, lần retry bị executor chặn create-existing. Theo phân công user Gemini chính backend, chuyển ownership repair batch1 và hai batch nhỏ còn lại cho Gemini; không chạy thêm DeepSeek executor trong lúc Gemini coding. GPT vẫn chỉ điều phối/kiểm. Không thêm alias/API ứng dụng để chiều test sai; dùng đúng `ask`, `get_session_snapshot`, `context_rewrite_chain`.

Checkpoint sau đó: Gemini đã bàn giao assistant/resolver/tests và chuyển READ-ONLY. Batch STT còn lại giao DeepSeek guarded executor theo manifest `DEEPSEEK_STT_PHRASES_TASK.json`; chỉ một coding agent. Gemini giữ review backend sau bàn giao. Không mở thêm phạm vi.

1. Batch dialogue: DeepSeek sửa `AI ADAM/src/conversation/context_resolver.py`, `AI ADAM/src/assistant.py`, regression trong `AI ADAM/tests/test_major_recommendation_reference.py` và một test hội thoại nếu cần. Gemini review.
2. Batch STT: DeepSeek sửa `AI ADAM/src/voice_listener.py`, một test nhỏ về multi-phrase. Tách tại khoảng nghỉ bảo thủ trong âm thanh dài, giữ nguyên frame/thứ tự; không thiếu đoạn âm thầm, không bịa transcript. Không thêm dependency. Gemini review.
3. GPT tự chạy validation cuối, replay chính WAV và hội thoại qua runtime LLM riêng không phát loa trước; nếu cần deploy/acoustic, chỉ làm sau logic đạt và có điều kiện mặt phù hợp. Không giả gọi local replay là E2E vật lý.

## Acceptance

- Khuyến nghị rõ “thì chọn Cơ điện tử” → “ngành vừa khuyên” cùng phiên đúng ngành; so sánh chưa chốt/phiên mới/điều kiện mơ hồ vẫn hỏi lại; kỹ năng cơ khí không thành ngành khuyên.
- M4 robot/máy tính nhúng/MCU và PLC độc lập không bị ghép câu hỏi trước; các follow-up rút gọn thật vẫn hoạt động, safety/source guards nguyên vẹn.
- Câu trả lời thật không phủ định tư vấn không được yêu cầu; nêu MCU riêng không bắt buộc mọi robot, phụ thuộc giao tiếp/điều khiển/thời gian thực. Test fake chỉ chứng minh routing/prompt, không thay kiểm nội dung LLM thật.
- STT WAV M4 giữ vế đầu/phản biện và câu cuối về MCU; câu ngắn giữ đường cũ. Hỏng một đoạn phải hỏi lại/không phát partial query; alternatives giữ được bằng chứng bất định.
- Không regression5s/45s/ACK; mọi test mới có RED trước GREEN khi phù hợp. Lưu đầy đủ log test, không thêm dependency.

## Validation

Từ repo root, PYTHONPATH gồm `D:/robot_service/AI ADAM;D:/robot_service/AI ADAM/src`:

`"AI ADAM/venv/Scripts/python.exe" -m pytest "AI ADAM/tests" -q -rs`

Test focused dùng argv chính xác trong manifest từng batch; full backend chỉ chạy sau hai batch. Flutter source không đổi, không rebuild. Ghi final rõ đã sửa/local PASS/LLM replay PASS/E2E vật lý chưa chạy lại; không nhập nhằng.
