# PLAN — hội thoại liên tục Adam

## Evidence và scope

- Log `voice_listener.log:29737–29747`: Adam hỏi chọn sản phẩm/hệ thống sau chủ đề Cơ điện tử/Tự động hóa, user chọn hệ thống, guard từ chối. `_deepseek_messages` hiện bỏ qua `message_history`; `ContextResolver` chỉ nối thực thể SQLite.
- Sửa trong cùng phiên: câu nối tiếp ngắn, lựa chọn vừa được Adam hỏi và câu hỏi lại về lời Adam nói được nối với chủ đề trước; DeepSeek nhận lịch sử hội thoại an toàn, local có đủ ngữ cảnh để giải thích. Giữ lời đáp lễ phép, gọn cho TTS và giới hạn giáo dục.
- Không tạo trí nhớ dài hạn/ý thức thật, không đổi STT, Flutter, timeout, data IUH, scope taxonomy tổng quát, guard blocked/injection hoặc TTS. Task thuật ngữ STT trước đó được lưu ở `.ai-flow/archive/20261007_voice_terms_before_communication/`, chưa PASS.

## Ownership tuần tự

1. DeepSeek backend tuần tự: batch A nối follow-up an toàn trong `AI ADAM/src/assistant.py`; batch B truyền lịch sử có kiểm soát trong `AI ADAM/src/assistant.py`, `AI ADAM/src/conversation/session_state.py`; batch C thêm `AI ADAM/tests/test_communication_followup.py`. Không sửa `ContextResolver` DB hoặc file khác. Executor structured edits chạy tests từng batch, báo cáo `.ai-flow/DEEPSEEK_IMPLEMENTATION.md`.
2. Không có Flutter track; không gọi Antigravity. Codex chỉ đọc, review diff, kiểm thử cuối, ghi handoff tích hợp `IMPLEMENTATION.md` là không áp dụng Flutter, viết `.ai-flow/REVIEW.md`, `docs/improve communication.md` và cập nhật phase. File dùng chung `.ai-flow/` theo thứ tự DeepSeek báo cáo trước, Codex review sau.

## Acceptance

- Repro hai lượt log: lựa chọn `mình muốn hướng hệ thống` được giải thích gắn Cơ điện tử/Tự động hóa, không bị từ chối, DeepSeek thấy chính lời Adam hỏi trước đó; câu hỏi `tại sao em nói vậy` hỏi lại được giải thích theo câu trả lời trước.
- Lịch sử giới hạn số lượt, không lặp current user, không dùng câu trả lời guard làm nguồn, không gửi nội dung SQLite/RAG hoặc thông tin IUH nội bộ sang DeepSeek khi domain synthesis; phiên mới không có ký ức cũ.
- Câu mới ngoài scope, blocked topic, injection, chọn hướng khi không có antecedent, chuyển chủ đề và yêu cầu dữ liệu IUH thiếu nguồn vẫn bị chặn/thiếu bằng chứng đúng như cũ. Không coi câu trả lời model là sự thật khi thiếu nguồn.
- Local fallback có ngữ cảnh tương ứng; kiểm tra không phá social farewell, scope, retrieval. Prompt nhấn mạnh nối tiếp tự nhiên, lễ phép, không tự nhận có ý thức.

## Validation, rủi ro

- Backend implementer: `AI ADAM> venv/Scripts/python.exe -m pytest tests/test_communication_followup.py tests/test_scope_routing.py tests/test_conversation_session.py -q`.
- Codex verification: lệnh trên, sau đó `AI ADAM> venv/Scripts/python.exe -m pytest tests -q`; chạy mô phỏng pipeline với fake provider và nếu cấu hình hợp lệ, một lần kiểm tra API thật bằng câu vô hại. Pi `192.168.1.121` hiện SSH Permission denied, chỉ test thiết bị khi có quyền truy cập, không tự restart dịch vụ.
- Rủi ro: prompt injection qua lịch sử; rò dữ liệu IUH khi gửi cloud; false-positive follow-up; model trả lời thiếu căn cứ; thời gian/chi phí cloud. Test cả positive/negative và ghi giới hạn thực tế, không ghi khóa/log request nhạy cảm.

## Repair sau kiểm thử thiết bị 22:12–22:13

- E2E qua `/set_query` phát hiện `WakeWordListener` tính 30 giây idle ngay cả khi backend đang xử lý/phát âm; lượt đầu kết thúc lúc 22:13:05 thì phiên bị xóa tức thì. Hai lượt tiếp theo bị scope refusal.
- DeepSeek sở hữu thêm `AI ADAM/src/voice_listener.py` và `AI ADAM/tests/test_voice_listener_dedup.py`: không tính thời gian backend bận là thời gian người dùng im lặng; giữ timeout khi idle thật, wake word, farewell và mic-mute. Thêm regression test giả lập thời gian.
- Chạy `AI ADAM> venv/Scripts/python.exe -m pytest tests/test_voice_listener_dedup.py tests/test_communication_followup.py tests/test_conversation_session.py -q`, rồi toàn bộ `tests`. Khởi động lại backend, thử ba lượt qua `/set_query`, kiểm log và Pi ACK `played`. Thử riêng mic thật → MQTT/STT → backend → loa Pi; không đánh đồng `/set_query` với mic.
- Lần chạy 22:21–22:23 ba câu nối tiếp đạt, nhưng `SessionManager.is_expired()` lại xóa phiên lúc 22:23:45, chỉ 2 giây sau khi câu trả lời dài kết thúc: mốc `last_activity_at` cập nhật trước TTS. DeepSeek sở hữu thêm `AI ADAM/robot_backend.py` và regression test liên quan trong `AI ADAM/tests/test_conversation_session.py`; đồng bộ mốc phiên ở cuối lượt phát thành công, không kéo dài phiên sau goodbye/failure và không vô hiệu idle timeout thật.
