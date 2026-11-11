'''Native Azure Speech-to-Text fallback (repair65).

Bounded single-flight worker: at most one native recognition request active at
once. Returns a transcript only when the whole audio stream reaches a normal
EOF (session_stopped) within the caller deadline; partial / cancelled / NoMatch
/ SDK error / missing config all yield None so the caller keeps spoken
clarification.

ponytail: a native network call cannot be hard-cancelled from another thread, so
a late call may keep running in the daemon worker after the caller gives up.
Upgrade path: move recognition into a separate worker process when hard cancel
of the native SDK is required.
'''

import io
import math
import re
import sys
import threading
import time
import wave

MIN_PACKET_BYTES = 10 * 1024
MAX_DURATION_S = 30.0
CALLER_DEADLINE_S = 6.0
_NATIVE_WAIT_S = CALLER_DEADLINE_S
MAX_WAV_BYTES = int(MAX_DURATION_S * 16000) * 2 + 64 * 1024

_BASE_HINTS = (
    'Encoder', 'Cơ điện tử', 'IUH', 'Adam',
    'Modbus RTU', 'Modbus TCP', 'RTU', 'TCP',
    'gắp vật', 'gắp vật đang chạy',
    'van năm trên ba', 'van 5/3', 'van năm trên ba tâm đóng',
    'AI dùng để', 'AI dùng để phát hiện lỗi',
    'PID điều khiển tốc độ', 'hệ số tích phân của PID',
    'ngôn ngữ lập trình Python', 'Ý tôi là Python',
)

_FLIGHT_LOCK = threading.Lock()


def _extract_pcm(wav_bytes):
    '''Validate PCM16 mono 16k WAV, return raw PCM frames or None.'''
    if not isinstance(wav_bytes, (bytes, bytearray)):
        return None
    if len(wav_bytes) < MIN_PACKET_BYTES or len(wav_bytes) > MAX_WAV_BYTES:
        return None
    try:
        with wave.open(io.BytesIO(bytes(wav_bytes)), 'rb') as wf:
            if wf.getnchannels() != 1 or wf.getsampwidth() != 2 or wf.getframerate() != 16000:
                return None
            nframes = wf.getnframes()
            if nframes <= 0:
                return None
            duration = nframes / 16000.0
            if duration <= 0 or duration > MAX_DURATION_S:
                return None
            pcm = wf.readframes(nframes)
    except Exception:
        return None
    if not pcm or len(pcm) != nframes * 2:
        return None
    return pcm


def fallback_gate(text, stt_outcome, packet_current):
    '''Empty Google(+weak retry) text, not request error, packet current.'''
    return (not (text and text.strip())) and stt_outcome != 'error' and bool(packet_current)


def fallback_accept(fb_text, packet_current):
    '''Accept Azure text only when non-empty and packet still current.'''
    return bool(fb_text and fb_text.strip()) and bool(packet_current)


def build_fallback_info(text):
    '''Google-compatible stt_info for an Azure fallback transcript.'''
    t = (text or '').strip()
    return {
        'transcript': t,
        'alternatives': [{'transcript': t, 'provider': 'azure'}],
        'alternatives_text': [t],
        'confidence': None,
        'ambiguous': False,
        'reason': 'azure_fallback',
        'provider': 'azure',
    }


def _load_tts_stream():
    try:
        from src import tts_stream as mod
        return mod
    except Exception:
        try:
            import tts_stream as mod
            return mod
        except Exception:
            return None


def _resolve_speech_config():
    mod = _load_tts_stream()
    helper = getattr(mod, '_azure_speech_config', None) if mod is not None else None
    if not callable(helper):
        return None
    try:
        result = helper()
    except Exception:
        return None
    if not (isinstance(result, tuple) and len(result) == 2
            and all(isinstance(x, str) for x in result)):
        return None
    key, region = result
    if not key or not region:
        return None
    try:
        import azure.cognitiveservices.speech as speechsdk
        config = speechsdk.SpeechConfig(subscription=key, region=region)
        config.speech_recognition_language = 'vi-VN'
        return config
    except Exception:
        return None


