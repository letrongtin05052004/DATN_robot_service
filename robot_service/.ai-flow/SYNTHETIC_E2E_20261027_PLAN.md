# Synthetic acoustic E2E – 27/10/2026

Phạm vi người dùng: GPT điều phối cùng Gemini và DeepSeek; tự tạo giọng để Adam nghe và trả lời. Nguồn phát **loa Pi** theo đính chính mới nhất. Không test tự hành. Chỉ kết thúc khi hai case trên bản cuối có evidence PASS; không đánh đồng synthetic với giọng người thật hoặc nghiệm thu mọi môi trường ồn.

## Phân công

- GPT: khảo sát system role/DB/runtime, viết harness `tools/synthetic_adam_e2e.py`, chạy acoustic, đối chiếu evidence, tổng hợp verdict; áp dụng sửa khi agent không có công cụ.
- DeepSeek: review backend routing/grounding, góp ý sửa có evidence. Agent không có shell/filesystem, không tuyên bố đã sửa/chạy test.
- Gemini: review tiêu chí và evidence caption/viseme/ACK/content theo context được gửi. Agent không có shell/filesystem, không coi tư vấn là kiểm thử độc lập.
- Source sửa tuần tự, không có hai coding agent ghi cùng file. Hồ sơ G01–G12 lịch sử giữ riêng.

## Case

1. `Adam ơi, ngành Công nghệ Kỹ thuật Cơ khí học trong bao lâu? Trả lời một câu.` Expected: actual Qwen local generation, verified SQLite major source, 4,5 năm; không dùng DeepSeek cho answer.
2. `Adam ơi, so sánh điều khiển vòng hở và điều khiển vòng kín. Trả lời hai câu ngắn.` Expected: noDB in-role cơ khí/tự động hóa; DeepSeek thật, không fallback; open-loop không feedback, closed-loop dùng feedback; không bịa thông tin riêng IUH.

## Acceptance thực thi

- Giọng nữ Hoài My Azure tổng hợp, chuyển WAV16k mono gain0.7, SCP sang Pi, `aplay` trực tiếp symbolic ALSA card. Không phát input qua robot/audio/output vì mic sẽ tự mute.
- Audio-service mic thật thu, MQTT input được observer nhận và lưu WAV. Không inject query/face/ACK. Không đổi gain/VAD hoặc bật loopback-test sensitivity.
- Câu hỏi được STT chấp nhận đúng ý; log route đúng local/deepseek; nội dung reviewer đối chiếu DB/system role.
- Audio trả lời thực sự publish; mỗi message_id có queued/playing/played. Không error/fallback bị bỏ qua.
- Mỗi subtitle Azure native words+visemes và hash khớp đúng MP3; tablet thật log timed playback + Subtitle completed theo cùng ID; WS mouth true/false.
- Camera/MQTT/backend hoạt động, dịch vụ phục hồi sau restart. Không chốt uptime dài, human acoustic quality hay SLO chưa đo từ hai case này.
- Lưu mọi lần FAIL/cancel, không thay assertion để tô PASS. Đánh giá lại bản cuối sau sửa.

## Failure đã tìm thấy và sửa

- Offline probe Qwen có thể trộn duration thạc sĩ khi context trả mọi ngành: filter exact một tên ngành trước acceptance, giữ câu list/compare/multiple majors. Regression phân biệt đại học/thạc sĩ.
- ensure_schema cập nhật updated_at bộ môn mỗi lần đọc: seed existing department dùng ON CONFLICT DO NOTHING; regression giữ timestamp. Chưa sửa business facts.
- Cloud repeat ambient phrase bắt đầu trước câu thử bị gộp: harness reset audio-service production trước từng independent case; không thay detector thresholds.

## Evidence

`.ai-flow/artifacts/synthetic_e2e_20261027/`: local_1 nguồn laptop đã hủy NOT_ACCEPTED; local_2/cloud_1 PASS trên Pi; local_3 PASS sau filter; cloud_2 pending/failed noisy acquisition. Final trials tiếp tục serial.

## Kết thúc

local_4 và cloud_4 PASS trên application source cuối. 69 regression PASS; exact health/observer checks và DB audit PASS. cloud_2 giữ CHANGES_REQUIRED, local_1 NOT_ACCEPTED. Kết luận và giới hạn trong SYNTHETIC_E2E_20261027_REPORT.md; machine summary artifacts/synthetic_e2e_20261027/final_summary.json.
