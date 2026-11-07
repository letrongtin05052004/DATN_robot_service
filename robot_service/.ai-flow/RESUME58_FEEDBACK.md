# repair58B — exact failures, avoid invented APIs

58 firstbatch applied source/tests, failed5+1skip; secondround prompt29272 exceeded28000, no second edits. Do NOT interpret as noappchanges. Backend stopped, MQTT4924/1608 preserved. Fix owned assistant classifier + newtest only thisbatch; helper anchored mechanism already works physicalrawpoc with bio-calt.

## Classification regressions

New `_IUH_CURRICULUM_MARKERS` generic `chuong trinh` falsely labels PLC software programs. `_IUH_STUDY_GRAMMAR_RE` generic `mon` matches Vietnamese mòn after folding; `hoc` matches learning principles/research. `_IUH_ACADEMIC_SUBJECTS` lists PLC/Python/robot/PC/POC as academic institution/degree subjects and bare PLC as curriculum: WRONG. Remove this newly-added list+helpers, don't add blacklist to patch each sentence. Use narrowly academic SUBJECT (ngành/khoa/sinh viên/chương trình đào tạo/Cơ điện tử/Cơ khí/Chế tạo máy) together with teaching/enrollment grammar (`có học`, `có dạy`, `học những/các môn`, `học phần`), not any occurrence học/môn. Restore original two explicit chươngtrìnhhọc/đàotạo markers plus họcphần/mônhọc only if appropriateacademic context. `chương trình PLC điều khiển servo` software must remain publictechnical. Bare followup is `có học SCADA không?`, NOT bare `PLC`/`PLC không?`/`Python ạ` (these may be correction/technical subject, must not classifycurriculum by termalone). Preserve explicitIUH/source requirement, general/selfstudy/other-school exceptions; no hardcoded PLC case.

Known unresolved ambiguity bio-c should NOT be confidently classified curriculum before semanticclarification. Use existing speech_ctx.detect_academic_ambiguity(question) to leave ambiguous term for clarification (voice flow handlesbeforeprovider); preserve legacy text FakeDeepSeekclarify path. Don't treat unknownnoise as courseclaim. Query `ngành cơ điện tử y sinh học những gì?` asks researchfield generally, not verifiedIUH degree; keep domainprovider. `Python dùng để kiểm tra độ mòn dao phay bằng camera như thế nào?` and recall `Với Python, mục tiêu kiểm tra đã nói lúc đầu của mình là gì?` must not be curriculum. Existing fullarchive test failed because earlier response got blocked, NOT archive data structure failure. Do not edit oldtests.

## New tests MUST use exact real imports/APIs, no skips/guessing/reflection

`from src.session_speech_context import detect_academic_ambiguity`
`from src.voice_listener import repair_stt_semantic` (NOT from session_speech_context, NOT getattr with skip)
`from src.assistant import _is_iuh_curriculum_query`
`from tests import test_session_transport_20261017 as transport`
`fixture=transport.TestSessionTransport20261017(); fixture.setUp(); service=fixture.service`
`service.speak_text=MagicMock(); service._dispatch_runtime_emotion=MagicMock()`
`service.process_question(envelope)` returnsNone, not iterator; do NOT import nonexistent backend module or use _consume/_import_test_module/inspect/getattr/hasattr/pytest.skip. No need patchTTS for first localclarify; speak_text is mocked. Backend envelope: text/raw_stt/normalized_query rawpoc, alternatives actualfullframe bio-c/bioc, confidence.90578, reason clean_transcript, needs_clarification=False, normalization_confidence1.0. This tests REALrepair, NOT presetneedsclarifyTrue.

Assert state.pending_clarification EXACT heard_term=poc and original_user_question=raw; provider.calls==0; speak_text calledonce and quotesrawpoc. Then for EACH target PLC/SCADA/IoT/Python (freshfixture each) `''.join(service.assistant.stream_answer('ý tôi là '+target, from_stt=True, raw_stt=...))`. Exact state.last_resolved_query restored complete original frame with target, pendingNone, originalraw archived andcorrection raw preserved; no SAFE_REFUSAL. Never repr(state) contains term, never checkvacuous empty.

Current newpositive param (primarypoc, altdoc) WRONG: altdoc has no ambiguitymarker, cannot infer sameframe ambiguity. Fix to (poc,bio-c),(doc,bioc),(zoc,bai-o-c) and add doc-onlyalt NEGATIVE. Keep unrelated/changednegation/legitimatePCPOCbio/unsafe negatives. Replace new barepositivePLCkhông with `có học SCADA không?` and add barePLCkhông negative. No legacyexpect weakened.

Legacy command all5files in manifest, outputmust0skip on newfile. Bounded exactgrammar, small diff, no new genericframework. Report remainingerrors honestly.
