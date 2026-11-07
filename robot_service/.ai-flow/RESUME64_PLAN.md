# repair64 — ownerless idle, không đổi phiên có chủ

## Context và phân công

Advisory live `5bdf2a7e-8ff3-468c-8c50-e850e0187f08`, deepseek-flash, 1301 tokens, stop, không truncation; `.ai-flow/DEEPSEEK_REPAIR_ADVISORY.json`. GPT đối chiếu manager/state/backend: close hiện dùng owner-missing kể cả ownerless. `stream_answer` còn gọi legacy `is_expired`; loop xử lý query đồng bộ nên chỉ quan sát busy ở đầu loop không đủ.

DeepSeek sở hữu `AI ADAM/src/conversation/session_state.py`, `session_manager.py`, `AI ADAM/robot_backend.py`, test mới `AI ADAM/tests/test_ownerless_idle_20261017.py`. Chỉ cập nhật setup clock/reason của test ownerless cuối `tests/test_owner_presence.py` theo chính sách mới; giữ toàn bộ owner-bound assertions. GPT docs/tooling/validation; Gemini read-only sau DeepSeek. Không Flutter track.

## Thiết kế tối thiểu và acceptance

- Clock monotonic ownerless riêng, bắt đầu từ mở phiên. Idle >=45 hết phiên; <45 giữ. Wall-clock nhảy không ảnh hưởng. `is_expired` ownerless phải dùng cùng clock/policy, không xóa phiên giữa xử lý.
- Activity hợp lệ/touch/add_message refresh clock; processing/thinking/speaking/claimed hoặc pending query/current audio ngăn hết phiên. Khi công việc kết thúc, kể cả failed/cancel, bắt đầu 45 giây rảnh mới. Không refresh ở mỗi vòng rảnh, face, stale ACK, legacy HTTP audio bytes.
- `step_run_loop` dispatch đồng bộ: phải đánh dấu busy trước dispatch và dùng finally kết thúc cho đúng session ID; không dựa riêng quan sát busy ở vòng kế tiếp. Nhánh không query vẫn cập nhật trạng thái busy/idle của pending audio thật. Không poll tạo keepalive giả.
- Method ghi activity/busy nhận expected session ID để completion cũ không gia hạn phiên mới; không tạo phiên khi ghi activity. Atomic expiry recheck dùng policy mới; reset xóa clock/busy. Không cần đổi ACK handler nếu trạng thái segment hiện tại đủ.
- Owner-bound giữ nguyên timeout từ mất đúng owner, freshness/epoch/no latebind/identity/privacy. Busy chỉ defer close như trước, không reset owner absence.
- Giữ nguyên transcript, guard/source, IPA, gains0.6, mic1.1/VAD, reminder5s. Không đổi provider ở batch timer. Chú thích `ponytail:` nếu có giới hạn có chủ đích.

## Validation

DeepSeek và GPT chạy từ `AI ADAM`:

`D:/robot_service/AI ADAM/venv/Scripts/python.exe -X utf8 -m pytest tests/test_ownerless_idle_20261017.py tests/test_owner_presence.py tests/test_clarify_delivery.py tests/test_session_transport_20261017.py tests/test_round2_session_retention.py -q --tb=short`

Test mới dùng fake monotonic: boundary45, wall jumps, activity refresh, processing >45, synchronous dispatch success/error/cancel, pending audio terminal played/failed, stale session completion, no-query repeated idle/face/staleACK, atomic recheck/reset, bound owner still expires after absence despite activity. Không sleep thật trong unit.

GPT cuối chạy `python -X utf8 -m pytest tests -q --tb=short --junitxml=../artifacts/session_context_20261017/pytest_resume64.xml`, rồi Audio tests và physical mới. Unit PASS chưa đóng ASR/sync/matrix; không complete/nạp bản cuối khi còn fail.
