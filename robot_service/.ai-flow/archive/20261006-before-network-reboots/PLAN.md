# PLAN - Giữ micro ổn định sau restart và lỗi stream

## Ownership, thứ tự

- Backend DeepSeek qua 9router: B1 `Audio_service/audio_hardware.py`, `Audio_service/tests/test_adaptive_vad.py`; B2 `Audio_service/main.py`, test phù hợp; B3 `Audio_service/asound.conf`, `Audio_service/alsa-mic-init.service`, `Audio_service/config.py`, `Audio_service/setup_alsa.py`, `Audio_service/tests/test_systemd_service.py`; B4 `Audio_service/sync_to_pi5.ps1`, `docs/microphone-noise-reduction.md`. Không có Flutter track; Codex chỉ planning, deploy, verification. File chung giữa batch sửa tuần tự.
- Không đổi `MIC_GAIN=1.1`, Mic Boost 10 dB, SoX 0.20, VAD, guard clipping, filter hiện tại, ALSA period/buffer/channel hay MQTT. Không thêm daemon/watchdog mới, không khẳng định loại hết nhiễu PCM thô.

## Cách sửa nhỏ nhất

1. Sau số lỗi `stream.read` liên tiếp có giới hạn, đóng stream lỗi, đặt `stream=None`, bỏ câu đang thu và trở về worker; lần thu tiếp mở lại, flush pop và calibrate nền. Reset bộ đếm sau chunk sạch; không lặp vô hạn hay gửi WAV nửa vời. Test lỗi liên tiếp, lỗi xen kẽ, hồi phục.
2. `microphone_worker` không chết vĩnh viễn nếu lần open đầu thất bại; retry có delay khi `running`, calibrate khi mở được. Test không spam và dừng khi stop.
3. Thay `card 2` capture/softvol, mixer init và playback output bằng ALSA ID `sndrpigooglevoi`, đã xác nhận bằng `amixer`/`aplay -L` trên Pi. Không đổi mức gain; installer và unit đồng bộ. Cập nhật IP deploy script thành `192.168.1.144`; tài liệu ghi kiểm tra config/runtime và giới hạn.

## Acceptance và verification

- `D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest Audio_service/tests/test_adaptive_vad.py Audio_service/tests/test_audio_ack_protocol.py Audio_service/tests/test_systemd_service.py Audio_service/tests/test_speaker_playback.py -q`; `D:/robot_service/AI ADAM/venv/Scripts/python.exe -m py_compile Audio_service/audio_hardware.py Audio_service/main.py Audio_service/setup_alsa.py`; `git diff --check`.
- Backup Pi từng file và `/etc/asound.conf`, `/etc/systemd/system/alsa-mic-init.service`; deploy đúng ownership; `systemd-analyze verify` hai unit; chạy Pi unittest và ALSA symbolic smoke. Restart init/audio có kiểm service active, Mic Boost 10 dB, profile động 16 kHz mono, log không lỗi. Giữ rollback rõ ràng.
- Không reboot Pi khi robot đang hoạt động. Không thể chứng minh không nhiễu vài ngày chỉ bằng test ngắn; lần fault thật cần log raw RMS/clip để chẩn đoán tiếp.

## Evidence và rủi ro

- 6/10/2026 Pi `/etc/asound.conf` khớp repo; card 2 hiện đúng, `NRestarts=0`, profile động 11318 byte, ALSA Mic Boost 10 dB. `record_phrase` hiện `continue` mãi sau lỗi đọc; worker trả về nếu open đầu thất bại nhưng process vẫn active. Advisor live `deepseek-flash` xác nhận rủi ro index/startup; Codex đối chiếu source/thiết bị.
- Đổi ALSA config trên Pi có thể cắt mic/loa nếu ID sai; backup và test tên card trước khi restart, rollback nếu smoke lỗi. Test nghe và STT dài ngày cần người dùng xác nhận.
