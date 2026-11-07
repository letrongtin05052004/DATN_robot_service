# repair109 — acoustic candidate bound to exact current heard term

Baseline `pytest_context109_baseline.xml`:5FAIL21PASS2.09s;107mixed guard now independent71PASS2.81s. Root: global pronoun/name exclusion rejects `Ý tôi là em cô đơn` before same-WAV Azure. Keep default grammar exclusion and raw transcripts. No literal phrase alias.

## Ownership / interface

DeepSeek owns four files only, constrained functions below. Codex artifact tests/acceptance; Gemini backend review. Single coding executor. No Flutter/audio-service/provider timeout/VAD/gain/timer/IPA changes.

1. `session_speech_context.py extract_unknown_correction_phrase(text, expected_heard=None)`: default behavior identical. Optional fallback only simple existing explicit correction prefix +2–4 Unicode letter words, <=40chars; payload casefold/whitespace-equals exact expected heard term, not canonical already. No anchored fallback widening. No aliases/fuzzy/global blacklist removal. Caller must bind expected heard to real current pending, this function alone is NOT security authority.
2. `validate_asr_candidate`: optional candidate `heard_term` requires valid nonnegative integer `context_turn_count` (not bool), bounded2–4letter-word heard<=40, primary contextual payload exactly matches. Preserve provider/from_stt/raw/session/knownprimary/secondarycanonical/anchor checks. Return validated heard_term with term/count. No heard field: old behavior unchanged. No automatic replacement.
3. `select_asr_candidate_frame`: special heard_term candidate only actual CURRENT SESSION pending; actual slot exactly matches expected heard, current transcript length matches context_turn_count, one original occurrence; NO adjacent fallback for this context-bound form. Old candidates unchanged. Metadata cannot bind new/old/other slot.
4. `robot_backend.py _get_listener_correction_context`: when default parser fails, derive existing frame from actual snapshot/current same-session pending; contextualparse raw against actual slot. Keep statebusy/session/raw/originalsecurity/domain checks ALL intact. Only this special path returns heard_term alongside existing session_id/context_turn_count. Normal path dict unchanged.
5. `voice_listener.py` existing same-WAV callback path: thread optional heard_term from validated context_before (context_after must equal), to BOTH candidate validator input AND transported asr_candidate dict. Do not silently normalize query. Keep raw/alternatives immutable, packet/session/count checks,6s nativeEOF guards.
6. `assistant.py stream_answer` `_explicit_unknown` computation: default parse first. If none, use actual current same-session pendingframe slot for contextualparser. Necessary because existing `elif (_explicit_target or _explicit_unknown)` gates `_asr_proposal`; NO frontend replacement, oralproposal+spokenyes remains required. Existing raw/originalsafety checks remain ahead of action. Without candidate, keep original pending and ask oralclarify; no invented canonical.

## Acceptance / validation

Run109+107 artifact tests, existing ASR confirmation/transport/unknowncorrection/security suites. Do not edit their oracles. Verify listener actualsameWAV invokes once, carries heard metadata, assistant onlyproposes then real yes restores originalintent and rawarchive. Negative name/pronoun default, mismatch, missingcount/bool/stale/session/unsafe/newtopic. Codex independently checkheldouts and full backend OFF, then fresh candidate physical standardencoder+yes/oralcorrection, broaderterms. AllclosingG01–G12 remainOPEN.

Gemini proposal to change onlycallback rejected: validator and assistant guard still reject. Gemini frontend silentreplacement/noassistantedit claim rejected by actual5978source and failingintegrationtest. Do not use field `heard_span` or `turn_count` (actual heard_term/context_turn_count). No safety100%claim from pending; security is checked at callers/action.
