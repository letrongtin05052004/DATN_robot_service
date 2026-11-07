# E2E lần 1 — tiếp tục ngày 2026-10-13

Yêu cầu hiện tại thay phân công cũ trong REQUEST/PLAN: GPT đọc và tóm tắt dự án; Claude xây dựng phương án; Gemini sở hữu toàn bộ backend, kể cả Audio_service và backend tests; DeepSeek coding ngoài backend theo PLAN; Codex và Gemini kiểm logic/E2E, gửi lỗi chưa đóng lại Claude.

- Nguồn đầu vào: `docs/test_E2E_la1.md`. S1 guard chặn khẳng định thể chế thiếu nguồn; S2 mất packet đuôi “và vì sao”; S3 địa chỉ giáo vụ đạt trong điều kiện thử.
- Không hạ guard, tự duyệt nguồn PENDING_REVIEW, đổi gain/mic/routing/MQTT/VAD 180 RMS hoặc sửa README.
- Bảo toàn workspace đang có nhiều thay đổi. Coding agents chạy tuần tự; khảo sát chỉ đọc được chạy song song.
- Không coi unit test, injected query hoặc giọng tổng hợp là PASS E2E người thật. Giữ evidence session/turn/raw STT/alternatives/confidence/answer/audio ACK/subtitle.
- Không deploy tự động nếu kế hoạch chưa duyệt; quyền vận hành để kiểm tra không bao gồm tự duyệt dữ liệu thể chế.
- Chỉ complete khi có đủ evidence mới cho S1/S2/S3; thiếu người nói trực tiếp hoặc nguồn chính thức phải báo rõ blocker.