def _soft_hints():
    hints = list(_BASE_HINTS)
    try:
        from src.domain_phrases import get_dynamic_domain_phrases
        for p in get_dynamic_domain_phrases():
            if p and p not in hints:
                hints.append(p)
    except Exception:
        try:
            from domain_phrases import get_dynamic_domain_phrases
            for p in get_dynamic_domain_phrases():
                if p and p not in hints:
                    hints.append(p)
        except Exception:
            pass
    try:
        from src.speech_terms import ENGLISH_TERMS
    except Exception:
        try:
            from speech_terms import ENGLISH_TERMS
        except Exception:
            ENGLISH_TERMS = ()
    for term in ENGLISH_TERMS:
        s = str(term).strip()
        if s and s not in hints:
            hints.append(s)
    return hints


def _apply_soft_hints(speechsdk, recognizer):
    try:
        grammar = speechsdk.PhraseListGrammar.from_recognizer(recognizer)
    except Exception:
        return
    for hint in _soft_hints():
        try:
            grammar.addPhrase(hint)
        except Exception:
            pass


def _cleanup(recognizer, push):
    try:
        recognizer.stop_continuous_recognition()
    except Exception:
        pass
    try:
        push.close()
    except Exception:
        pass


_ALLOWED_LANGUAGES = ('vi-VN', 'en-US')
_MAX_WORD_CHARS = 100


def _parse_detailed_words(result, pcm_duration_ticks, prev_end=0):
    '''Parse NBest[0].Words from a detailed result; return (words, new_prev_end) or None if invalid.

    Enforces per-word validity (non-whitespace Word, bounded length, int
    offset/duration, within PCM) and cross-event ordering: the first word of
    this event must not start before prev_end carried from prior recognized
    events. Word evidence is preserved verbatim (no strip/sort/rewrite).
    '''
    try:
        raw = getattr(result, 'json', None)
        if not isinstance(raw, str) or not raw:
            return None
        import json as _json
        data = _json.loads(raw)
        nbest = data.get('NBest')
        if not isinstance(nbest, list) or not nbest:
            return None
        first = nbest[0]
        if not isinstance(first, dict):
            return None
        words = first.get('Words')
        if not isinstance(words, list) or not words:
            return None
        cleaned = []
        for w in words:
            if not isinstance(w, dict):
                return None
            word = w.get('Word')
            offset = w.get('Offset')
            duration = w.get('Duration')
            if not isinstance(word, str):
                return None
            if not word.strip() or len(word) > _MAX_WORD_CHARS:
                return None
            if type(offset) is not int or offset < 0:
                return None
            if type(duration) is not int or duration <= 0:
                return None
            end = offset + duration
            if end > pcm_duration_ticks:
                return None
            if offset < prev_end:
                return None
            prev_end = end
            cleaned.append({'Word': word, 'Offset': offset, 'Duration': duration})
        return cleaned, prev_end
    except Exception:
        return None


