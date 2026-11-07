# REQUEST - Giảm nhiễu nền trước STT

- Người dùng nghe thử vẫn thấy nền nhiễu; muốn luồng WAV gửi speech-to-text sạch hơn và file `.md` trong `docs` giải thích cách lọc, kiểm thử, giới hạn. Gain nhẹ `MIC_GAIN=1.1` và VAD thích nghi đã triển khai; không làm lại hoặc che PCM hỏng bằng bộ lọc.
- Pi `pi5@192.168.1.144`, `/home/pi5/Audio_service`; dùng 9router/DeepSeek cho backend, Codex điều phối/kiểm thử. Giữ các thay đổi chưa commit và không sửa Flutter/AI ADAM.
- SoX v14.4.2 đã có. `ENABLE_NOISE_REDUCTION=False`; profile `noise.prof` hiện từ 18/9/2026 dùng noise_sample 48 kHz stereo, không tương thích luồng WAV 16 kHz mono: thử `noisered` làm SoX segfault. Profile mới từ 3 giây ambient 16 kHz mono chạy được; thử `amount=0.15` giảm ~0,5–1,8 dB trên file giọng thử, chưa đủ chứng minh chất lượng STT.
- Chỉ bật lọc sau test profile đúng định dạng, fallback raw khi SoX lỗi, không gửi WAV rỗng/hỏng, không ghi đè mẫu giọng của người dùng; kiểm thử giọng không bị mất hoặc méo quá mức. Không hứa loại sạch 100% nhiễu hay khắc phục nguyên nhân PCM thô bão hòa ngẫu nhiên.
