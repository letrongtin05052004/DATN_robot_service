# GPT phản chứng repair64 — CHANGES_REQUIRED

## Phản chứng 64D — phân loại owner sai

GPTcheck6 FAIL với owner_candidate hợp lệ thực sự. `start_session` khởi tạo ownerless_idle_since_mono cho CẢ bound/unbound. Vì vậy predicate `getattr(current_state, ownerless_idle_since_mono, None) is not None` không phân biệt ownerless. Nó đổi hành vi timeout phiên có chủ trái quyền user.

Sửa đúng ONE predicate thành `current_state is not None and not current_state.owner_bound`. Test DeepSeek `test_owner_bound_timeout_segment_keeps_pending_busy` hiện không bind owner mà xóa clock thủ công trên ownerless, không mô phỏng runtime. Thay setup bằng start_session(owner_candidate valid identity/status/face_count=1/epoch/freshcapture,now_wall=1000), assert owner_bound, không xóa clock. Giữ busy/pending assertion và thêm absent46s vẫn defer vì timeout đúng policy cũ. Không thay test GPT để né. Sau sửa chạy6GPTchecks + fullsuite.

## Phản chứng 64C và bổ sung timeout

GPT 4checks đầu PASS. Check5 mới FAIL: current segment status=timeout sau bounded wait, không thinking/speaking/_playing_segments vẫn giữ ownerless mãi. `camera_server.wait_for_turn_audio_playback` lines400–408 thực sự ghi timeout sau khi chờ, backend cuối lượt clear speaking/mouth; loop hiện xem timeout như pending vĩnh viễn. Chỉ ownerless: timeout là delivery failure đã kết thúc bounded wait, không phải actual audio flight; không count nó pending khi không busy/playing. Owner-bound giữ semantics cũ, played ACK vẫn không được giả. Append test ownerless timeout expiry và bound timeout behavior unchanged.

Migration đúng API test: ownerless receipt positive ở test mới thiếu kind; thêm kind=stt_receipt vào fixture event, giữ assertion touch once và active. Các negative final/stale dùng kind tương ứng để thực sự kiểm. Legacy tests/test_conversation_session.py::test_session_idle_timeout thay wall input bằng ownerless_idle_since_mono=100 và now_mono119.9/120, giữ ngưỡng20 và False/True; wall clock không còn hợp đồng ownerless. Ownership chỉ method đó, không sửa test khác.

## Phản chứng 64B

Executor áp edits nhưng 4 regression FAIL: sync dispatch busy_count thành2, finally để lại1; repeated clarify clock không expire do latch rơi rớt; legacy feedback stub thiếu touch. Source còn touch MỌI text feedback, trái yêu cầu receipt-only.

64C: dùng MỘT busy lease cho dispatch và observed latch của cùng session, không tăng đôi. Khi dispatch finally kết thúc, release lease đúng captured session và clear latch nếu còn cùng session; loop sau bắt lại pending audio/busy thật trước expiry nếu còn. Không để error/cancel kẹt busy_count. Giữ test yêu cầu count1 trong dispatch/count0 sau sync completion. Receipt chỉ event.kind == stt_receipt; stub _ManagerStub thêm touch no-op/record nếu cần để interface khớp, giữ nguyên mọi UI assertions và thêm assertion receipt-only. Ownership bổ sung tests/test_stt_latency_feedback.py CHỈ stub touch, không làm yếu assertions. Không đổi manager đã đúng hoặc xóa test đỏ.

Executor báo test hẹp PASS nhưng chưa đủ acceptance. GPT chạy độc lập:

`D:/robot_service/AI ADAM/venv/Scripts/python.exe -X utf8 -m pytest artifacts/session_context_20261017/review_resume64.py -q --tb=short`

4 FAIL: ownerless thinking-only/speaking-only/pending query 120s rồi rảnh đóng ngay; stt_receipt đúng session tại44s, STT đang chạy, loop46s đóng. Không phải physical verdict.

Sửa tối thiểu backend: busy quan sát phải gồm is_busy hoặc has_pending_query hoặc has_pending_audio, dùng session-scoped latch begin/end như audio hiện tại; không refresh mỗi idle tick. Dispatch finally giữ nguyên. stt_receipt hợp lệ hiện có guard current token+active+notbusy: touch(expected_session_id) trước UI send, không refresh stale token/idle/synthetic UI finals. Không tạo session, không đổi source/mic/VAD/owner-bound policy. Receipt là gói speech thật đã qua production threshold, không fakekeepalive.

DeepSeek chỉ backend và append tests test_ownerless_idle_20261017.py trong batch tiếp. Bổ sung negative stale receipt/new session/busy/no-face packet không có token; current terminal played/failed rồi44.999/45; idle loop/face không refresh; observer external busy và sync dispatch không double count. Không sửa GPT phản chứng để chuyển xanh.
