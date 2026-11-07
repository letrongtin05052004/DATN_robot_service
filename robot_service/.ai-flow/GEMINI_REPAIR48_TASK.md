# Gemini repair48 — một helper, không scout lại

User GPT/Gemini3.8 ownership override vẫn giữ. Read REVIEW phần hiện hành và STATE. Coding agent khác đã dừng. Chỉ sửa `AI ADAM/src/session_speech_context.py` (recall classification/ranking) và `AI ADAM/tests/test_session_context_20261017.py` (test mới); report nối BATCH4 vào GEMINI_SESSION_IMPLEMENTATION.md. Không các appfiles khác, Flutter, GPT artifacts, legacyexpectation, deploy, config, sourceguard. Dùng local edit tool tối thiểu, không viết lại toànfile.

Đã có nguyên nhân chính xác, không khảo sát cảrepo: `_classify_recall` substring dùng 'mình đã hỏi gì' hoặc 'adam đã nói gì' nên qualified recall trả last unrelated. Unqualified first/last vẫn fast path; có chủ đề/qualifier phải tìm theo nội dung/role trên fullarchive. Giữ nguyên văn, role, safety và reset. Sửa tổng quát, không literalcamera/Python/testtokens trong app.

Read-only GPT reproducer `artifacts/session_context_20261017/review_archive.py` dùng actualstream_answer, đoạn giữa10turns rồi45turnsPLC. Cả hai câu user/assistant phải nhớ đúng đoạn giữa, không returnPLC. Không sửa GPT checks hoặc acceptance.

Từ root chạy 3lệnh python: `"AI ADAM/venv/Scripts/python.exe" -X utf8 artifacts/session_context_20261017/review_archive.py`; check.py; review_batch2.py. Tất cả PASS.
Từ AI ADAM: `venv/Scripts/python.exe -X utf8 -m pytest tests/test_session_context_20261017.py tests/test_round2_session_memory.py tests/test_round2_session_retention.py tests/test_communication_followup.py -q --tb=short`.
Không cần lặp fullsuite trong batchnhỏ này; GPT sẽ tự fullverification. Bàn giao exactcommands/results và dừng, không đổiSTATE/REVIEW/PLAN. Giữ unrelateddirtyedits.
