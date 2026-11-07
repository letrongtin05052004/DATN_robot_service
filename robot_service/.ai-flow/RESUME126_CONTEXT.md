# Technical context / phản biện126

Source125 full2616PASS, physical PLC/Python một chain đúng, nhưng SCADA/AI/AIoT chưa đạt. Giữ cả12gateOPEN; không sửa literal aliases.

AI actual raw125 `giúp robot nhận dạng vật ra sao`, actual sameWAV Azure detailed `AI giúp robot nhận dạng vật ra sao?`1.984s normalEOF. Cổng callback robot_backend._get_listener_correction_context chỉ cho initial nếu verify_functional_subject có unknown head; câu này không có. detect_technical_alternative chỉreplace2–4words, cốýkhônginsert. Native transcribe_initial_evidence trả REALfullvi+optionalhead; không cần đổi native để hỗ trợ prefix.

SCADA sameWAV: realvi `Scott đã giám sát hệ thống như thế nào? Nó báo hay là.`; English firstwordendNone, first2 `Scott A.`, first3None. AIoT realvi `LT khác cái LT ở điểm nào trong dây chuyền sản xuất?`; English firstword `Aot.`, first2 `IoT Cap.`, first3None. Chưa có canonical evidence, KHÔNG fuzzy/alias/guess. Diagnostic probe_head126.py selfcheckPASS, khôngphysicalPASS.

Actual pending schema source session_speech_context.capture_pending299: session_id,original_user_question,assistant_question,heard_term. resolve_proposed_correction604 cần heard nonempty và regexsub. Gemini đề xuất empty quoted_heard/context_template là không đúngsource, Codex bác. Không virtualslot, không fakehead.

Đề xuất bounded prefix-only recovery (chưa code): dedicated pure gate cho câu hỏi hành động kỹthuật thiếu explicit subject, không đổi verify_functional_subject. Same realAzure fulltext phải đúng một canonical token đứng đầu + nguyên token-tail raw, punctuation/case tolerant chỉchoalignment. Không chèn thêmglue/thayđuôi/multiedit; không tựuppercase đại từai; require canonicalspellingofinsertedtoken. Oralconfirmationmandatory.

Reuse metadata.initial_term_candidate với provider azure_prefix, raw/sid/count + heard_term=ENTIREactualraw, proposed_term=canonical, proposed_question=REALfullAzure. Existingvalidator kiểm providerbranch riêng saucommontrustchecks vàexistingalts conflicts. Listener before/after/token unchanged; chỉ buildprefix nếu headNone/oldwholeproposalNone và newpuregate allows. Backendrawguardfirst, validatebeforearchive; reuse ONEclarifybranch/capture_pending quoting raw, set pending.proposed_question onlyonvalidcapture; hỏi ngắn Bạn muốn nói AI phải không?. Resolver explicitprefixfield validates REALquestion against original exacttail/catalog again thenreturnquestion ONLYwhen suppliedcanonicaltermmatches. Existingassistantyesbranch guardsresolvedquestion unchanged. Noassistantedit, no nativeedit, noforceaccept noyes.

Negatives mandatory: ai đại từ, người/tên, arbitraryunrelatedsentence, unsafe raw, alteredtail, twoaddedtokens, noncanonicalprefix, conflictingexistingalternatives, staleSID/raw/count/boolcount, bothtransportbranches, QueryEnvelopeNone, no/yes, reset, rawarchive. Noclaim fullguardinhelper; apprawguardremainsfirst. Existinghead andwholealt regression mustpass.

Codex scope/acceptance, Gemini backenddesign/review, DeepSeek soleappcodingowner. Fourcandidatefiles helper/listener/backend plus newtests outsideapp. No codingparallel, no Flutter/gain/VAD/timer/IPA/providerflip. RuntimeOFF, MQTT/audioactive.
