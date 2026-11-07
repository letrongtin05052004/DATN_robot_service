# repair88 — từ vựng đính chính tách danh mục phát âm

Evidence source: helper `_CANONICAL` lấy ENGLISH_TERMS; `_TERM_TOKEN` đã nhận ASCII token nhưng `_canonicalize` trả None cho Encoder/HMI/servo/SolidWorks/connector. Vì vậy pending câu gốc không resolve dù user nói rõ. Không sửa TTS catalog hoặc alias clip để chữa ngữ cảnh.

Owner DeepSeek: chỉ `AI ADAM/src/session_speech_context.py`. Codex owns artifact tests. Gemini backend lead/read-only phản biện.

Thiết kế: giữ `_CANONICAL` và detector không đổi. Tạo finite lookup domain correction riêng từ single ASCII tokens của `ScopeGuard.INDUSTRIAL_CUES` và flatten `DOMAIN_TAXONOMY`, fullmatch `[A-Za-z][A-Za-z0-9_-]{0,20}`; không dùng `classify.allowed` để chấp nhận mọi câu. `_canonicalize` ưu tiên map cũ, fallback exact casefold membership trả token.strip giữ casing input. Không fuzzy hoặc substring hoặc global alias. Dùng import hiện có/relative fallback nhất quán. Không circular imports.

Codex spot-check source: scope_guard.py class ScopeGuard có INDUSTRIAL_CUES tuple tại dòng205, gồm connector,encoder,plc,servo; module import DOMAIN_TAXONOMY từ src.scope_taxonomy. scope_taxonomy.py DOMAIN_TAXONOMY là dict[str, tuple[str,...]], có hmi,solidworks,servo,python v.v. scope_guard/taxonomy không import session_speech_context. Dùng relative `.scope_guard import ScopeGuard` và `.scope_taxonomy import DOMAIN_TAXONOMY` theo pattern package hiện có; không cần sửa hai module đó.

Grammar ASCII existing đủ batch này; `ponytail:` nêu ceiling single token, upgrade multiword khi có grammar bounded + heldouts. Không mở grammar chung, không đổi safety/source/candidate/session guards. Các cue như pin chỉ được dùng trong flow correction hợp lệ; bare không pending không khôi phục intent. TTS/IPA/gain0.65/mic1.1/timer/VAD giữ.

Validation: Codex review_resume88.py phải tái hiện FAIL trước sửa, rồi đạt pure 15forms/6negative/detector/integration. Chạy lại explicit correction/context và session+transport cùng heldouts82/85/87. Backend OFF; không chạy khi full87 chưa xong. Nếu mới gặp lỗi, giữ nguyên test và phản biện. Không claim E2E hoặc mọi vocabulary đã hỗ trợ.
