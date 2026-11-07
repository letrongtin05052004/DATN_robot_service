# repair103B — backendcapture và hai boundary nhỏ helper

DS103A pure+legacyPASS; Codexsourceconfirm5fixđãáp. TrướcB thêm2heldoutđúnghợpđồng: definitioncommon'là gì' làcụm2words nhưngfullmatchtừngtokenkhôngnhận; heardspanlặp khácchữhoa/thường .countcase-sensitivekhôngchặnambiguity. Không đổi positive/negativecũ.

DeepSeek owner robot_backend.py + helper ONLY3điểm: backend100clarifybranch dùng ambiguous_termquotedactualheard tạoclarify_text rồicapture_pending; nếuproposal/capturedsame session/originalraw/heard mớiđổithoại'Bạn muốn nói {term} phải không?' vàsetproposed_term/assistant_question. Fallbackquotedheard khi capturekhôngđạt. Khôngcapturecanonicalnotraw.

Helper commonframe search chuỗicommon_tokens bằngregex.search(' '.join(...)) thayfullmatch từngword; >=2tokens vẫnđòi. Occurrencecount dùngboundedUnicodewholephrasecase-insensitive thayprimary.count đểtwocasevariantsfailclosed; khôngnormalize rawspan. Xóa `_TECH_ALT_PRONOUN_AI_RE` khôngcaller nếuđãunused. Khôngthayselector/trust/limits/timer/gain/source/privacy/ASRprovider hoặc thêmhelper.

Chạy23newtests (19pure+4actualtransport) +legacy100. Codexindependent vàGeminiactualtestwindowtuần tự, fullbackendOFF trướcnewcandidatephysical. KhôngcoipurePASSthayE2E.
