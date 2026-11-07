# REQUEST — nhận dạng thuật ngữ PLC (07/10/2026)

- Log `log/voice_listener.log` ghi 13:32:52 STT `blc là gì`, backend từ chối ngoài phạm vi 13:33:04; 13:33:10 STT `PLC là gì` trả lời đúng 13:33:29. Từng lặp `blc` ngày 30/09. Người dùng đọc `bi eo si`, `bê lờ sê`; Adam phải hiểu là PLC trong câu hỏi chuyên môn.
- Sửa hẹp sau STT, trước language/scope guard; không đổi STT provider, wakeword, goodbye, TTS, taxonomy hoặc chấp nhận acronym mơ hồ như BC/BMC. Không sửa Flutter/Pi. Giữ nguyên thay đổi khác.
- DeepSeek backend owner, Codex planning/verification; test biến thể, negative và routing. Không bật service hoặc test audio live trừ khi có môi trường/câu âm thanh thực.