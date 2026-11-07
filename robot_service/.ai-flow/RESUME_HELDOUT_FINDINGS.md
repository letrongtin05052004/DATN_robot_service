# GPT held-out findings — source56b

CHANGES_REQUIRED trước physical gate.

1. Toàn bộ ENGLISH_TERMS qua validate_vietnamese_text: ESP32/STM32 False/no_measurable_tokens. Tên catalog có số phải được fullmatch nguyên tên; số đơn độc, Python123, ESP32 999 vẫn không exemption. Test hiện lọc các term có số, không đủ coverage. Parser60lines không cần, plan yêu cầu regex fullmatch nhỏ.
2. Snapshot/historical QA mismatch làm repair sai. Repro:
   - domain_history=[user `Ngôn ngữ lập trình nào cho trí tuệ nhân tạo robot?`, assistant `Python.`]
   - last_assistant_answer=`Python do bạn Thịnh hướng dẫn.`
   - last_query=`Ai hướng dẫn Python?`
   - raw=`mình muốn thiên về tay thật với ai thì sao`
   - repair_stt_semantic thực tế normalized=`mình muốn thiên về Python với AI thì sao` (reason context_python_repair+context_ai_canonical).
   Bằng chứng AI bị mượn từ QA cũ dù assistant snapshot nói người hướng dẫn. Không phải E2E evidence; source boundary negative. Không được lấy user trước latest historyassistant nếu content không khớp explicit last_assistant_answer. Không lục ngược tìm assistant cũ cho vừa. Khi mismatch không có direct AI evidence, bỏ contextual rewrite hoặc hỏi rõ. Preserve genuine adjacentQA and empty-history verified last_query fallback. Test dict/tuple history, mismatch/noassistant, interveningtopic/person và positives.

GPT chưa sửa app. Chờ Gemini review rồi giao DeepSeek repair tuần tự; không sửa legacy tests để né.

Gemini cross-review đã bàn giao PASS cho inspected diff nhưng cũng tái hiện ESP32/STM32 và `Python và AI.`, `Dạ Python.`, `Học Python.` bị từ chối. GPT phản biện PASS không đủ acceptance tổng quát: tên catalog có số không phải injection số, không được gọi intentional ceiling để bỏ lỗi. Bổ sung bounded polite Vietnamese prefix/suffix quanh list (Dạ, là, ạ) thay đổi ngưỡng chung không cần; giữ English sentences/unknowns fail. `Học Python.` là câu Việt hợp lệ với động từ học; cho phép động từ Việt rõ trong grammar ngắn quanh tên, không tự cho mọi chữ/tên ngoài catalog. Nếu thiết kế tối thiểu chỉ cần `Dạ Python.`, `Dạ là Python ạ.`, `Học Python.` cộng conjunction thì dùng whitelist nhỏ đúng chức năng, có negatives câu tiếng Anh lẫn/injection. Gemini sẽ review lại sau DeepSeek57. Không dùng PASS Gemini để bỏ qua GPT held-outs.
