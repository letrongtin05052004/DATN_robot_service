# repair91 — context retrieval có trần, giữ nguyên archive

HISTORY90_CONTEXT.md / HISTORY91_DESIGN.md là evidence/thiết kế. User yêu cầu bộ nhớ phiên dùng được, không chỉ giữ list. BaselineđãFAIL thiếu24V; Codex đã thêm tests budget/safety/recency. Chờ full90 xong rồi chạy baseline mở rộng trước khi coding.

Ownership DeepSeek: `AI ADAM/src/session_speech_context.py` chỉ safe_relevant_archive_history; `AI ADAM/src/assistant.py` chỉ hai call archivehelper trong _deepseek_messages. Codex artifact test review_session_history90.py. Gemini lead/read-only review, không sửa đồng thời.

Thay đổi nhỏ: hai calls cloudcontext `max_pairs=1` thành3. Helper giữ candidatepair construction/relevance/safe_fn failclosed/không mutate. Sort `(score,index)` giảm dần để tie chọn mới nhất. Chọn tối đa max_pairs, tổng user+assistantcontent<=6000chars; bỏ cả pair quá budget, tiếp tục xét cặp khác; không cắt turn. Sau đó chronological. `ponytail:` ceiling bounded keywordretrieval/6000chars, không vô hạnprompt; nâng khi heldout chứng minh thiếucontext. Không tuyên bố6000chars=2048tokens, không thêm config hay dependencies. `_verified_domain_history`, privacydropstate và nointernal/source/security nguyên trạng. Không sửa ngữ nghĩa/raw/normalizedmetadata hoặc sessionmanager.

Acceptance: cả24V vàRS422 được gửi providerprompt sau110pairs; archive224messages bất biến và endclear. Budget<=6000chars atomicpairs, unsafe khônglọt, tie chọn gầnnhất chronological. Chạy regression history/source/mixedfollowup trước full. Giữ FAIL khác tách rõ: còn lỗi ASRphysical, metadataoldercorrection, relevance/shortwindow, sourcefact2R, syncphysical. Batch này không gọi memory100%PASS.

Validation argv trong manifest, cwdAIADAM/backendOFF. Không full/diagnostic ghi voicelog khi live. Giữ MQTTaudio/gain0.65/mic1.1. Sau bàn giao Codex tự kiểm diff/test; chỉ nạp candidate sau fullPASS. Không finalrollout/complete khi G01–G12 cònOPEN.
