# Gemini repair49 — role recall, sửa hẹp

Read REVIEW phần hiện hành49, STATE. UseroverrideGemini backend/GPTverification giữ. Worker48 đã dừng. Chỉ sửa session_speech_context.py và tests/test_session_context_20261017.py trong AI ADAM; report BATCH5. Không appfiles khác/STT/config/deploy/legacy/GPTchecks. Dùng edit tối thiểu, không scoutrepo đã có exactcause.

GPT review_archive.py mở rộng 2roleholdouts và tái hiện lỗi thật qua local_archive_recall:
1. 'Mình đã hỏi gì về robot tự hành?' bị lấy assistantturn vì `is_adam_recall` dò chữ robot bất kỳ. Phải nhận actor trong chủ ngữ hỏi/nói, robot trong topic không phảiactor; giữ robot làm keywordtopic không globalstopword.
2. 'Adam vừa trả lời gì?' bị _has_recall_qualifier xem trả/lời thànhtopic, ranking score0 ->None. Unqualified known first/last phrase phải chạy; qualifiedphrase mới ranking. Tránh helper/list từ rườm rà nếu bounded whole-question match đủ; cần giữ câu cũ 'câu đầu tiên tôi hỏi gì' và polite punctuation.

Không hard-code phrasefacts/PLC/encoder/Python/độmòn. Preserve exactrole/rawarchive/sessionreset/privacy/sourceguard. Không sửa tests cũ để né.

Run root3checks: python AI ADAM/venv/Scripts/python.exe -X utf8 artifacts/session_context_20261017/review_archive.py; check.py; review_batch2.py. Tất cả PASS.
Run cwd AI ADAM: venv/Scripts/python.exe -X utf8 -m pytest tests/test_session_context_20261017.py tests/test_round2_session_memory.py tests/test_round2_session_retention.py tests/test_communication_followup.py -q --tb=short.
Không fullsuite lần này, GPT chạy cuối. Report append BATCH5 ngắn exactcommands/results và dừng. Không đổiSTATE/REVIEW/PLAN. Giữ unrelateddirtyedits.
