# repair87 — phản chứng parser và fixture

Codex full86: 2 FAIL, 2313 PASS, 132 subtests PASS, 4 skip cũ, 128.95s. Backend OFF.

Source verify_comparison_operands dùng regex `So sánh A và/với B` lấy nguyên đuôi làm B. Câu `So sánh giúp em PLC và vi điều khiển trong tự động hóa.` được clean thành so sánh PLC và vi điều khiển trong tự động hóa. Response hợp lệ có PLC + vi điều khiển nhưng không có cả đuôi ngữ cảnh, bị thay bằng clarification. Không chữa bằng alias literal/nhét cả câu hỏi vào answer. Đề xuất conservative parser: nếu slot có adjunct ngữ cảnh không tách chắc được thì bỏ kiểm lexical, để pipeline hiện có xử lý; tài liệu ceiling rõ, giữ case đơn giản kiểm đủ hai vế.

Fixture review68 dùng FakeDeepSeek default `Đây là câu trả lời chuyên môn.` cho câu Encoder/cảm biến tiệm cận, không có hai vế. Guard hỏi lại là đúng, không chứng minh proposal cũ không bị xóa. Fixture phải trả answer có hai vế và giữ pendingNone/không restore câu cũ; thêm check riêng response thiếu vế tạo pending MỚI đúng original query.

Rủi ro: surface checker không kiểm synonym/ngữ nghĩa. Tránh mở parser không giới hạn; không tắt toàn bộ checker hoặc sửa history để lưu câu chưa thực sự phát. Các lỗi unknown initial noun, Encoder correction vocabulary, full safe session context, factual 2R, physical sync/noise vẫn OPEN.

Gemini lead read-only phản biện; DeepSeek advisor read-only phản biện rồi coding sau manifest. Codex giữ acceptance và chạy độc lập.
