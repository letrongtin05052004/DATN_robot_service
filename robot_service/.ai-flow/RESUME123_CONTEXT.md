# Integration brief123 — readonly source excerpts

NativeAPIactual120: transcribe_initial_evidence(wav_bytes,primary,timeout=6) returns {transcript:REALfullvi,head_candidate:None|{heard_term,proposed_term,provider:azure_word_head}}. No fakewholequestion. PLC/Python actualsameWAV3.781/2.985s. Validator122 validate_initial_term_candidate(candidate,primary_raw,session_id,context_turn_count,alternatives=None)->heard/proposed|None requirescandidate provider, raw_stt exact, session_id exact, strictint context_turn_count ==len(session.session_transcript), unknownhead2–4alpha/noncanonical/nameprefixban, canonicalproposalexact, conflictGooglealtsrejected. Pure/no mutation. Correctionvalidatoroldunchanged.

Proposedintegration: listener initial only calls newAPI once, defaultcorrectionstilloldnativeAPI. Afterbefore/aftertoken/context/packetchecks, useREALfullviforoldalternativeflow; independentheadpayload raw/sid/count +3fields, validatedbeforetransport. Attachinitial_term_candidate metadata to ambiguous ANDnormal envelopes/dictfallback. Backendafter rawsecurity check validates againstactualcurrentarchive len BEFORE add_message, forceoralclarification andreuseexistingtechnicalproposal/capture_pending. Actualyesnextturnexistingassistant restoreoriginal. No assistant edit/noalias/gain/VAD/timerchange. Testfixturefake adaptsnewAPI but oldassertionsunchanged. Need read-onlyriskreview, notscopeownershipchanges.

voice_listener.py 2165..2210

                        heard_term = context_before.get('heard_term') if isinstance(context_before, dict) else None
                        candidate_kind = context_before.get('candidate_kind') if isinstance(context_before, dict) else None
                        kind_ok = candidate_kind is None or candidate_kind == 'initial'
                        if candidate_kind == 'initial' and heard_term is not None:
                            kind_ok = False
                        if (
                            isinstance(context_before, dict)
                            and context_before.get('session_id') == sid
                            and type(count) is int
                            and count >= 0
                            and kind_ok
                        ):
                            fb_text = ''
                            try:
                                try:
                                    from src.azure_stt_fallback import transcribe_fallback as _candidate_transcribe
                                except ImportError:
                                    from azure_stt_fallback import transcribe_fallback as _candidate_transcribe
                                fb_text = _candidate_transcribe(raw_wav_bytes)
                            except Exception as cb_err:
                                log(f'Azure STT candidate fallback unavailable: {type(cb_err).__name__}')
                            token_after = None
                            context_after = None
                            try:
                                if callable(getattr(self, 'session_token_callback', None)):
                                    token_after = self.session_token_callback()
                                context_after = self.correction_context_callback(text)
                            except Exception:
                                token_after = None
                                context_after = None
                            if (
                                token_after == token_before
                                and context_after == context_before
                                and isinstance(fb_text, str)
                                and fb_text.strip()
                                and self._session_packet_current()
                            ):
                                if candidate_kind == 'initial':
                                    try:
                                        try:
                                            from src.session_speech_context import detect_technical_alternative
                                        except ImportError:
                                            from session_speech_context import detect_technical_alternative
                                        existing_list = []
                                        if isinstance(stt_info, dict):
                                            raw_alts = stt_info.get('alternatives')

voice_listener.py metadata2400..2416

                                        text=query_to_push,
                                        raw_stt=text,
                                        normalized_query=query_to_push,
                                        alternatives=stt_info.get("alternatives", []) if stt_info else [],
                                        confidence=stt_info.get("confidence") if stt_info else None,
                                        reason=repair_result.get("normalization_reason", ""),
                                        normalization_confidence=repair_result.get("normalization_confidence", 1.0),
                                        needs_clarification=repair_result.get('needs_clarification', False),
                                    )
                                    if asr_candidate and hasattr(payload, 'metadata'):
                                        meta = dict(getattr(payload, 'metadata', None) or {})
                                        meta['asr_candidate'] = asr_candidate
                                        payload.metadata = meta
                                log(f"Pushing query: '{query_to_push}' (raw: '{text}')")
                                safe_print(f"[Voice STT] Active session -> Sending question to Adam AI: '{query_to_push}' (raw: '{text}')")
                                self._publish_voice_query(camera_server, payload)
                    else:

robot_backend.py1233..1271


        if raw_blocked:
            if session:
                session.pending_clarification = None
        elif repair_result["needs_clarification"]:
            # Confidence cao nhưng transcript vô nghĩa hoặc term học thuật mơ hồ => clarify ngắn, không scope guard 'ngoài phạm vi'!
            session.touch()
            ambiguous_term = repair_result.get("ambiguous_term") or speech_ctx.detect_academic_ambiguity(raw_stt, alternatives=alternatives)
            technical_proposal = None
            if raw_stt and alternatives:
                technical_proposal = speech_ctx.detect_technical_alternative(raw_stt, alternatives)
            if technical_proposal:
                heard_term = technical_proposal["heard_term"]
                proposed_term = technical_proposal["proposed_term"]
                quoted_text = f'Bạn nói lại giúp Adam "{heard_term}" là gì nhé, nghe chưa rõ thuật ngữ.'
                clarify_text = quoted_text
                existing_pending = session.pending_clarification if session else None
                if existing_pending and (
                    existing_pending.get("session_id") != session_id
                    or existing_pending.get("original_user_question") != raw_stt
                ):
                    session.pending_clarification = None
                captured = speech_ctx.capture_pending(session, raw_stt, quoted_text)
                if (
                    captured
                    and captured.get("session_id") == session_id
                    and session
                    and session.session_id == session_id
                    and captured.get("original_user_question") == raw_stt
                    and captured.get("heard_term") == heard_term
                ):
                    clarify_text = f'Bạn muốn nói {proposed_term} phải không?'
                    captured["proposed_term"] = proposed_term
                    captured["assistant_question"] = clarify_text
                    session.pending_clarification = captured
                ambiguous_term = heard_term
            elif ambiguous_term:
                clarify_text = f'Bạn nói lại giúp Adam "{ambiguous_term}" là gì nhé, nghe chưa rõ thuật ngữ.'
                speech_ctx.capture_pending(session, raw_stt, clarify_text)

test fixture116..136

    monkeypatch.setattr(vl, 'QueryEnvelope', QueryEnvelope, raising=False)
    alt = alternatives or [{'transcript': raw, 'confidence': 1.0}]
    monkeypatch.setattr(vl, '_recognize_google_phrases', lambda *a, **k: {'alternative': alt}, raising=False)
    monkeypatch.setattr(vl, '_prepare_weak_speech_wav', lambda *a, **k: None, raising=False)
    monkeypatch.setattr(vl, '_run_secondary_confirmation_with_guard', lambda *a, **k: ('', False, False), raising=False)
    def fake_fallback(data):
        calls.append(data)
        if fallback_exc is not None:
            raise fallback_exc
        return fallback_text
    monkeypatch.setattr(az, 'transcribe_fallback', fake_fallback)
    listener._loop()
    return listener, collected, calls, wav


def test_listener_attaches_native_candidate(monkeypatch):
    t = _service_with_assistant()
    try:
        svc = t.service
        expected_count = len(svc.assistant.session_manager.snapshot().session_transcript)
        raw = 'Ý tôi là dnc'
