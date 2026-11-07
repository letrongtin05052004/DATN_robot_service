# repair114 — nối nhánh initial vào callback thật, bỏ hàm trùng

113focused2FAIL152PASS: DeepSeek tạo `_get_listener_initial_context` riêng nhưng listener chỉ gọi `_get_listener_correction_context`, nên nhánh mới không tới. Không đổi wiring/API hoặcgọicallback thứhai. Khôngdeploy113.

DeepSeek ownership vẫn2file, Gemini review, Codex kiểmđộc lập. Sửa nhỏ nhất:
1. XÓA toàn bộ method mới `_get_listener_initial_context` (khoảng2367–2419), không để scaffolding. Trong method đangđượcdùng `_get_listener_correction_context`, NGAY SAU actualsid/snapshot/transcript validation và TRƯỚC `token_text = speech_ctx.extract_correction_token(raw)`, chèn duy nhất phần head/guard/return của initial. HeadNone hoặc canonical thì TIẾP TỤC correctionflow cũ, không earlyreturn làm hỏngcorrection. Headnoncanonical thì rejectraw/security/independentofftopic/blocked/social và returninitialactualsid/count. Khôngcopylock/token/snapshotlogic vì đã có phía trên.
2. Listener113: giữ before/afterguards. Reject `initial` kèmheard_term (modes không trộn). Rút nhánhappend hiện tại: detector đã chấp nhận list gồm cả dict vàstring; phải đưa nguyên existingalternatives vào combinedcheck, khônglọcstring làm mấtconflictingproposal. Existinglist copy trướcappend; Googleprimary/confidence/raw giữnguyên. Không tạo helper/abstraction mới.
3. Duplicate transcript kiểm cho cả dict/string; nếuhai detector proposalkhôngthốngnhất thì khôngappend. Giữ correction candidatepath109 đúng nguyênhànhvi. Runmanifestfocused, khôngsửaoracles.

AllG01–G12OPEN. CònAIdeletion/SCADA/Python/noisematix/longmemory/sync; khôngclaimclear100%. BackendOFF, MQTT/audio giữ, hai0.65/mic1.1.
