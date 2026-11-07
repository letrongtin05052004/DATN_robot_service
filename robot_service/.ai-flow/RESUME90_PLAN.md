# repair90 — capture đúng một span hỏi lại

Codex actual pureheldout:11FAIL1PASS (0.45s), pytest_pending90_baseline.log. Bao gồm ba unknownspan/ba cáchhỏi, quote không có trong câu gốc bị capture thành `gì`, repeatedquote bị capture sai. Physical89 có cùng root: _TERM_AFTER ưu tiên hơn quotedterm.

DeepSeek owner duy nhất `AI ADAM/src/session_speech_context.py`, chỉ capture_pending extraction. Khi assistant_text có quotedspans: lọc span.strip không rỗng + `_bounded_occurrence(span,user_question)`, dedupe casefold, đúng một unique actualspan mới chọn; zero/multiple returnNone, không fallback prose `thuật ngữ gì`. Không quote thì giữ `_parse_heard_term` và boundedcheck hiện có. Giữ session/pending original, request/indicatorguards; không sửa grammar/IPA/ASR/provider/timer/rawarchive. Không alias literal từ thực tế. `_parse_heard_term` không cần đổi signature hay abstraction mới.

Codex tests review_pending90.py và toàn bộ session/context/pending regression. Negative quote không nằm trong original và multiple distinctslots phải failclosed. Không mở qtail nói nhắn: đó là vấn đề parser riêng, không thêm alias để qua clip. Gemini phản biện, nhận giới hạn syntax. Memoryhistory90 cònFAIL riêng, cầnplan sau. Backend89đãdừngidentityverified/idle; MQTTaudio giữ.
