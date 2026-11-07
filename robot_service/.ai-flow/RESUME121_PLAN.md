# repair121 — validator term-only tại ranh giới transport

DeepSeek chỉ AI ADAM/src/session_speech_context.py. Gemini reviewbackend, Codex tests. Native12079PASS +2liveWAVheadproposals under6s; chưaintegrated. Không audio/caller/Flutter/gain/VAD/timeredit.

Thêm `validate_initial_term_candidate(candidate, primary_raw, session_id, context_turn_count, alternatives=None)` trả `{heard_term,proposed_term}` hoặcNone; không thayvalidate_asr_candidate correctioncũ.

- candidate phải dict provider exactazure_word_head, raw_stt exactprimary_raw khôngstrip, session_id exactcurrent nonemptybounded _CANDIDATE_MAX_SESSION. primarystrnonempty<=240; context_turn_count strictint>=0khôngbool, candidatecountexactcurrent.
- actualheard=verify_functional_subject(primary_raw,''); subject2–4alpha whitespacewords<=40 noncanonical, nameprefix regex existing guard dùng prefix before finalheadword; candidateheard_term exactheardstr, khôngnormalizeforcomparison. Không đại từai/knowncanonical, khôngsingleword, URL/command/compoundframe existinghelperalreadyreject. Khôngcapitalizednameban/aliases.
- candidateproposed_term nonemptystr, exactcanonical_correction_token(term)==term; chỉ catalog hiệncó, khôngfuzzy. Candidatekhôngđượctranscriptfield (term-only schema, khôngfullquestiongiả), nhưng extraotherfieldsignore hoặc reject cảunknownkeys nếutests/contracts nhấtquán.
- alternatives None=>[], otherwise list/tuple<=8, malformedtype=>None. Với từng alt, existing detect_technical_alternative(primary,[alt]); nếu một proposal khácproposedterm reject, khôngưu tiênAzure. Khôngbỏstringalternatives. Samecanonicalagreementallowed. Khôngmutatecandidate/raw/alts/history. No sessionwrites/remember/LLM ởvalidator.

Nativehead falsepositive vẫnpossible; validator chỉbindmetadata, không chứngminhsemantictruth; ALWAYS oralproposal + actual spokenyes trướcrestorequestion trongintegration122. FactualknowledgeH3 separateOPEN. Acceptance artifact review_initial_head121.py +existingASR/context/technicalalternative regressions. BaselineAPIabsent expectedFAIL; Codex independently verify. Integration122 source3filelistener/backend/testfixtureexplicitownership, không codingđồngthời.