def _run_native(pcm, *, language='vi-VN', detailed=False):
    try:
        import azure.cognitiveservices.speech as speechsdk
    except Exception:
        return None
    speech_config = _resolve_speech_config()
    if speech_config is None:
        return None
    try:
        speech_config.speech_recognition_language = language
    except Exception:
        return None
    if detailed:
        try:
            speech_config.output_format = speechsdk.OutputFormat.Detailed
            speech_config.request_word_level_timestamps()
        except Exception:
            return None
    try:
        audio_format = speechsdk.audio.AudioStreamFormat(samples_per_second=16000, bits_per_sample=16, channels=1)
        push = speechsdk.audio.PushAudioInputStream(stream_format=audio_format)
        audio_config = speechsdk.audio.AudioConfig(stream=push)
        recognizer = speechsdk.SpeechRecognizer(speech_config=speech_config, audio_config=audio_config)
    except Exception:
        return None

    recognized = []
    words = []
    state = {'canceled': False, 'error': False, 'no_match': False, 'stopped': False}
    stop = threading.Event()
    pcm_duration_ticks = int(len(pcm) / 2 / 16000 * 1e7)
    # Cross-event invariant: prev_end carries across all recognized events so
    # words from later events cannot overlap or go backwards relative to
    # earlier events. Reset only on NoMatch (which clears the stream).
    prev_end = 0

    def on_recognized(evt):
        nonlocal prev_end
        try:
            reason = evt.result.reason
            if reason == speechsdk.ResultReason.NoMatch:
                state['no_match'] = True
                recognized.clear()
                words.clear()
                prev_end = 0
                return
            if state['no_match']:
                return
            if reason == speechsdk.ResultReason.RecognizedSpeech:
                piece = (evt.result.text or '').strip()
                if detailed:
                    # Rich contract: recognized event text must be non-empty
                    # even when Words are present.
                    if not piece:
                        state['error'] = True
                        stop.set()
                        return
                    parsed = _parse_detailed_words(evt.result, pcm_duration_ticks, prev_end)
                    if parsed is None:
                        state['error'] = True
                        stop.set()
                        return
                    parsed_words, prev_end = parsed
                    recognized.append(piece)
                    words.extend(parsed_words)
                else:
                    if piece:
                        recognized.append(piece)
        except Exception:
            state['error'] = True
            stop.set()

    def on_canceled(evt):
        try:
            result = evt.result
            if result.reason == speechsdk.ResultReason.Canceled:
                details = getattr(result, 'cancellation_details', None)
                if details is None:
                    details = speechsdk.CancellationDetails(result)
                reason = details.reason
                if reason == speechsdk.CancellationReason.EndOfStream:
                    return
                if reason == speechsdk.CancellationReason.Error:
                    state['error'] = True
                state['canceled'] = True
        except Exception:
            state['error'] = True
        stop.set()

    def on_session_stopped(evt):
        state['stopped'] = True
        stop.set()

    for event, handler in (
        (getattr(recognizer, 'recognized', None), on_recognized),
        (getattr(recognizer, 'canceled', None), on_canceled),
        (getattr(recognizer, 'session_stopped', None), on_session_stopped),
    ):
        try:
            if event is not None:
                event.connect(handler)
        except Exception:
            pass

    _apply_soft_hints(speechsdk, recognizer)

    try:
        recognizer.start_continuous_recognition()
    except Exception:
        _cleanup(recognizer, push)
        return None

    try:
        push.write(pcm)
        push.close()
        pcm_duration_s = len(pcm) / 32000.0
        wait_s = max(_NATIVE_WAIT_S, pcm_duration_s + 4.0)
        stop.wait(wait_s)
        if not stop.is_set():
            return None
        if state['canceled'] or state['error'] or state['no_match']:
            return None
        if not recognized:
            return None
        transcript = ' '.join(recognized).strip()
        if not transcript:
            return None
        if not detailed:
            return transcript
        if not state['stopped']:
            return None
        if not words:
            return None
        return {
            'transcript': transcript,
            'words': words,
            'language': language,
            'complete_eof': True,
        }
    except Exception:
        return None
    finally:
        _cleanup(recognizer, push)


def transcribe_fallback(wav_bytes, timeout=CALLER_DEADLINE_S, *, language='vi-VN', detailed=False):
    '''Return transcript text (or rich dict when detailed) via bounded single-flight native Azure call, else None.'''
    if language not in _ALLOWED_LANGUAGES:
        return None
    if type(detailed) is not bool:
        return None
    pcm = _extract_pcm(wav_bytes)
    if pcm is None:
        return None
    if not _FLIGHT_LOCK.acquire(blocking=False):
        return None
    result = {'value': None}
    done = threading.Event()

    def worker():
        try:
            if language == 'vi-VN' and detailed is False:
                result['value'] = _run_native(pcm)
            else:
                result['value'] = _run_native(pcm, language=language, detailed=detailed)
        except Exception:
            result['value'] = None
        finally:
            done.set()
            try:
                _FLIGHT_LOCK.release()
            except RuntimeError:
                pass

    try:
        threading.Thread(target=worker, name='azure-stt-fallback', daemon=True).start()
    except Exception:
        try:
            _FLIGHT_LOCK.release()
        except RuntimeError:
            pass
        return None

    if not done.wait(timeout):
        return None
    return result['value']


