# repair87 — giới hạn parser, không sửa history để che lỗi

Codex chốt sau DeepSeek live advisory (request 2f4dc9b6-6fa5-41f7-8072-78ca196fc50e, model deepseek-flash, 1974 input / 406 output tokens, stop, không truncation). Gemini backend review read-only đang nhận evidence.

DeepSeek coding owner duy nhất: `AI ADAM/src/session_speech_context.py`, `artifacts/session_context_20261017/review_resume68.py`.
1. Bounded surface checker không đủ khả năng tách adjunct: nếu slot có từ nguyên `trong`, `khi`, `để`, trả None, không diễn giải cả slot làm thuật ngữ. Ghi ponytail ceiling và upgrade khi có parser ngữ nghĩa được kiểm chứng. Không đổi cách match câu đơn giản, không thêm literal alias/synonym.
2. Test new_topic_drops_proposal: giữ assertion cũ; gán fake provider response so sánh thực sự Encoder và cảm biến tiệm cận. Không đổi ứng dụng để lưu response chưa phát hoặc bỏ guard.

Codex sở hữu heldout review_resume87.py: ba adjunct, hai ca new-topic complete/missing. Source tests phải giữ đủ raw/session/source/safety, tất cả heldouts82/85/86. Chạy long_matrix7turn và confirmation68. Backend OFF. Không sửa provider/IPA/gain/mic/timer/VAD, không nạp trước full PASS. Khác biệt semantic/synonym và các gate chưa đạt vẫn ghi OPEN; batch này không đóng G07 chung.

Gemini không ghi code; DeepSeek executor tuần tự; Codex kiểm diff/source rồi tests độc lập.
