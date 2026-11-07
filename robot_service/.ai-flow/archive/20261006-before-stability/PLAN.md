# PLAN - Lọc nền động trước STT

## Ownership và phạm vi

- DeepSeek qua 9router sở hữu backend `Audio_service/audio_hardware.py`, `Audio_service/config.py`, `Audio_service/tests/test_adaptive_vad.py` và tài liệu mới `docs/microphone-noise-reduction.md`. Bốn batch tuần tự: profile động, filter/config, tests, docs. Không có Flutter track; Codex chỉ điều phối và verification.
- Không sửa ALSA, driver, AI ADAM, MQTT, gain `MIC_GAIN=1.1` hoặc VAD/guard bão hòa hiện có. Không dùng profile cũ `/home/pi5/Audio_service/noise.prof`; profile đó sinh từ 48 kHz stereo, khiến SoX segfault với WAV 16 kHz mono.

## Thiết kế nhỏ nhất

1. Từ PCM nền 16 kHz mono sau startup calibration, tạo SoX `noiseprof` tạm riêng cho mỗi recorder; chỉ dùng mẫu không clipping và gần noise floor. Không lấy speech candidate vào profile. Cập nhật profile từ khoảng 1 giây idle sạch sau tối thiểu 30 giây để theo môi trường; không chặn thu bằng warmup trước mỗi câu.
2. Bật `noisered` mức `0.20` sau guard bão hòa, ngay trước WAV MQTT. Dùng file tạm riêng, không dùng WAV header stdout vì SoX không seek được; kiểm output là WAV 16 kHz mono PCM16, thời lượng sai không quá 0,1 giây. SoX lỗi, timeout, profile thiếu/sai hoặc output hỏng: trả WAV gốc, không gửi file rỗng. Xóa file tạm khi đóng recorder.
3. Thêm test profile sinh đúng định dạng, cập nhật khi idle đổi, không học speech/clipped PCM, fallback khi SoX lỗi hoặc output sai, câu hợp lệ và guard cũ còn nguyên. DeepSeek viết `docs/microphone-noise-reduction.md` tiếng Việt: luồng, config, A/B, lệnh kiểm, rollback, giới hạn và nguyên nhân profile cũ crash.

## Kiểm thử và triển khai

- `D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest Audio_service/tests/test_adaptive_vad.py Audio_service/tests/test_audio_ack_protocol.py -q`; `D:/robot_service/AI ADAM/venv/Scripts/python.exe -m py_compile Audio_service/audio_hardware.py`; `git diff --check`.
- Pi `pi5@192.168.1.144`: trước deploy backup đúng các file đổi; test Pi với `PYTHONPATH=/home/pi5/Audio_service python3 /tmp/test_adaptive_vad_denoise.py -q`. Chạy A/B SoX trên file `/home/pi5/Audio_service/test_record.wav` trong `/tmp`, không ghi đè file gốc; kiểm WAV có tiếng giọng, nền giảm, duration lệch <=0,1 giây, không clipping, service active và guard vẫn drop PCM lỗi.
- Chỉ bật production sau khi test profile động 16 kHz mono và fallback PASS. Nếu không nghe đối chiếu giọng người được, báo rõ chưa thể bảo đảm chất lượng STT; không gọi là sạch 100%.

## Bằng chứng và rủi ro

- Profile cũ 18/9/2026: noise_sample 48 kHz stereo; `sox ... noisered` segfault. Profile 1 giây 16 kHz mono từ ambient mới: nền -57,18 dBFS xuống -72,88 dBFS ở amount 0.20; WAV giọng thử -41,20 xuống -42,07 dBFS, duration 9,984 xuống 9,920 giây. Đây chỉ là proxy mức âm, không phải điểm chất lượng STT.
- SoX pipe xuất WAV header sai độ dài (không seek); dùng file tạm. Audio clipping/I²S lỗi ngẫu nhiên không thể chữa bằng denoise; guard phải chạy trước.
- DeepSeek planning advisory live qua 9router hai lần trả JSON sai schema; fail-open, Codex đối chiếu trực tiếp nguồn và A/B trên Pi.
