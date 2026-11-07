PASS

# Verification — reboot và IP động (2026-10-06)

- Ba lần `sudo -n reboot` tuần tự: boot ID `12563606-3265-431d-9360-7852dd8c8ced`, `32576911-3d89-4a7a-89b0-0f03b8b36d8d`, `122c8f34-fcf9-4650-82f6-11da31d68e7d`. Sau mỗi lần, SSH strict qua `pi5.local`, capture 16 kHz mono PCM16, Mic Boost 10 dB, SoX profile/noisered 0.20, bốn service active, `NRestarts=0`. Sau vòng cuối xác nhận `MIC_GAIN=1.1`, denoise bật và `/etc/asound.conf` khớp source.
- `ssh -4` với `HostKeyAlias=robot-pi5`, repo `.ssh_known_hosts`, `StrictHostKeyChecking=yes` vẫn kết nối vòng cuối; Wi-Fi `THINO COFFEE`, IP `192.168.1.144`. `scp` file tạm qua alias strict đã PASS; không chạy sync toàn bộ, tránh ghi đè Pi.
- `D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest Audio_service/tests/test_systemd_service.py Audio_service/tests/test_adaptive_vad.py Audio_service/tests/test_audio_ack_protocol.py -q`: **88 passed, 6 subtests passed**.
- PowerShell parser `Audio_service/sync_to_pi5.ps1`: 0 lỗi. `git diff --check -- Audio_service/sync_to_pi5.ps1 Audio_service/tests/test_systemd_service.py`: PASS. Tài liệu mới là file chưa tracked, đã đọc trực tiếp.
- `git diff --check` toàn repo báo whitespace ở `AI ADAM/src/voice_listener.py:270`, thay đổi ngoài ownership task này; không sửa file đó. Không thấy lỗi whitespace trong diff thuộc task.
- Giới hạn: cả ba vòng vẫn cùng Wi-Fi và IP, chưa test chuyển mạng/IP thật hoặc soak nhiều ngày. mDNS chỉ dùng được cùng LAN multicast; mạng mới cần credentials, khác LAN cần VPN/tunnel. Không thể cam kết hết nhiễu PCM ngẫu nhiên hay uptime tuyệt đối.
