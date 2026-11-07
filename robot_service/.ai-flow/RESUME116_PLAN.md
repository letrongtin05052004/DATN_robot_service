# repair116 — giữ contract native115 qua toàn bộ event

Ownership DeepSeek: chỉ AI ADAM/src/azure_stt_fallback.py. Gemini backend review, Codex verification. 115 baseline41PASS nhưng independent heldout4FAIL1PASS (pytest_native115_heldout_baseline.xml).

Sửa nhỏ nhất: rich words kiểm ordered/nonoverlap giữa mọi recognized event, không reset prev_end cho mỗi event; whitespace-only Word invalid; rich recognized event text rỗng invalid dù có words. Giữ các Word hợp lệ nguyên văn, không strip/rewrite output, không tự sort/fill. Default string API không đổi. Không sửa tests/caller/gain/timer/VAD/config. Native115 chưa deploy, không app live. Boundary tests hợp lệ hai events vẫn phải đạt. Giữ all G01–G12 OPEN.

Validation: argv từ manifest116 gồm existing native tests, review_native115.py và review_native115_heldout.py; sau đó Codex tự chạy lại và live same-WAV diagnostic. Chưa gọi integration là complete; rich-only hạ tầng không fix SCADA/AIoT/knowledge.
