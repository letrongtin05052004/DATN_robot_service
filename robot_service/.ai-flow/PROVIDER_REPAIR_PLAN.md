# Provider repair — 15/10/2026

## Evidence và scope

DeepSeek localhost20128 models200 nhưng inference timeout; cả ds/deepseek-chat và ds/deepseek-v4-flash lỗi. Probe upstream chính thức bằng credential provider runtime hiện có: models200, inference15s timeout, chưa xác định nguyên nhân upstream. Không copy credential vào repo hoặc tráo khóa coding/runtime. Edge7.2.8 lỗi403; isolated7.3.1 thành công12384bytes. Qwen2.5:3b chạy2.3s nhưng done_reason=length/eval_count120/default120; Azure200/valid.

DeepSeek planning advisor đã gọi nhưng không trả trước timeout49s, fail-open theo skill; không coi advisory cũ là mới. GPT tự khảo sát source. Gemini trước đưa đường dẫn giả định nên không dùng làm source evidence.

## Ownership / thứ tự

1. GPT chỉ artifacts/config vận hành và điều phối, không application edits. Bảo lưu snapshot source trước coding.
2. Gemini owner `AI ADAM/src/config.py`, `AI ADAM/src/assistant.py`, `AI ADAM/requirements.txt`: default local prediction512 thay120; tôn trọng env override; giữ final response metadata của hai answer chains, chặn done_reason length trước khi text được phát/ghi domain memory, trả lời hoàn chỉnh yêu cầu chia câu hỏi thay vì câu dở. Không nuốt lỗi khác; không thêm retry vô hạn. Không đổi social chains/identity/timer/guard. Pin Edge7.3.1 đã probe tốt; Azure primary giữ nguyên. Không nâng package không liên quan.
3. DeepSeek support owner file mới `AI ADAM/tests/test_provider_completion.py`, sau Gemini bàn giao: kiểm parser stop/length/empty metadata, streamed final metadata, override config qua subprocess cô lập, local fallback không trả hoặc nhớ partial, fake cloud fail và fake local truncated. Không weaken existing tests. Nếu DeepSeek executor thật không kết nối, ghi blocker; không giả danh kết quả.
4. GPT operator nâng đúng Edge trong venv sau isolatedprobe; xác minh dependency/test. GPT kiểm thêm tuyến DeepSeek với request bounded, không tăng timeout mù hoặc chuyển model không được chứng minh. Chỉ thay endpoint/model runtime khi chứng minh route mới hoạt động; nếu upstream không đáp phải báo chưa clear, không nhận fallback là DeepSeekPASS.
5. GPT tự focused/full backend và live provider probe không TTS playback; Gemini review evidence read-only. Không sửa ứng dụng trong verification. Bản đang chạy cũ không được coi đã nạp; chưa restart để tiếp tục E2E trong lượt này.

## Acceptance

Operator rollout sau verification: khi full tests và real API replay đạt, cho phép reload riêng backend idle để áp bản sửa theo yêu cầu fix vận hành; kiểm lại health/tablet. Không dừng MQTT/Vision/audio hoặc phát sound/E2E. App/Pi code không đổi.

Amendment sau probe: DeepSeek real replay đã hit finish_reason=length ở512tokens. Các probe1024/1536 dừng bình thường; chọn1024headroom, không nâng vô hạn. Gemini thêm source default `DEEPSEEK_MAX_TOKENS`256→1024, GPT cập nhật giá trị runtime .env512→1024. Giữ reject length và timeout30s, không đổi model/endpoint hoặc credential. Timeout tạm thời đã hết ở probe6–7s, không gọi đó là đã sửa được upstream.

- Edge7.3.1 probe tạo audio hợp lệ; Azure vẫn200/valid, không phát loa.
- Local max512 mặc định, env override nguyên. done_reason length không lọt partial ra ngoài hoặc domain memory; stop và metadata thiếu giữ behavior. Full tests không regression.
- DeepSeek chỉ PASS khi inference thật trả nội dung và finish_reason hợp lệ; models200/TCP không đủ. Phân biệt clienttimeout/upstream, tuyệt đối không ghi keys.

## Validation repo root

`$env:PYTHONPATH='D:/robot_service/AI ADAM;D:/robot_service/AI ADAM/src'`

`& 'AI ADAM/venv/Scripts/python.exe' -X utf8 -m pytest 'AI ADAM/tests/test_provider_completion.py' 'AI ADAM/tests/test_llm_router.py' 'AI ADAM/tests/test_scope_routing.py' 'AI ADAM/tests/test_deepseek_tts_delivery.py' -q -rs`

`& 'AI ADAM/venv/Scripts/python.exe' -X utf8 -m pytest 'AI ADAM/tests' -q -rs`

Probe: `artifacts/e2e_live_20261015/diagnose_providers.py`, `probe_edge_version.py`, `probe_upstream.py`; không playback. Nếu DeepSeek upstream vẫn timeout, report CHANGES_REQUIRED cho provider readiness, không chốt clear toàn bộ.