# --- repair117: native initial evidence (helper-only, no integration) ---

_TICKS_PER_SAMPLE = 625  # 1e7 ticks/s / 16000 samples/s
_HEAD_MIN_WORDS = 2
_HEAD_MAX_WORDS = 4
_HEAD_MAX_CHARS = 40
_RICH_HEAD_MAX_WORDS = 8
_HEAD_TOKEN_RE = re.compile(r'^[A-Za-z0-9]+[.!?]?$')


def _load_session_helpers():
    try:
        from src.session_speech_context import (
            verify_functional_subject,
            canonical_correction_token,
            detect_technical_alternative,
            _TECH_ALT_NAME_PREFIX_RE,
        )
    except Exception:
        try:
            from session_speech_context import (
                verify_functional_subject,
                canonical_correction_token,
                detect_technical_alternative,
                _TECH_ALT_NAME_PREFIX_RE,
            )
        except Exception:
            return None
    return {
        'verify_functional_subject': verify_functional_subject,
        'canonical_correction_token': canonical_correction_token,
        'detect_technical_alternative': detect_technical_alternative,
        '_TECH_ALT_NAME_PREFIX_RE': _TECH_ALT_NAME_PREFIX_RE,
    }


_SESSION_HELPERS = _load_session_helpers()


def _rich_words_valid(rich, pcm_duration_ticks):
    '''Validate rich dict shape and word evidence; return flattened words or None.'''
    if not isinstance(rich, dict):
        return None
    if rich.get('complete_eof') is not True:
        return None
    if rich.get('language') != 'vi-VN':
        return None
    transcript = rich.get('transcript')
    if not isinstance(transcript, str) or not transcript.strip():
        return None
    words = rich.get('words')
    if not isinstance(words, list) or not words:
        return None
    flat = []
    prev_end = 0
    for w in words:
        if not isinstance(w, dict):
            return None
        word = w.get('Word')
        offset = w.get('Offset')
        duration = w.get('Duration')
        if not isinstance(word, str) or not word.strip():
            return None
        if type(offset) is not int or offset < 0:
            return None
        if type(duration) is not int or duration <= 0:
            return None
        end = offset + duration
        if end > pcm_duration_ticks:
            return None
        if offset < prev_end:
            return None
        prev_end = end
        flat.append({'Word': word, 'Offset': offset, 'Duration': duration})
    return flat


def _tokenize_unicode(text):
    '''Unicode word tokens via re.findall; trailing punctuation allowed.'''
    if not isinstance(text, str):
        return None
    return re.findall(r'[^\W_]+', text.casefold())


def _verify_functional_subject(primary):
    '''Delegate to session_speech_context.verify_functional_subject.'''
    if _SESSION_HELPERS is None:
        return None
    try:
        return _SESSION_HELPERS['verify_functional_subject'](primary, '')
    except Exception:
        return None


