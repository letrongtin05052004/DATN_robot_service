# Gemini3.8 repair47 — scoped regression fix

Đọc AGENTS.md, SESSION_CONTEXT_20261017_PLAN.md, REVIEW.md, STATE.json. User chỉ định Gemini backend, GPT planning/verification thay default DeepSeek. CLI trước đã dừng. Coding agent duy nhất; giữ unrelated dirty edits. Chỉ ownership cũ trong GEMINI_SESSION_TASK.md; không Flutter/Pi/config/.env/model/rollout/process/playback. Không sửa GPT checks hay legacy tests. Dùng apply_patch cho local edits nếu tool có; giữ diff nhỏ, không viết lại file lớn.

REVIEW có 3 lỗi đã có evidence, sửa thực tế rồi test, không chỉ đề xuất:

1. Local archive semantic recall quá rộng, 7 regressions trong fullsuite: câu hỏi mới tham chiếu lời trước bị trả quote thay synthesis/safety/provider. Chỉ quote nguyên văn khi user hỏi lịch sử thật; câu kỹ thuật mới có `vừa nói`/`nhắc lại`/`quay lại ý đầu tiên` vẫn nối ngữ cảnh và gọi pipeline đúng. Không né bằng hard-code câu test. Giữ generic full archive và old_context >45turns; không nhét user history thành system, không gửi nội bộ/blocked lên cloud.
2. Backend actual process_question clean_transcript với needs_clarification=False vẫn skip normalize vì `is not None`. Test GPT review_batch2.py chứng minh. Sửa actual branch, preserve raw/alternatives/confidence; explicit clarify/real repaired envelope phải giữ không double normalization. Test phải gọi process_question thật, dừng sau repair bằng spy/sentinel tránh TTS; hiện test_transport chỉ helper không đủ.
3. voice_listener fallback domain_history đang chọn assistant đầu, không phải gần nhất. Lấy đúng prior assistant gần nhất khi explicitlast không có. `Ai dạy Python ở đây?` không phải antecedent AI kỹ thuật; không lấy ai đại từ làm AI context. Giữ positive recorded holdouts và negatives tên người/assignment/URL/email/injection/ai đại từ.

GPT checks read-only không sửa: `artifacts/session_context_20261017/check.py`, `review_batch2.py`.

Validation root: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/check.py`; cùng python chạy review_batch2.py. Phải tất cả PASS.
Validation cwd AI ADAM: `venv/Scripts/python.exe -X utf8 -m pytest tests/test_communication_followup.py tests/test_communication_long_matrix.py tests/test_communication_topics.py tests/test_session_context_20261017.py tests/test_session_transport_20261017.py -q --tb=short`.
Full suite chỉ khi targeted pass: `venv/Scripts/python.exe -X utf8 -m pytest tests -q --tb=short -rs --junitxml=../artifacts/session_context_20261017/pytest_gemini_repair47.xml` (mất~100s). Không sửa legacyexpectations hay bỏ tests.

Ghi nối BATCH3/repair47 vào GEMINI_SESSION_IMPLEMENTATION.md: paths, quyết định, exact testcounts, remainingrisks. Không đổi STATE/REVIEW/PLAN; không tự complete/PASS physical. Dừng sau handoff. Tránh read source rộng đã khảo sát; sửa điểm cụ thể REVIEW, không lặp scout cảrepo.
