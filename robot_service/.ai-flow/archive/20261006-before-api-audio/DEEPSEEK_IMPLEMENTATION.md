# DeepSeek backend implementation

- Trạng thái: `ready_for_antigravity`
- Task: Docs-only follow-up: update docs/microphone-noise-reduction.md to use pi5@pi5.local instead of fixed IP, record three real sequential sudo -n reboot checks on 2026-10-06 with distinct boot IDs 12563606-3265-431d-9360-7852dd8c8ced, 32576911-3d89-4a7a-89b0-0f03b8b36d8d, 122c8f34-fcf9-4650-82f6-11da31d68e7d. Every boot: SSH strict via pi5.local, THINO COFFEE Wi-Fi and same 192.168.1.144 IP, four services active, audio NRestarts=0, Mic Boost 10 dB, 16 kHz mono PCM16 capture, dynamic SoX profile/noisered 0.20. Final boot: /etc/asound.conf matches source, MIC_GAIN=1.1, denoise enabled. Give Windows SSH example using -4 -o HostKeyAlias=robot-pi5 -o UserKnownHostsFile=D:/robot_service/.ssh_known_hosts -o StrictHostKeyChecking=yes pi5@pi5.local. Repo pins verified key; global pi5.local key differs and must not be deleted or bypassed. mDNS same multicast LAN only; other Wi-Fi/IP change and multi-day soak not tested; new Wi-Fi needs credentials and cross-network requires VPN/tunnel. Preserve audio guidance; no 100% guarantees. Edit only docs, Vietnamese.
- Vòng thực hiện: 1

## File đã thay đổi
- `docs/microphone-noise-reduction.md`

## Tóm tắt
- Cập nhật docs/microphone-noise-reduction.md sang pi5@pi5.local, thêm bằng chứng ba lần reboot thật ngày 2026-10-06 với boot ID riêng, ví dụ SSH Windows dùng host key alias repo, và ghi rõ giới hạn mDNS/Wi-Fi/VPN.

## Kiểm thử
- `.> D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest Audio_service/tests/test_systemd_service.py -q`: PASS (exit 0)
