# PLAN - mDNS an toàn và reboot test

## Ownership, phạm vi

- Codex xác minh host key Pi hiện tại qua SSH đã tin cậy, thêm alias logic `robot-pi5` vào `.ssh_known_hosts` của repo; không đụng `~/.ssh/known_hosts` đang chứa key khác cho `pi5.local`. Codex chỉ điều phối và verification.
- DeepSeek/9router backend: `Audio_service/sync_to_pi5.ps1`, `Audio_service/tests/test_systemd_service.py`, `docs/microphone-noise-reduction.md`. Thứ tự script + test, rồi docs sau evidence reboot. Không có Flutter track. Không đổi code audio, ALSA, gain, VAD, SoX, service, NetworkManager hay Wi‑Fi credentials.

## Thiết kế tối thiểu

1. Thay địa chỉ scp bằng `pi5.local`; dùng `HostKeyAlias=robot-pi5`, `UserKnownHostsFile` trỏ `.ssh_known_hosts` repo và `StrictHostKeyChecking=yes`. Không tự accept key hoặc bỏ kiểm host. Script chạy từ `$PSScriptRoot` thay vì phụ thuộc cwd nếu cần; không thay file list ngoài phần cần thiết.
2. Thêm test script không chứa IP cũ, dùng hostname và host key đã pin. Live smoke `ssh` và `scp` file tạm qua hostname với cùng options, đối chiếu nội dung; không chạy sync toàn thư mục để khỏi ghi đè code Pi.
3. Reboot Pi thật ba vòng tuần tự bằng `sudo -n reboot`; trước/sau mỗi vòng lấy boot ID, chờ Pi reconnect qua `pi5.local` (timeout hữu hạn). Kiểm `ssh` host key, Wi‑Fi, Avahi/SSH, ALSA/service active, `NRestarts`, Mic Boost 10 dB, `MIC_GAIN=1.1`, SoX 0.20, profile noise mới 16 kHz mono, capture WAV 16 kHz mono 1 giây, log fault. Dừng vòng nếu mất kết nối hoặc smoke FAIL. Không đổi Wi‑Fi network khi laptop không có đường trở lại.

## Acceptance, giới hạn

- Local `D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest Audio_service/tests/test_systemd_service.py Audio_service/tests/test_adaptive_vad.py Audio_service/tests/test_audio_ack_protocol.py -q`; `git diff --check`.
- Ba boot ID khác nhau sau ba reboot; service hồi phục và config đúng; `scp` qua mDNS/host key alias PASS. Backups từ stability còn tại `/home/pi5/Audio_service/.backup-stability-20261006/`; không ghi đè mẫu giọng.
- mDNS chỉ giải quyết IP đổi trên cùng miền multicast/LAN. Hai Wi‑Fi profile có autoconnect nhưng không kiểm mạng thứ hai nếu host không cùng mạng; Wi‑Fi mới cần credentials và SSH xuyên mạng cần VPN/tunnel riêng. Không thể hứa uptime tuyệt đối hoặc loại nhiễu PCM raw ngẫu nhiên qua ba reboot.

## Evidence ban đầu

- 6/10/2026 Windows `Resolve-DnsName pi5.local` trả `192.168.1.144` và IPv6 link-local; SSH với `HostKeyAlias=192.168.1.144` xác minh key cũ PASS. Global known_hosts `pi5.local` khác key, SSH strict trực tiếp báo `REMOTE HOST IDENTIFICATION HAS CHANGED`; không xóa key. Avahi, NetworkManager, ssh, ALSA/audio services enabled; `THINO COFFEE` và `TP-Link_FFB0_5G` autoconnect. Advisor `deepseek-flash` live xác nhận rủi ro.
