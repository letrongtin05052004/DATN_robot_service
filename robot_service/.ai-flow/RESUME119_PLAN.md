# repair119 — native helper còn mismatch normalization

DeepSeek chỉ AI ADAM/src/azure_stt_fallback.py. 118 retryfirst invalidJSON noedits, secondappliededits but7FAIL67PASS1.98s. No deploy. Không tăng vòng do invalidJSONkhôngsửa, tăng119do actualtestsFAIL.

Fix tối thiểu:
- leading_term_wav hiệntoken casefold nhưng compares token != raw Word, native uppercase/punctuation -> mọi positivefail. Từng rich Word phải qua cùng _tokenize_unicode, exactly1token, rồi compare tokenlists actualrichtranscript. Giữ originalwordtimestamps, khôngrewrite/sort/fill.
- subject sauexistingverify: len2–4 alphabetic whitespacewords<=40, canonical_correction_token(subject) phảiNone; _TECH_ALT_NAME_PREFIX_RE check subject prefix trước finalheadword (vd'anh '), khôngcapitalban. Existingunknownnormalcapitalized 'Thái Lan' khôngtựcấm. Remove unused _is_alpha_word ifstillpresent, no newframework/dictionaryabstraction.
- _canonical_head_token dùng fullmatch thaymatch, strict1token + optional trailing.!?; removefinalpunct BEFOREcanonical_correction_token, giữexactvocabkhôngfuzzy.
- transcribe_initial_evidence richactualfull phải _rich_words_valid(... actualPCMduration) thànhcông beforeexport; partialinvalidEOF/language/words =>None. Existingvalidfulltimestamp tests preserved. candidate.heard_term actualrawsubject preserved.
- actualdeadline exhaustedafterfull skipshead (heldout), defaultnative46testsunchanged.

No testoracles/appcallers change. Allowedsource excerpt chỉhelperregion+imports đểpromptgọn. Focused80tests actual, oldbaseline7FAIL67PASS. Integration120 sau nativecomplete+freshsameWAVdiagnostic, không tuyênbố E2E.
