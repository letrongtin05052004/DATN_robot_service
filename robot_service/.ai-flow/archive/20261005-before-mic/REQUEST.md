# REQUEST - Sửa triệt để API scope và phát voice lặp

## Mục tiêu

- Câu hỏi tiếng Việt hợp lệ "Cơ điện tử và tự động hóa khác nhau như thế nào?" phải được gọi API và trả lời nội dung, không rơi vào fallback "Xin lỗi, câu trả lời hiện tại chưa phù hợp...".
- Một câu trả lời chỉ được phát đúng một lần. Việc `voice_listener.log` chỉ có một answer nhưng loa phát hai lần phải được trace tới đúng tầng backend/MQTT/Audio_service và sửa nguyên nhân gốc.
- Hai bản sửa phải độc lập về trách nhiệm, không tái phát tình trạng sửa session/dedup làm mất gọi API hoặc sửa API làm lặp playback.
- Dùng 9router để điều phối model/account và fallback quota trong các lượt advisory/implementation.

## Ràng buộc

- Không hard-code câu hỏi mẫu hoặc fallback mẫu.
- Không dùng timeout dedup tùy ý có thể nuốt lượt hỏi lại hợp lệ.
- Giữ language/output guard cho nội dung ngoại ngữ thật sự và giữ scope policy hiện hữu ngoài lỗi phân loại sai.
- Bảo toàn thay đổi chưa commit; không sửa Flutter nếu không có evidence.
- DeepSeek sở hữu backend/Audio_service implementation; Codex chỉ planning và verification.
- Phải kiểm thử thực tế qua SSH trên Raspberry Pi trước bàn giao. Host đã biết `pi5@192.168.60.121`; nếu không reachable phải tìm cấu hình/IP hiện hành từ workspace/mạng, không giả định đã PASS.

## Điều kiện hoàn thành

- Có regression chứng minh câu hỏi so sánh Cơ điện tử/Tự động hóa được phân loại in-scope và provider/API được gọi đúng một lần.
- Có regression cho provider success, provider empty/error, input/output language guard và fallback, bảo đảm thay đổi scope không bypass guard.
- Có test playback delivery chứng minh retry cùng `message_id`, retained/redelivery/reconnect và nhiều subscriber/process không tạo hai lần phát.
- Log/counter liên kết được một answer với `turn_id`/`message_id` xuyên backend và Audio_service để triage không dựa vào cảm nhận từ loa.
- Local validation PASS.
- SSH smoke test trên Pi xác nhận đúng một Audio_service instance/subscriber, code/service đang chạy đúng phiên bản đã sửa, một message test phát đúng một lần và ACK lifecycle hợp lệ.
- REVIEW cuối là `PASS`; nếu không truy cập được Pi thì giữ trạng thái chưa complete và báo blocker chính xác.