def leading_term_wav(wav_bytes, primary, rich):
    '''Crop PCM at the real suffix word Offset; return WAV bytes or None.'''
    pcm = _extract_pcm(wav_bytes)
    if pcm is None:
        return None
    pcm_duration_ticks = int(len(pcm) / 2 / 16000 * 1e7)
    flat = _rich_words_valid(rich, pcm_duration_ticks)
    if flat is None:
        return None
    transcript = rich['transcript']
    rich_tokens = _tokenize_unicode(transcript)
    if rich_tokens is None:
        return None
    if len(rich_tokens) != len(flat):
        return None
    for token, word in zip(rich_tokens, flat):
        word_tokens = _tokenize_unicode(word['Word'])
        if word_tokens is None or len(word_tokens) != 1:
            return None
        if token != word_tokens[0]:
            return None
    subject = _verify_functional_subject(primary)
    if subject is None:
        return None
    subject_tokens = _tokenize_unicode(subject)
    if not subject_tokens:
        return None
    if not (_HEAD_MIN_WORDS <= len(subject_tokens) <= _HEAD_MAX_WORDS):
        return None
    if len(subject) > _HEAD_MAX_CHARS:
        return None
    if not all(t.isalpha() for t in subject_tokens):
        return None
    if _SESSION_HELPERS is not None:
        try:
            if _SESSION_HELPERS['canonical_correction_token'](subject) is not None:
                return None
        except Exception:
            return None
        try:
            if _SESSION_HELPERS['_TECH_ALT_NAME_PREFIX_RE'].search(subject.rsplit(None, 1)[0] + ' '):
                return None
        except Exception:
            return None
    primary_tokens = _tokenize_unicode(primary)
    if not primary_tokens:
        return None
    if len(primary_tokens) <= len(subject_tokens):
        return None
    # Primary must start exactly at the head (no mid-sentence cut).
    for i, token in enumerate(subject_tokens):
        if token != primary_tokens[i]:
            return None
    suffix_primary = primary_tokens[len(subject_tokens):]
    if not suffix_primary:
        return None
    if len(suffix_primary) > len(rich_tokens):
        return None
    suffix_rich = rich_tokens[-len(suffix_primary):]
    if suffix_primary != suffix_rich:
        return None
    rich_head_len = len(rich_tokens) - len(suffix_primary)
    if not (1 <= rich_head_len <= _RICH_HEAD_MAX_WORDS):
        return None
    boundary = flat[rich_head_len]['Offset']
    head_end = max(w['Offset'] + w['Duration'] for w in flat[:rich_head_len])
    if not (head_end <= boundary < pcm_duration_ticks):
        return None
    if boundary <= 0:
        return None
    samples = boundary // _TICKS_PER_SAMPLE
    if samples <= 0:
        return None
    crop_pcm = pcm[:samples * 2]
    if not crop_pcm:
        return None
    out = io.BytesIO()
    try:
        with wave.open(out, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(crop_pcm)
    except Exception:
        return None
    return out.getvalue()


def _canonical_head_token(raw):
    '''Return canonical token when raw is exactly one ASCII alnum token (+optional .!?).'''
    if not isinstance(raw, str):
        return None
    if not _HEAD_TOKEN_RE.fullmatch(raw):
        return None
    stripped = raw.rstrip('.!?')
    if not stripped:
        return None
    if _SESSION_HELPERS is None:
        return None
    try:
        canonical = _SESSION_HELPERS['canonical_correction_token'](stripped)
    except Exception:
        return None
    if not isinstance(canonical, str) or not canonical:
        return None
    return canonical


def transcribe_initial_evidence(wav_bytes, primary, timeout=CALLER_DEADLINE_S):
    '''One detailed vi-VN full call + optional en-US head call under one <=6s budget.'''
    if type(timeout) is bool:
        return None
    if not isinstance(timeout, (int, float)):
        return None
    if not math.isfinite(timeout) or timeout <= 0 or timeout > CALLER_DEADLINE_S:
        return None
    if _extract_pcm(wav_bytes) is None:
        return None
    deadline = time.monotonic() + float(timeout)
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return None
    full = transcribe_fallback(wav_bytes, timeout=remaining, detailed=True)
    if not isinstance(full, dict):
        return None
    actual = full.get('transcript')
    if not isinstance(actual, str) or not actual.strip():
        return None
    pcm = _extract_pcm(wav_bytes)
    if pcm is None:
        return None
    pcm_duration_ticks = int(len(pcm) / 2 / 16000 * 1e7)
    if _rich_words_valid(full, pcm_duration_ticks) is None:
        return None
    result = {'transcript': actual, 'head_candidate': None}
    if _SESSION_HELPERS is not None:
        try:
            proposal = _SESSION_HELPERS['detect_technical_alternative'](primary, [actual])
        except Exception:
            proposal = None
        if proposal:
            return result
    cropped = leading_term_wav(wav_bytes, primary, full)
    if cropped is None:
        return result
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return result
    head = transcribe_fallback(cropped, timeout=remaining, language='en-US')
    if not isinstance(head, str):
        return result
    canonical = _canonical_head_token(head)
    if canonical is None:
        return result
    heard = _verify_functional_subject(primary)
    if heard is None:
        return result
    result['head_candidate'] = {
        'heard_term': heard,
        'proposed_term': canonical,
        'provider': 'azure_word_head',
    }
    return result
