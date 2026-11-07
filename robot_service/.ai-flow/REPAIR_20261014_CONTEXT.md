# Technical Context Brief — annotation1,14/10/2026

User: GPT review/tóm tắt → Claude kế hoạch cụ thể → Gemini chính backend, DeepSeek hỗ trợ backend/coding → GPT+Gemini review/test. Thay ràng buộc cũ không giao backend cho DeepSeek; coding tuần tự, một owner ghi mỗi batch. Không Muse. Giọng người thật deferred.

## Luồng và evidence

Pi speaker/mic → MQTT → voice_listener analyze/repair → robot_backend → session/context_resolver → answer/TTS → PiACK → tabletRobotSocket. 5s pink và45s ownerabsence đã có liveevidence, user xác nhận người khác không giữ phiên. Không sửaVision/gain/VAD/guards/sourcepolicy ở task này.

1. Fixture: fullpytest `AI ADAM/tests`:10failed1350passed3skip109subtests. Tất cả10 fail test_clarify_delivery fixture__new__ thiếu `_playing_segments`, production constructor245 initset/runtime2134 đọc. Fixture còn thiếuquery_queue, mockis_expired cũ. Fix đúng init/mock, không productiongetattr, không nớiassert. Evidence `artifacts/e2e_checklist_20261014_1254/backend-tests.log`.
2. STT: historical `round2/D1/D1/voice_raw.log` top1 'Robot cho em hỏi cân điện tử và tự động hóa khác nhau thế nào', alt 'Robot cho em hỏi cơ điện tử và tự động hóa khác nhau thế nào',conf0.94535136; reasonclean_transcript. analyze_stt_result giữalternatives nhưng long_diff len>=4 bỏ cân/cơ, cả kiểm negation/number ở sau earlycontinue cũng có rủi ro. repair_stt_semantic chưa xử lý cặp đó. Không ép mua/thiếtbị cân thành ngành chỉ vì PLC/active_major. Detect materialconflict; repair khi evidence duy nhất, nếu chưa chắc clarify; giữ raw/reason/metadata.
3. Context: oldD4 khuyên Cơ điện tử, D5 'ngành bạn vừa khuyên' trả Cơ khí chế tạo; lượt A2 mới đáp đúng nhưng không chứng minh fixed. context_resolver REFERENCE_TERMS/major_ellipsis thiếuvừakhuyên; technical guards bypass. entity_memory.update_state chỉ chọnactive_major từ queryuser, không assistantrecommendation. Dùng existing assistantdomain_history khi recommendation rõduynhất; mơhồ/thiếumốc clarify, không bịa vàkhôngnớiguard. Đọc nhánh đầu resolve trước đổi regex.
4. Marker: oldfollowup-9015b4a277ce4d74a3e0c1fa8617523c cófulltext07.101/ACKplayed07.336/speakingfalse09.176/pink15.377 ngày13/10/APKtimer8s. Chưa córawmouth/state order; không đủ chốtbugrender. DeepSeek read-only đã đối chiếu. Chỉ test/diagnostics nếu cần; không đổi semantics/addcandidate đểsănmarker.
5. Flutterhistorical191PASS1FAIL không giữtestname/assertion; fullJSON mới197PASS không giải thích đượclỗicũ. Giữunknown, lưuJSON các lượtkiểm mới.

Files ứng viên: AI ADAM/tests/test_clarify_delivery.py; AI ADAM/src/voice_listener.py; AI ADAM/tests/test_voice_listener.py; AI ADAM/src/conversation/context_resolver.py; AI ADAM/tests/test_conversation_session.py hoặc testboundedmới; tabletservice/audioeventstest chỉnếu có xácnhận cần thêm diagnostics. Không sửa robot_backend/identity chỉ để fixturePASS.

Gemini/Claude toolaborted: review/plan từ excerpts nếu không thểđọc; phải ghi rõ giới hạn. DeepSeek scout toolsđược. Structured executor bắt buộc ownership/hash/exactoldtext; không áp patchcode từ chat. GPT chỉ docs/coordination/test. Giữ dirtyworktree vàmọithayđổi khác.
