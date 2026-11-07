# repair140 — heldout neutral139

139B focused executor PASS nhưng Codex expanded131checks10FAIL/121PASS14.40s; XMLpytest_neutral139_heldout.xml. Lỗi: proposed fields không reject; missing_subject=1 lọt legacy substitution; tên Nam/title+tab không chặn; malformed/overlong alternatives bị bỏ qua. Chưa deploy, backendOFF.

DeepSeek solewriter helper only. Giữ backend139B. Resolver nếu key missing_subject tồn tại phải isTrue và không có proposed_term/proposed_question, rồi sameSID/heard/original/frame recheck như cũ. Parse actualreply chỉ `_CORRECTION`/`_BARE_TERM`; actual capturedtoken casefold phải bằng canonical actual catalog, không dùng alias blacklist toànreply. Proposedresolver cũng reject presence missing_subject (đây là taggedneutral state, invalidtype failclosed). Đơn giản hóa alias machinery không cần `_ALIAS_KEYS`; chỉcataloglookup actualtoken. No anchored correction khi chưa nghe subject.

Title regex dùng Unicode bounded markers `thầy|cô|anh|chị|em|bạn|ông|bà|tên` và whitespace `\s+`, không cần matchname letterrange. Alt invalid type/nonstring/empty/overlong phải returnFalse, không continue. Giữ MAXALTS/boundedframe/catalog/pronoun guards. Không đổi legacy `_extract_correction_target` hoặc grammar132. Không nới alias/scope/deadline. Shortest diff, không thêm helper layer. Tests read-only. SauPASS Codex tựreview/full/backendOFF trướcreload và acoustic.
