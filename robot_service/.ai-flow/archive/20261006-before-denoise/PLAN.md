# PLAN - Mic capture tự nhiễu sau restart

## Phạm vi và ownership

- Backend/Audio_service: DeepSeek qua 9router; chỉ `Audio_service/audio_hardware.py`, `Audio_service/tests/test_adaptive_vad.py`. Không có Flutter track, không gọi Antigravity.
- Không sửa kernel, boot overlay, dây, gain, MQTT, AI ADAM. Không đè thay đổi chưa commit ngoài hai file được giao. Artifact bàn giao cũ đã lưu tại `.ai-flow/archive/20261005-before-mic/`.
- Bằng chứng Pi: `hw:2,0` sau 12 lần mở stream có 0,0–0,1 giây khoảng -29,6 dBFS rồi giảm về -60…-70 dBFS; `reset_capture_buffer()` hiện stop/start rồi drain chỉ khi `get_read_available()>0`, không đợi/đọc hết xung. Lỗi raw từng kéo dài nhiều giây cũng đã quan sát, nhưng chưa xác nhận cùng nguyên nhân; không gán mọi nhiễu cho transient.

## Thứ tự

1. DeepSeek sửa resume capture: bỏ đủ dữ liệu startup sau `start_stream()`, reset debounce và không giữ mẫu cũ; tuyệt đối không thay luồng playback/ACK. Viết test giả stream có xung đầu rồi mẫu sạch, kiểm tra đầu vào VAD không nhận xung; test stop/start/reopen fail an toàn, không nuốt speech sau warmup.
2. Codex review diff và chạy regression, kiểm tra trên Pi bằng capture thô/boosted và smoke test service. Nếu còn raw nhiễu kéo dài, thu bằng chứng và tạo repair riêng, không ép VAD lọc mù.

## Acceptance và validation

- Resume không giao xung đầu stream cho VAD; speech sau warmup còn nguyên. Test tái hiện lỗi cũ phải FAIL trước patch, PASS sau patch.
- `D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest Audio_service/tests/test_adaptive_vad.py Audio_service/tests/test_audio_ack_protocol.py -q` PASS.
- `ssh -o BatchMode=yes -o HostKeyAlias=192.168.1.144 -o StrictHostKeyChecking=yes -o UserKnownHostsFile=.ssh_known_hosts pi5@192.168.1.121 "systemctl is-active audio-service.service; journalctl -u audio-service.service -n 100 --no-pager"`; kiểm tra version deploy, chỉ một instance, không có chuỗi giả `Max speech duration reached` khi im lặng. Trước deploy bảo lưu bản Pi hiện có.
- Chỉ verdict PASS cho bug transient/resume đã chứng minh; yêu cầu "triệt để nhiều ngày" cần quan sát khi lỗi kéo dài tái phát. Nếu không xác định/khắc phục phần đó, REVIEW ghi `CHANGES_REQUIRED` cùng blocker thay vì hứa suông.

## Rủi ro

- Capture đang sạch ngẫu nhiên; smoke test ngắn không chứng minh ổn định nhiều ngày.
- Restart stream trong lúc người dùng bắt đầu nói có thể nuốt phần đầu; test phải giới hạn warmup theo xung đo được, không thêm trễ tùy tiện.

## Repair vòng 1

- Boot tại IP mới: monotonic journal +16.043s calibrate 42 RMS, +16.267s false voice 16190 RMS, +31.269s phát WAV nhiễu 474 KB; +31.365s false voice tiếp 16582 RMS. Xung kéo dài vượt flush 0,25s; một restart service sau đó không tái hiện, raw dsnoop sạch -77,09 dBFS. Không suy đoán boot và resume cùng nguyên nhân.
- Sửa thời lượng phrase bằng `time.monotonic()` để NTP nhảy không tạo duration 13933,5s trong 3,5s thật. Thêm guard rất hẹp cho PCM bão hòa kéo dài: log và không xuất WAV hỏng vào STT, reset capture có giới hạn; không lọc âm và không nuốt lời nói bình thường hoặc đỉnh ngắn. Test dòng dữ liệu bão hòa liên tục rồi sạch, speech sau recovery, giọng lớn đỉnh ngắn, và NTP nhảy. Chỉ hai file backend thuộc DeepSeek.

## Repair vòng 2

- DeepSeek chỉ sửa `Audio_service/audio_hardware.py`, `Audio_service/tests/test_adaptive_vad.py`: khi quality fault còn tồn tại qua lần tái hiệu chỉnh, không đưa noise floor/threshold nhiễu vào VAD; test bounded fault kéo dài rồi sạch và câu nói hợp lệ. Log thống kê raw/processed tại quality fault, không lưu PCM hoặc sửa ngưỡng guard khi thiếu bằng chứng.
- Codex chạy lại 52 local tests, 30 Pi tests, kiểm service và hash deploy; chỉ PASS cho nhánh đã tái hiện, nêu rõ thiếu bằng chứng ổn định nhiều ngày. Không đổi cấu hình ALSA/kernel và không nhận bừa mọi câu publish là lỗi.

## Repair vòng 3: gain và đo nền

- Evidence: `main.py` đã gọi `calibrate_noise()` trước `record_phrase()`; median 30 chunk sau settle 15 chunk. `feed_idle_chunk()` cập nhật RMS/ngưỡng mọi chunk lúc chờ; tests đã có noisy→quiet, steady step. Không thêm warmup trước từng câu vì có thể mất lời đầu. `test_mic_record.py` hiện chưa gọi calibration và không in ngưỡng.
- DeepSeek sở hữu `Audio_service/config.py`, `Audio_service/test_mic_record.py`, `Audio_service/tests/test_adaptive_vad.py`: đặt `MIC_GAIN=1.1` (tăng ~0,83 dB), script đo/in noise floor và ngưỡng trước 10 giây test; thêm regression cho gain và thích nghi nền ồn→im→speech, bảo toàn guard. Không sửa ALSA, main, Flutter, AI ADAM hoặc WAV lỗi cũ. Khi chạy script, dùng thư mục riêng để không ghi đè `test_record.wav` cũ.
- Codex chạy `D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest Audio_service/tests/test_adaptive_vad.py Audio_service/tests/test_audio_ack_protocol.py -q`, `python -m py_compile Audio_service/test_mic_record.py`; deploy đúng file đổi sau backup, chạy Pi regression và test thu thật. Thống kê peak/clipping và RMS nền/giọng, kiểm service. Không khẳng định cải thiện SNR hoặc hết nhiễu ngẫu nhiên: lúc 23:12 Pi lại log `raw_clip=2,15–3,12%` khi fault; 12 giây raw sau đó -69,5…-73,9 dBFS, clip 0%.
