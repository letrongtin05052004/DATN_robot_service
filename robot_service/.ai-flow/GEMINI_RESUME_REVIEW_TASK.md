# Gemini read-only cross-review

DeepSeek executor finished, one coding agent at time. Review only, no app edits. Read using run_command PowerShell Get-Content -Encoding UTF8, NOT view_file (CLI returns metadata only). Do not delegate task.

Read .ai-flow/RESUME_20261017_BRIEF.md, RESUME_20261017_PLAN.md, RESUME_20261017_MATRIX.md, DEEPSEEK_IMPLEMENTATION.md. Inspect language_policy.py technical exception and ws_server.py send_subtitle only, new test_technical_name_language_20261017.py; compare policy baseline artifacts/session_context_20261017/candidate55/language_policy.snapshot.py and ws snapshot artifacts/session_context_20261017/ws_server.pre_resume56.py. Catalog speech_terms.py first65. Do not dump massive diff/AGENTS/source.

Challenge generalization: whole-string list unknown/mixed/concatenated terms, foreign scripts/URL/numbers, package/top-level import, actual stream guards and no retry, unvalidated typing versus full/prevalidated names. Spot-check listener relevant contextual Python/AI block with rg locating paired_user_query only; assess stale/mismatched snapshot risk, no assumption all memory issues solved. Propose 3 held-out counterexamples beyond original clip, execute small read-only Python assertions if useful. No live speaker/backend startup and no writes except .ai-flow/GEMINI_RESUME_REVIEW.md. No modifying source/tests/PLAN/REVIEW/STATE, no git/reset/secret read.

Report Vietnamese concise evidence-based PASS or CHANGES_REQUIRED for inspected diff (not E2E verdict), exact commands/results and remaining untested risks. Then stop. GPT independently fullsuite and physical E2E. User asks GPT+Gemini+DeepSeek; no other agents.
