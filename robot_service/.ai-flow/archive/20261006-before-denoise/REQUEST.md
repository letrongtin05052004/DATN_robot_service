# REQUEST - Nhiễu micro ngẫu nhiên ảnh hưởng STT

- Người dùng xác nhận phần cứng không thay đổi; ưu tiên điều tra và sửa trạng thái phần mềm/ALSA trên Pi tại `pi5@192.168.1.121` (IP mới, khóa SSH trùng `192.168.1.144`), `/home/pi5/Audio_service`.
- Chặn audio bị lỗi đi vào STT; tự khôi phục capture khi lỗi, không nuốt câu nói hợp lệ, không dùng lọc nhiễu để che lỗi.
- Dùng 9router cho advisory/implementation. Giữ các thay đổi chưa commit, không sửa Flutter hoặc backend AI ADAM.
- Bằng chứng: 5/10/2026 raw `hw:2,0` lúc lỗi kênh 0 RMS -18,82 dBFS, clip 0,18%; lúc sạch 24 giây ~-60 đến -67 dBFS. 12 lần mở capture sạch đều có xung khởi động ~0,1 giây rồi yên. `reset_capture_buffer()` restart stream mà không flush/calibrate; khi lỗi, VAD có chuỗi `Max speech duration reached (15.0s)` liên tục, noise floor ~56 RMS. Khởi động lại `alsa-mic-init` không chứng minh nguyên nhân hết lỗi vì mẫu trước reset đã sạch. Service đang inactive từ trước cuộc điều tra.
- Chỉ PASS khi regression tái hiện transient/đợt nhiễu, bảo toàn speech, local tests và smoke test trên Pi; không tuyên bố nguyên nhân vật lý hoặc hết lỗi nhiều ngày khi chưa có bằng chứng.

## Bổ sung từ người dùng

- Sau khi chạy `test_mic_record.py`, mức thu giọng hơi nhỏ: tăng nhẹ, không đổi phần cứng/ALSA hay phá guard PCM bão hòa.
- Trước thu cần đo RMS ồn nền và đặt VAD phù hợp; khi môi trường ồn rồi im, ngưỡng tiếp tục thích nghi để giao tiếp/STT. Nếu code hiện đã làm, chứng minh bằng test thay vì tạo thuật toán trùng.
