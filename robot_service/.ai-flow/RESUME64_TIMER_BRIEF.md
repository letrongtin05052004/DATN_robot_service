# Context repair64 — timer ownerless

User đã cho phép: chỉ ownerless hết sau 45 giây idle thực, không tính processing/playback. Owner-bound giữ 45 giây vắng đúng owner; reminder5s/gains0.6/mic1.1/VAD/identity không đổi.

Source spot-check:
- `src/conversation/session_state.py`: started_at_mono, last_activity_at (wall), owner_bound, owner_missing_since_mono; clear_sensitive_memory xóa transcript và identity.
- `src/conversation/session_manager.py`: start_session ownerless đặt missing=started_at_mono; không latebind. touch chỉ wall timestamp. add_message gọi state.touch. is_owner_absent_expired(297–319) dùng monotonic missing cho cả ownerless/owner-bound. try_expire_owner_absence recheck dưới RLock rồi xóa phiên. Owner-bound freshness/epoch validation không được đổi.
- `robot_backend.py:2265–2368` step_run_loop claim_voice_query, đọc busy thinking/speaking, mở phiên khi active transition. Hiện gọi is_owner_absent_expired trước khi tính pending query/audio. Defers close khi busy/queue/audio, nhưng khi hết busy vẫn timeout ngay từ mốc đầu phiên. try_expire_owner_absence là quyết định atomic cuối.
- Backend cuối lượt ~2210 touch nếu active và delivery thành công. Không đủ cho failed/cancel và không có monotonic idle ownerless. `_last_interaction_time` ở step loop dành sleepy emotion, luôn refresh khi conversation_active, KHÔNG dùng làm timer phiên.
- `get_turn_segments()` terminal played/failed; `_playing_segments` giữ segment đang phát. ACK logic đối chiếu ID active, không gia hạn từ ACK không liên quan.

Vấn đề: ownerless bị đóng ngay sau lượt trả lời dài dù user chưa có 45 giây idle. Hướng nhỏ: monotonic idle clock riêng trong SessionManager, update từ activity thật và busy->idle runtime, recheck atomic; không refresh bởi face/idle loop vô điều kiện. Xem xét pending STT/query, reset/new session, failure/cancel, stale ACK, exactly45 và wall-clock jumps. Không thiết kế framework hay đổi public transcript.

Advisor chỉ triage rủi ro/điểm kiểm tra, không quyết scope/ownership/verdict. Source chưa gửi trực tiếp; các mốc trên GPT đã spot-check.
