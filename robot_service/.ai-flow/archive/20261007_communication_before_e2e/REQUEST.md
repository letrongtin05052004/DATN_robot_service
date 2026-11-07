# REQUEST — cải thiện hội thoại Adam (07/10/2026)

- Người dùng muốn Adam trò chuyện tự nhiên, lễ phép trong phạm vi giáo dục; nhớ cả câu trả lời của chính mình trong cùng phiên, giải thích khi người dùng hỏi lại hoặc chọn một hướng Adam vừa đề nghị. Không chỉ hỏi–đáp độc lập.
- Repro `log/voice_listener.log:29737–29747`: 16:10:32 hỏi việc làm Cơ điện tử/Tự động hóa; 16:10:59 Adam hỏi muốn hướng sản phẩm hay hệ thống; 16:11:04 người dùng đáp `mình muốn hướng hệ thống`; 16:11:16 Adam từ chối ngoài phạm vi.
- Kiểm tra cả nhánh local/SQLite/RAG và DeepSeek: hội thoại nối tiếp phải dùng ngữ cảnh đã được phép, nhưng không mượn lịch sử để lách blocked topics, injection, câu đổi chủ đề hoặc dữ liệu nội bộ không có nguồn. Không tuyên bố Adam có ý thức thật.
- Đọc/review phần liên quan toàn dự án, lập kế hoạch, kiểm thử logic và thực tế trong điều kiện hiện có. Có quyền SSH tới Pi `192.168.1.121` khi cần; không lưu khóa hoặc phá dịch vụ. Báo cáo `docs/improve communication.md` gồm thay đổi, bằng chứng, lệnh/kết quả, giới hạn và rủi ro.
- Giữ thay đổi đang có của người dùng và handoff task STT trước đó ở `.ai-flow/archive/20261007_voice_terms_before_communication/`; task STT chưa có verdict PASS, không gộp/sửa nó trong task này.
