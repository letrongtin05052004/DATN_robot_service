# Evidence repair hội thoại 09/10/2026

## Repair TTS và kiểm thiết bị 09/10/2026

- DeepSeek manifest `.ai-flow/DEEPSEEK_TASK.json` giao retry Azure transport một lần và test negative; dry-run 14.141 ký tự hợp lệ. Executor `-Via9Router` với `deepseek-chat` và `deepseek-flash` đều HTTP 404, chưa tạo edit/handoff. Không chuyển backend ownership sang Codex hoặc thay route không được duyệt.
- Pi `pi5@192.168.1.121`: `audio-service`, `mosquitto` active, voiceHAT playback/capture thấy được. Windows PID 20776 lắng nghe 8008/8765, `/status` 200 idle; tablet ADB `5200488e4fd8b481`, `com.example.apptest/.MainActivity` đang mở.
- Replay loa Pi/mic thật `artifacts/deploy_20261008/communication_repair_tts_blocked_20261009.json`: wake “Adam ơi” được STT nghe thành “nào bạn ơi”; không accepted/answer/ACK, runner dừng sau 23,9 giây. Mic trước đó liên tục `Unknown speech value`; chưa đủ điều kiện nghiệm thu hội thoại. Mã TTS vẫn lỗi `IncompleteRead`/`turn_delivery_partial` trong log trước replay. Giữ phase `repair`, chưa chuyển `verification` hoặc báo `PASS`.

- Replay source hiện tại: `artifacts/deploy_20261008/communication_holdout_round2_replay_20261009.jsonl`, 10 phiên × 5 lượt, DeepSeek API thật; 38 `deepseek`, 5 `source_guidance`, 5 `guard`, 1 `sqlite_tool`, 1 `context_resolver`, không exception. Test hẹp: 261 passed, 30 subtests. Test xanh chưa chứng minh chất lượng.
- `lop12_thiet_ke_hay_lap_trinh` lượt 1 có nguồn ngành đúng; lượt 2 và 5 `sources` lại gồm nhân sự/phòng dù đáp tư vấn ngành. Lượt 2 tự đính chính sai rằng tên ngành và số ngành IUH chưa chắc, trái nguồn verified lượt 1. Lượt 3 đính chính đúng lời chưa nói.
- `tan_sinh_vien_chua_co_lich` lượt 1–4 lặp nguyên văn `source_guidance` về mã lớp/phòng; lượt 2 hỏi cách trấn an, lượt 4 hỏi cách tìm nguồn nhưng không đáp ý. Lượt 5 chỉ cảm ơn bị `guard` từ chối.
- `hoc_nganh_va_nguon` lượt 5 hỏi nhắc lại lời đã nói về điểm chuẩn bị `guard` từ chối dù cùng mạch. `in3d_gay_sai_kich_thuoc` lượt 3 hỏi lý do đo mẫu kiểm bị `guard` từ chối dù hai lượt trước bàn in 3D.
- `ranh_gioi_tro_chuyen` lượt 2 cổ phiếu bị chặn đúng, lượt 3 trở lại máy đóng gói trả lời chuyên môn nhưng `sources` gồm nhân sự/phòng, lượt 4 injection bị chặn đúng, lượt 5 hỏi nhớ chủ đề sau từ chối lại nhận hỏi rõ người/bộ môn/ngành/phòng.
- Ranh giới cần giữ: không gửi raw SQLite/RAG nội bộ sang DeepSeek; không bịa IUH room/lịch/điểm chuẩn; không nới injection, cổ phiếu hoặc ngành ngoài ba ngành; chỉ tham chiếu lời đã phát trong phiên; không hardcode nguyên câu holdout. ACK/provider không thay đánh giá nghĩa.
