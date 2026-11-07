# repair62 — academic synonyms, not an unbounded semantic rewrite

Evidence: GPT independently disproved Gemini61 section4: actualstream first 'ngành cơ điện tử có môn bios không', second 'Ý tôi là PLC' gives last_resolved_query='Ý tôi là PLC', loses complete frame. Gemini rebuttal CHANGES_REQUIRED confirms missing môn/học phần synonyms. Reject Gemini proposed unbounded [^?]+ regex: retain bounded _TERM_TOKEN, one-slot safeguards, explicit-source guards and latest-turn provenance.

Ownership DeepSeek, sequential only:
- AI ADAM/src/session_speech_context.py: extend existing bounded academic slot from có học/dạy TERM không to safe synonyms có môn TERM không, có học phần TERM không. Same detection for ambiguous/multiword/multislot and verified latest metadata, avoid duplicated regex wrappers. Do NOT turn every arbitrary previous question into course context. Accented môn distinct from mòn. Preserve unknown-token question and anchored safeguards. Do not broaden canonical aliases.
- AI ADAM/src/assistant.py: ONLY classifier _is_iuh_curriculum_query teaching_form, minimal strengthening to recognize accented có môn in academic-subject/IUH contexts so reconstructed course query requires verified source. Existing personal-study/public technical/robot learning distinctions remain, no other guard edits. 'Môn học PLC gồm những gì?' stays public; 'Robot có học để đo độ mòn dao phay không?' stays public. No changes outside classifier/pending branch already owned.
- AI ADAM/tests/test_explicit_correction_context_20261017.py: append actualstream tests varying học/dạy/môn/học phần; known target reconstruct, unknown preserves then known resolve, chain uses latest metadata, ambiguous slots asks full question, unrelated/unsafe/person/reset not borrowed. Real stream, no manual seed, all prior tests untouched.
- AI ADAM/tests/test_academic_context_generalization_20261017.py: append course-source checks for có môn (with subject) + bounded negatives môn vs mòn/publicselfstudy and publictechnical. No weaker existing assertions.

Run existing eight targeted files, then GPT fullsuite + independent checks + Gemini bounded factual review. No IPA/gain/mic/VAD/timer/Flutter/OS/dependencies edits. Fresh physical tests only after source verification; final acceptance requires physical evidence, not source PASS.

Physical61 failures retained:
- resume61_ipa_plc_pair: first bios, no earlier pending, first reply184chars. Session153448_71958959 opened15:34:48, first playback finished15:35:34, correctiondnc received after expiry; not memory verdict. All observed3captionsegments nativeTimeline true, no visual/audio syncPASS inferred.
- resume61_ipa_python_pair same session153558_3fcc143a: primer misheard 'ngôn ngữ nào cho irobot nói bốn từ', refusedtaxonomy, so noPythonantecedent. Human245heard 'muốn thêm vào tay thật với ai thì sao' accepted beforeexpiry, asks mechanicalhandclarify; no validPythonmemoryproof. Do not globally map irobot into AI robot.
- resume61_full_python_pair: clear Vietnameseprimer replay but no userWAV; audiojournal15:37:35 voicepeak2144RMS, ignoredactive0.19s<0.30s. Keepfailure, do not boost source or lower VAD. Robot gain0.6 and peerreplay0.6, mic1.1 unchanged.

Backend61PID20900/8608 stopped after tests, MQTTWindows4924/Pi1608 kept; Audio2367 unchanged. Source61 fullsuite1929passed4legacy-skips132subtests. Known policy blocker: ownerless45s expires even while activeconversation; no permission in current contract to change timer values/conditions. Need explicit policy decision if valid physicalmulti-turn cannot fit; nofakeface/keepalive/reset.
