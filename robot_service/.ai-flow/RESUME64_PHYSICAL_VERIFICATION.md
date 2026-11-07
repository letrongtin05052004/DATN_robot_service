# Native timer64G — PASS riêng timer và delivery

Ca thật Pi175/tablet USB, không Vision/face/query/ACK giả; native tablet tap, lời chào Adam NamMinh, gain0.6, mic1.1. Source64G fullsuite1979PASS4oldskips132subtests; chưa final rollout.

Ca đầu `resume64g_native_idle`: speech finished ở elapsed12.079, session inactive57.235, chênh45.156s. Harness sai vị trí log owner (backend stdout thay vì voice_listener.log) nên assertion cuối FAIL dù trạng thái/ACK đúng; không che lỗi harness. Đã sửa baseline/capture đúng voice log rồi chạy lại fresh.

Ca lặp `resume64g_native_idle_repeat/result.json`: PASS_TIMER_AND_DELIVERY_ONLY, **45.157s idle**, active từ lúc mở phiên tới sau greeting rồi45s, audio `adam_msg_1792231500776_466731` published/played. Voice log xác nhận owner_bound=False và phiên timeout; không ngụy tạo session. Video tablet giữ local, chỉ keyframes được GPT xem vì videoReview tool không có. Ca đầu frame7s caption đang tiến,13s câu đầy đủ sau audio,18s reminder hồng,60s caption chờ vàng cam/ngoài phiên. Ảnh reminder.png đối chiếu trực tiếp đúng nội dung hồng. Chưa kết luận độ lệch lip/audio tổng thể chỉ từ keyframes.

Observer `resume64g_timer_capture` có ACK/outputmetadata và statechanges; không WAV input trong test chạm/lời chào là đúng. Không gọi ca greeting là STT/memory/matrix PASS. Ma trận cơ điện tử và ASR còn mở; Gemini final critique chưa có verdict do timeout/empty.
