# Gemini review57 — bounded read-only, tối đa 7 tool calls

DeepSeek57 source áp thành công; helper tests ban đầu gọi sai API đã sửa qua executor57B, tests targeted PASS. Previous Gemini PASS bị GPT bác vì tổng quát hóa: ESP32/STM32, câu Việt ngắn, mismatch QA. Không gọi đó intentional limitation để bỏ acceptance. Không đọc lại mọi tài liệu hoặc toàn source/diff; không app edits, không live audio. Chỉ report `.ai-flow/GEMINI_RESUME57_REVIEW.md`, <=30dòng, rồiSTOP.

Batch read bằng run_command Get-Content -Encoding UTF8 (không view_file): src/language_policy.py lines15–25,82–130; src/voice_listener.py1553–1630; tests/test_technical_name_language_20261017.py full; `.ai-flow/RESUME_HELDOUT_FINDINGS.md`. Tất cả dưới AI ADAM trừ .ai-flow. Đọc trong1–2 toolcalls, không lặp tìmkiếmtoànrepo.

Review grammar full-string safety, catalogdigits, shortVietnamese và boundaryadjacentQA mismatch. Chạy targeted test mới và tự3counterexamples (unknownsuffix/foreignlist injection, unrelatedpersonAI snapshot, genuine adjacentQA). Exact API repair_stt_semantic(raw, session_context=ctx) ->dict normalized_query,normalization_reason,raw_stt. Không helper đoán schema. Negative phải normalized==raw, không vacuous empty. Dùng venv Python -X utf8.

Verdict CHANGES_REQUIRED nếu có regression/repro đáng sửa, nêu exact input/expected/actual; nếu đạt source thì PASS phạm viđãkiểm, ghi rõ chưaE2E. Không suy codePASS=taskcomplete. Không sửa tests/STATE/PLAN/REVIEW/guards. GPT fullsuite/physical gate độc lập.
