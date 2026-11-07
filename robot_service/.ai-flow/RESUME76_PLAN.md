# repair76 — bỏ ảnh hưởng dấu câu trong so khớp bất định

GPT review_resume76.py:6FAIL6PASS, log artifacts/session_context_20261018/pytest76_baseline.log; Gemini phản biện đúng source primary.split/alt.split. Chỉ1file nhỏ, không cần advisory mới; không thêm phân tích rộng.

Owner DeepSeek: AI ADAM/src/session_speech_context.py, chỉ `_bounded_uncertain_acronym_span`. So khớp wordtokens không phụ thuộc dấu câu ngoài token (ASCII và Unicode quotes), lấy heardterm sạch đúng span gốc. Dùng re stdlib sẵn có, ưu tiên thay2dòng tokenization bằng wordtokens; không thêm abstraction/import/dependency. Dấu câu không chọn target/ý nghĩa. Không nối chữ qua dấu: p-n-c không thành pnc. Giữ URL/email guard, đúng1position, unknownconsonant2–6, canonical/hamming1, heardoccurrence1/multipositionguard. Không sửa raw/alts/confidence hoặc helpers khác/backend/voice/tests. Giữ ponytail ceiling. Không aliasPNCPLC; không tăngtimer/gain/VAD/IPA.

GPT independent tests immutable: artifacts/session_context_20261018/review_resume76.py + previous75. Executor focused pytest argv trongmanifest, sauhandoff GPT fullbackend64–76 với --runxfail và heldout76. Không Flutter changes. Candidate1.0.16+23 đã backup/cài; backend75 đãdừng, chỉstart source76sauvalidation cho physical. SourcePASS không thayloa–mic/E2E/sync. Không finalcomplete khi ma trận cònmở.
