# Evidence hẹp cho advisory

- `log/voice_listener.log:29737–29747`: câu hỏi nghề Cơ điện tử/Tự động hóa, Adam nêu hướng sản phẩm/hệ thống, user chọn hệ thống, Adam từ chối ngoài phạm vi.
- `AI ADAM/src/assistant.py:603–625`: `_deepseek_messages` chỉ có system và câu user hiện tại; không có `message_history`.
- `AI ADAM/src/assistant.py:857–913`: thêm user sau resolve; scope dùng `resolved_question` chưa gắn chủ đề trong trường hợp trên.
- `AI ADAM/src/assistant.py:1052–1075`: gọi DeepSeek, lưu câu trả lời vào session sau output guard.
- `AI ADAM/src/conversation/context_resolver.py`: follow-up tập trung thực thể DB, không hiểu lựa chọn theo câu Adam vừa hỏi nếu thiếu active entity.
- `AI ADAM/src/conversation/session_manager.py`: bộ nhớ phiên có lịch sử tối đa sáu lượt, xóa khi kết thúc phiên. `robot_backend.py:1770–1801` tạo/xóa phiên theo trạng thái, timeout.
- Rủi ro: không gửi dữ liệu SQLite/RAG nội bộ sang DeepSeek khi domain synthesis; không biến follow-up ngoài phạm vi thành allow; không kéo câu user hiện tại hai lần; không mất nguồn cho IUH; không giữ thông tin giữa người dùng/phiên.
