# PLAN — session/context/terms 17/10/2026

## Context và nguyên nhân đã có bằng chứng

- `test 16.10.mp4`: 420.033s; log `log/voice_listener.log:99400` trở đi.
- Cùng `session_20261016_211613_23baebf5`: bio-c → Adam hỏi làm rõ → STT chuẩn hóa `mình nói là PLC` → refusal. Không phải reset session giữa hai lượt. Parser chỉ nhận `ý mình nói...`, thiếu câu thực tế.
- Python bị STT thành `bài Thịnh` sau Adam vừa liệt kê Python/AI và hỏi hướng học. Các câu có Python đúng nhưng `ai` vẫn rơi vào hỏi người/bộ môn. Cần kiểm thứ tự chuẩn hóa và routing, không chỉ thêm alias.
- Archive đầy đủ và working history giới hạn là hai việc khác nhau; phải kiểm cả lưu trữ nguyên văn và sử dụng lịch sử phiên, không chỉ test nhớ câu đầu/cuối.

## Quy trình và ownership

Executor amendment17/10: hai Gemini subagent báo generic tool abort cả JS rỗng/read-only. Không đổi quyền host. CLI có sẵn `agy` hỗ trợ `gemini-3.8-flash-high`; read-only probe ở chế độ Unattended theo quyền user đã chạy Get-Location/STATE thành công (`gemini_cli_unattended_probe.log`). Giao cùng backend ownership cho Gemini3.8 qua CLI, không chuyển sang DeepSeek/Claude hay GPT appcoding. Chỉ một coding executor; các subagent trước đã dừng. Task `.ai-flow/GEMINI_SESSION_TASK.md`; stdout/log lưu evidence, không sửa globalsettings. Đây thay default Antigravity-Flutter-only trong lượt user chỉ định Gemini backend.

Amendment: cấp Gemini thêm `AI ADAM/robot_backend.py` chỉ phần truyền context/normalization của STT transport và test tương ứng. Main phát hiện listener repair không có context và backend semantic transport bỏ normalize; assistant có repair context lần nữa nên cần reproduce integration trước thay đổi, không double-repair vô cớ.

Amendment E2E: user cho phép mở phiên không cần mặt. Dùng wake có sẵn (`REQUIRE_FACE_FOR_WAKEUP=False`), không inject face/query/ACK. Production timer45s giữ; chỉ so sánh memory giữa các lượt có cùng session_id. Nếu timeout cản ca dài, ghi rõ thay vì giả phiên liên tục.

GPT planning/đọc log-video/điều phối/independent tests/evidence/rollout; Gemini 3.8 advisory rồi implementation backend, tests, bàn giao `.ai-flow/GEMINI_SESSION_IMPLEMENTATION.md`. User chỉ định thay executor mặc định. Gemini chỉ coding sau GPT chuyển phase implementation/repair. GPT không sửa app. Coding tuần tự, giữ mọi dirty edits không liên quan.

Gemini được sửa tối thiểu trong: `AI ADAM/src/session_speech_context.py`, `src/speech_terms.py`, `src/voice_listener.py`, `src/assistant.py`, `src/conversation/session_state.py`, `src/conversation/session_manager.py`; tests mới `AI ADAM/tests/test_session_context_20261017.py`. Không bắt buộc sửa tất cả. Nếu cần backend envelope thêm ownership rõ trước. GPT sở hữu `.ai-flow/`, `artifacts/session_context_20261017/` và check độc lập ở đó. Không Flutter khi chưa có lỗi liên quan được chứng minh.

## Acceptance

