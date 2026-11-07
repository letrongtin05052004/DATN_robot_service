# Plan — sửa ba nhóm sau E2E .121

## Phạm vi và ownership

GPT lập plan/tự verification. Gemini chính backend qua subagent nếu có tool, fallback 9Router guarded executor khi subagent aborted; phải lưu model/response thật. DeepSeek support coding bằng guarded executor. Chỉ một executor/coding agent ghi workspace mỗi lúc; không Claude/Muse/Antigravity. Không deploy/restart/phát loa; user cùng E2E lượt sau. Giữ dirty worktree.

1. Gemini diagnosis read-only app, chỉ ghi `.ai-flow/GEMINI_POST_LIVE_DIAGNOSIS.md` từ source excerpts/evidence để xác định điểm cần tái hiện. DeepSeek planning advisory đã thành công (4154tokens), không phải verdict.
2. DeepSeek batch terminology: owner `AI ADAM/src/voice_listener.py`, `AI ADAM/tests/test_stt_technical_entities.py`. Tận dụng repair hiện có. Canonical cách đọc rõ RaspberryPi/Arduino/ESP32/STM32/PLC/GPIO/PWM/PID/SCADA/CNC/CAD/CAM/ROS/encoder/servo theo token boundaries; không đổi thông số/model. Alternative sửa tên chỉ khi cùng cấu trúc và bằng chứng chắc. Redmi thật giữ nguyên; trường hợp kiểu M5 Redmi+GPIO/bối cảnh máy tính nhúng nhưng không có bằng chứng tên phải hỏi rõ, không đoán. Giữ raw/original/alternatives/confidence/phủ định; không normalize URL/tên người/từ thông thường hoặc bỏ ý. Không thêm dependency/khửồn/gain/VAD.
3. Gemini owner context + response coverage: `AI ADAM/src/conversation/context_resolver.py`, `AI ADAM/src/assistant.py`, tests `test_major_recommendation_reference.py`, `test_dialogue_closure.py`. Giữ khuyến nghị qua lượt họcPLC/dự án liên quan bằng bounded history đã verified; không xuyên reset, refusal, lựa chọn mới/mơ hồ/phủ định/chuyển chủ đề. Giữ raw user; không chèn câu cũ vào standalone. Prompt yêu cầu trả đủ tất cả câu hỏi, độ ngắn không được loại một ý. Test actual M1→M2→M3, ít nhất hai lượt xen kẽ, nohistory và đối chứng topic/refusal/contradiction; replay realLLM không phátloa, không hardcode answer.
4. Gemini owner subtitle backend: `AI ADAM/src/camera_server.py`, `AI ADAM/robot_backend.py`, `AI ADAM/src/ws_server.py`, regression `AI ADAM/tests/test_subtitle_ack_latency.py` và existing `test_camera_ack_ordering.py`. Tái hiện trước: slow observer/vision callback/socket/client/lock và audio ACK. Phải chứng minh cơ chế block bằng test thay vì tự kết luận journal là source cause. Sửa điểm nghẽn được chứng minh; giữ thứ tự playing→mouth→terminalcache/waiters; stale/duplicate/failed không mở caption, không phát lại audio hoặc fake mouth. Không kéo dài caption sau audio để che. Nếu nguyên nhân nằm Flutter, GPT duyệt file service + test cụ thể trước Gemini coding; không sửa đoán.
5. Gemini bàn giao rồi READ-ONLY review; GPT tự focused/fullbackend. Sửa lại theo lỗi tái hiện, không làm yếu existing tests. Tất cả acceptance logic đạt mới PASS; E2E thiết bị vẫn chờuser. Không mở lại45s/đổi người hoặc lỗi lịch sử không có bằng chứng.

## Acceptance

Giới hạn triển khai thuật ngữ: không tự đổi Redmi thành Raspberry Pi, kể cả khi alternatives gợi ý Pi. Trường hợp phần cứng mơ hồ hỏi lại; canonicalization chỉ áp alias rõ ràng. Không cần bộ suy đoán/chọn alternative mới. Giữ guard không để whole-alternative làm mất ý/số/phủ định.

- M1 chốt Cơ điện tử, M2họcPLC/dự án, M3ngànhvừakhuyên: đúng ngành/đủý. Ambiguous/phiên mới vẫnclarify, ngànhkhác đúng khi khuyênmới.
- Native terms canonical đúng, idempotent, không biếnRedmiAndroid thật thànhPi. Actual M5 raw không tự đápAndroid khi chính tênphầncứng bấtđịnh; hỏi rõ nếu không đủ evidence. Giữ tất cả các vế/negations/numbers/raw.
- ACKplaying xử lý kịp trong simulation slow callbacks, caption không chỉ started/completed cùngburst sauaudio; delivery/state/failed/stale/reconnect existing tests giữđạt. Actual historical root chỉ ghi đúng mức evidence; không gọi logicPASS là E2Eclear.
- Backend full không có lỗi mới, skips cũ giữ lýdo. UI/Pi regression chạy nếu file liên quan đổi.

## Lệnh verification (repo root)

`$env:PYTHONPATH='D:/robot_service/AI ADAM;D:/robot_service/AI ADAM/src'`

`& 'AI ADAM/venv/Scripts/python.exe' -X utf8 -m pytest 'AI ADAM/tests/test_stt_technical_entities.py' 'AI ADAM/tests/test_major_recommendation_reference.py' 'AI ADAM/tests/test_dialogue_closure.py' 'AI ADAM/tests/test_camera_ack_ordering.py' 'AI ADAM/tests/test_subtitle_ack_latency.py' -q -rs`

`& 'AI ADAM/venv/Scripts/python.exe' -X utf8 -m pytest 'AI ADAM/tests' -q -rs`

Validation tách batch argv chính xác tại manifest. GPT lưu baseline hash/copy trước coding, kiểm diff sau; không dùng dirty Gitdiff toànrepo làm diff task. Replay lấy chính M1/M2/M3/M5raw+history E2E, output raw/service/provider evidence, không fake runtime hoặc loa.
