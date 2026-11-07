# Gemini3.8 backend repair46 — THỰC THI

User chỉ định GPT+Gemini3.8 cùng sửa/review/test, full quyền Unattended. Đọc AGENTS.md, REQUEST/PLAN/STATE/REVIEW và SESSION_CONTEXT_20261017_PLAN.md trước. User override default DeepSeek/Antigravity ownership: Gemini3.8 là backend implementer, GPT planning/finalverification. Không cần DeepSeek track mới. Các executor subagent đã dừng; CLI này là coding agent duy nhất. Không sửa Flutter.

## Ownership

Chỉ app files `AI ADAM/src/session_speech_context.py`, `src/speech_terms.py`, `src/voice_listener.py`, `src/assistant.py`, `src/conversation/session_state.py`, `src/conversation/session_manager.py`, `AI ADAM/robot_backend.py` (chỉ context/STT transport), và tests `AI ADAM/tests/test_session_context_20261017.py`. Được tạo test riêng backendtransport `AI ADAM/tests/test_session_transport_20261017.py` nếu cần.

Chỉ sửa report `.ai-flow/GEMINI_SESSION_IMPLEMENTATION.md` ngoài ownership trên. KHÔNG sửa GPT-owned check.py, PLAN/REVIEW/STATE, acceptance criteria, legacy tests để né lỗi; giữ unrelated dirty edits. Không commit/push/restart/deploy/playback/.env/model/OS/dependency. Không giả dữ liệu face/query/ACK. Không nới safety/nguồn/IUH/privacy/timer/gain/VAD.

## Việc bắt buộc

Thực sửa code, không chỉ đề xuất. Independent gate `artifacts/session_context_20261017/check.py` đã ghi nhận PASS correction/pronoun, FAIL python_ai/person/old_context. Đọc test để hiểu evidence, không hard-code example hoặc literal `độ mòn` trong app.

1. Sau contextual Python substitution phải canonicalizeAI tiếp, giữ nguyên raw/alternatives/confidence. `mình muốn thiên về bài Thịnh với ai thì sao` với prior assistant choicePython/AI phải ra Python/AI. Không map `bài Thịnh giao về Python khó quá` hoặc `mình hỏi bài Thịnh giao hôm qua` dù có Python trong lịch sử. Đòi antecedent assistant thật + currentdirection evidence, không OR bất kỳchuỗiai và không fallback last_query user thành assistant evidence. Bổ sung last_assistant_answer đúng callers hoặc lấy verified history role đúng.
2. Full archive phải THỰC SỰ được dùng sau45turns. Working history6/12messages không thể là bộ nhớ duy nhất. Safe same-session role-aware relevant context lookup cho câu nối tiếp/nhắc lại theo nội dung; có thể trả exact localquote khi user hỏi lịch sử. Không chỉ hỗ trợ ordinal/first/last, không hard-codePython/goal/case. Filter internal/unsafe trước cloud; history giữ roleuser/assistant, tuyệt đối không nhét lời user thành system instruction. Không bypass hardblock/sourceguard. End/replaced/timeout xóa mọi state mới. Giữ exact raw audit và transcript đầy đủ.
3. Kiểm actual backend transport clean_transcript với context, không chỉ helpertest. Source robot_backend.py1147 có sessioncontext; semantictransport đang bỏ normalize, assistant có repair lại. Chỉ sửa chỗ thực sự cần và tránh double-repair/metadata-loss.
4. Real log holdouts sau Adam hỏi hướng Python/AI: `Python ở dưới ai` (alternative `Python với ai`), `theo hướng ai ai thì sao`, `ngôn ngữ lập trình bay thành với lại là ai thì sao`, `mình nói là Python với lại ai`. Đủ evidence thì hiểu lựa chọn; thiếu thì xác nhận bằng lời, không false scope refusal. Không global phoneticmap, giữ `ai ai cũng học Python`, `học Python với ai?`, người thật/URL/email/offtopic/injection.

## Validation và bàn giao

Từ repo root: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/check.py` (cả5check phảiPASS).

Từ `AI ADAM`: `venv/Scripts/python.exe -X utf8 -m pytest tests/test_session_context_20261017.py tests/test_round2_clarification_integration.py tests/test_round2_session_memory.py tests/test_round2_session_retention.py tests/test_round2_terms.py tests/test_scope_routing.py -q --tb=short`.

Thêm targeted transport/privacy/reset tests, rồi báo main exactcommands/results. Main tự chạy fullsuite cuối. Report nối BATCH2 gồm paths/thayđổi/checkresults/openitems, không tự PASS toàntask/complete/đổiSTATE. DỪNG coding sau bàn giao. Nếu tool blocked thật báo ngay, không trả pseudo-code để main tự áp.

## Đọc source có chọn lọc

File assistant315KB: rg hàm `stream_answer`, `_verified_domain_history`, `_remember_verified_pair`, `_record_and_yield_text`, `_capture_pending_clarification` và chỉ đọc đoạn liên quan. Existing helper `session_speech_context.py`; state/manager full archive và clear đã có. Không cần đọc toànrepo. Main đã chứng minh parserquote capture bio-c đúng; đừng sửa quoteparser do giả thuyết sai.

## E2E evidence (không sửa trong batch này)

NativeTTS nguồn thử ở volume1.0 làm micqualityfault raw_clip10.74%; không đổi gain/VAD. Đã dùng recordedhuman source từ video giữ mức âm: mic đọc được, không qualityfault. `VIDEO_AUDIO.md` có assets thực và STT. Đừng kết luận physicalPASS từ unitmocks. Main sẽ chạy E2E sau sourcegate, không yêu cầu mặt theo quyền mới.
