# ADAM — kết quả kiểm thử giọng tổng hợp 27/10/2026

**PASS phạm vi hai case synthetic acoustic. Nguồn phát câu hỏi là loa Pi, mic Pi thu thật.** Không dùng loa laptop, không inject query/face/ACK. Giọng nữ Azure Hoài My đặt câu hỏi; ADAM trả lời bằng giọng Azure Nam Minh qua loa Pi.

## Kết quả cuối trên source đã sửa

| Case | Provider thực tế | Nội dung | Verdict |
|---|---|---|---|
| local_4: ngành Công nghệ Kỹ thuật Cơ khí học bao lâu | Qwen local | “Ngành Công nghệ Kỹ thuật Cơ khí học trong 4,5 năm.” Khớp SQLite row1; không dùng DeepSeek trả lời | PASS |
| cloud_4: so sánh điều khiển vòng hở/vòng kín | DeepSeek cloud | Vòng hở không dùng phản hồi; vòng kín dùng cảm biến phản hồi để hiệu chỉnh sai số. Không gửi context nội bộ, không fallback | PASS |

Evidence: `artifacts/synthetic_e2e_20261027/local_4/` và `cloud_4/`. Mỗi thư mục có question WAV/MP3, microphone WAV thật, output MP3, events.json có elapsed_s, backend.log, tablet.log, screenshot, pi_audio.log, pi_health.log, answer.txt, result.json. cloud_4 đủ 18 assertions; local_4 đủ 17 assertions và kiểm riêng không observer_error. local_4 nhận 472 gói vision, cloud_4 nhận 771.

Mỗi message_id trả lời có queued/playing/played; từng đoạn có Azure native words+visemes và SHA256 khớp MP3; tablet ghi timed playback và Subtitle completed; WS có mouth active true/false. Screenshot cloud_4 được kiểm tra: app online, phụ đề tiến dần “Điều khiển vòng hở ra lệnh”. Các kiểm tra này chứng minh chức năng/timeline logic, chưa đo độ lệch nghe-nhìn vật lý độc lập.

## Sửa và kiểm chứng

- Retrieval lọc ngành theo một canonical title duy nhất, tránh nhầm 4,5 năm Kỹ sư với 1,5–2 năm thạc sĩ. Giữ context rộng cho list/compare/multiple titles; tests kiểm source IDs có dấu/không dấu.
- Department seed đổi ON CONFLICT sang DO NOTHING, tránh cập nhật updated_at khi chỉ khởi tạo schema.
- Harness reset audio-service trước từng lượt độc lập để tránh câu ambient đã bắt đầu trước prompt. Không đổi production VAD/gain, không bật ADAM_AUDIO_LOOPBACK_TEST. Đây không phải sửa toàn bộ khả năng nghe trong môi trường ồn.
- **69 regression tests PASS**: test_retrieval_source_policy, test_task_d_retrieval, test_task_h_retrieval, test_task_h_schema_workflow. Log final_regression_tests.log. Scoped git diff --check PASS.
- DB audit cuối: business fields và logical FTS rows bằng baseline khi bỏ updated_at; bo_mon giữ nguyên toàn bộ rows/timestamps qua restart cuối. Hash DB từng đổi do timestamp cũ và FTS rebuild; internal FTS data/idx khác baseline. Không khẳng định DB bytes bất biến. Chi tiết final_database_audit.json và database_business_comparison.json.
- Backend/Ollama laptop active+enabled; audio-service/adam-vision/mosquitto Pi active+enabled. Kiểm cuối Pi throttled=0x0, nhiệt độ 62,6°C. Test restart dịch vụ; chưa test reboot toàn máy hoặc soak dài.

## Lịch sử giữ nguyên

- local_1: NOT_ACCEPTED, nguồn laptop, hủy sau đính chính; không tính PASS.
- local_2/cloud_1: PASS qua Pi trước patch cuối.
- local_3: PASS sau retrieval filter.
- cloud_2: CHANGES_REQUIRED, mic gộp ambient trước prompt, STT không nhận đúng; evidence giữ nguyên.
- cloud_3: PASS sau fresh mic + schema fix.
- local_4/cloud_4: PASS trên application source cuối. Harness thêm observer-error/exact-health assertion sau khi local_4 khởi chạy; bằng chứng local_4 được kiểm riêng cho cả hai điều kiện.

## Phối hợp và giới hạn

GPT điều phối, sửa code, chạy thiết bị và đối chiếu evidence. Gemini review tiêu chí/tablet/timing; DeepSeek review retrieval/backend và comparison cues. Hai subagent không có shell/filesystem; review theo context do GPT cung cấp, không phải kiểm thử thiết bị độc lập. Review lưu tại SYNTHETIC_E2E_20261027_GEMINI.md và SYNTHETIC_E2E_20261027_DEEPSEEK.md.

Hoàn tất hai case synthetic functional đã yêu cầu. Không suy diễn sang tự hành, giọng người thật/đa vùng miền, môi trường ồn, barge-in, physical audiovisual latency SLO hoặc độ bền sau mất điện. G01–G12 lịch sử không được đóng bằng báo cáo này.