1. Full exact user/assistant transcript giữ trong RAM của active session, không cắt theo recent limit; pending/correction và câu trả lời nối tiếp dùng antecedent thật từ phiên. Test >40 turns, thông tin giữa phiên, assistant question và user clarification; end/replaced/timeout reset, không lẫn phiên.
2. Tái hiện câu log qua `stream_answer` thật trước sửa, rồi kiểm `mình nói là PLC`, `đó là PLC`, `ý tôi là PLC`, quoted/hyphen heard term, lặp làm rõ và câu nối tiếp. Phải khôi phục ý hỏi cơ điện tử học PLC; không bypass safety/nguồn IUH.
3. Python/AI/AIoT/IoT/PLC/SCADA chuẩn hóa display; `ÂY AI` nhận AI; Python với ai trong lựa chọn hướng kỹ thuật được hiểu theo context. Bài Thịnh không map toàn cục thành Python; chỉ sửa khi có antecedent và bằng chứng hẹp, thiếu bằng chứng thì hỏi xác nhận bằng lời, không từ chối scope sai.
4. Giữ đại từ `ai`, tên người thật, URL/email, off-topic/injection/negation; giữ raw STT riêng corrected query. History không biến thành system instructions; không chuyển nội dung IUH nội bộ/safety-blocked lên cloud; không bịa chương trình IUH. Context dài có giới hạn model phải xử lý rõ, không giả vờ đã nhận toàn bộ.
5. Không thay IPA/giọng Adam, gain, VAD, timer5s/45s, Vision/identity/safety/MQTT protocol. Không huấn luyện model hoặc nâng OS/dependency.
6. Review chéo GPT/Gemini với counterexamples, targeted rồi full regression. E2E loa–mic thật trên runtime mới: một wake mỗi phiên, nối tiếp theo câu trả lời thật, giữ input WAV/raw-STT/normalization/answer/session-ID/ACK/tablet/clock evidence. Không giả mặt/query/ACK. Có lỗi phải giữ data rồi repair và chạy lại. Synthetic voice là dữ liệu vật lý tổng hợp, không suy ra mọi giọng người đều đạt.

## Lệnh kiểm thử

Từ `AI ADAM`:

`venv/Scripts/python.exe -X utf8 -m pytest tests/test_session_context_20261017.py tests/test_round2_clarification_integration.py tests/test_round2_session_memory.py tests/test_round2_session_retention.py tests/test_round2_terms.py tests/test_scope_routing.py -q --tb=short`

`venv/Scripts/python.exe -X utf8 -m pytest tests -q --tb=short -rs --junitxml=../artifacts/session_context_20261017/pytest_final.xml`

GPT check độc lập: `AI ADAM/venv/Scripts/python.exe -X utf8 artifacts/session_context_20261017/check.py` (tạo trước verification).

E2E dùng runner đã có `artifacts/e2e_live_20261015/turn.py`, bắt buộc `--backend-log` trỏ log runtime mới và `--output-dir` mới. Đọc tooling trước, thu observer/logcat thật, kiểm camera owner thật trước wake. Không gọi check helper là E2E.

## Kết nối, rủi ro và rollout

Đầu lượt PC Wi-Fi disconnected/APIPA, đã nối lại profile đã lưu TP-Link_FFB0_5G, PC192.168.1.226; tabletUSB5200488e4fd8b481 IP192.168.1.128, installed1.0.15+22; backendHTTP8008/WS8765 PID5328; WindowsMQTT4504 giữ. Pi192.168.1.121 SSH đã vào được; MQTT1622/audio1628 active, mic/loa ALSA card2 có; Vision cũ inactive, chưa có emotion_detection. Pi clock vừa NTP đồng bộ: đo clock lại trước E2E. Đây snapshot lịch sử, xác minh lại trước mutation.

Sau source verification, nạp candidate để chạy physical gate: xác minh exact runtime PID/cwd/source, dừng robot processes liên quan trừ MQTT, restart backend vào log mới; khôi phục Vision bằng venv/env cũ, không đổi source khi không cần. Không build/cài APK vô cớ nếu Flutter không đổi. Chỉ sau physical gate đạt mới xác nhận candidate là bản cuối. Thiếu mặt/camera/thiết bị là blocker thực tế, không giả PASS hay lặp vô hạn.
