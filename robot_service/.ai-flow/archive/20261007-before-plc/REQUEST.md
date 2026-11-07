# REQUEST — đồng bộ phụ đề, âm thanh và nhép miệng (07/10/2026)

- Video `bug_phụ đề nhanh hơn âm thanh.mp4` dài 40,43 giây: phụ đề hiển thị/chạy trước âm thanh, có phụ đề nguyên câu xuất hiện rồi biến mất trước phụ đề chính. Người dùng yêu cầu mỗi chữ hiển thị phải bám lời thực phát, không phụ đề ma, miệng nhép cùng âm thanh và phụ đề cùng segment.
- Tiếp tục giữ sửa lỗi wakeword/tạm biệt và cơ chế một voice/fallback đã có; không làm hỏng guard scope, interruption, failure, cảm xúc, hoặc playback Pi.
- Xác định nguyên nhân bằng video và source; DeepSeek backend trước Antigravity Flutter, Codex kiểm cuối. Test logic và live Pi `192.168.1.144`/tablet nếu khả thi, dừng tiến trình thử nghiệm sau đó và giữ Mosquitto. Báo cáo `docs/FIX lỗi 22H27 06_10_2026.md` cập nhật hoặc báo cáo mới trong `docs/`.
