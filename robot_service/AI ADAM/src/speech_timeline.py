"""Native Azure speech timing helper (deterministic normalizer-based alignment)."""
from __future__ import annotations

import hashlib
import importlib
import math
import threading
import time
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

_MAX_WORDS = 4096
_MAX_VISEMES = 20000
_MAX_DURATION_MS = 300000


def _nfc(text: str) -> str:
    return unicodedata.normalize('NFC', text)


def _safe_positive_float(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        f = float(value)
    except OverflowError:
        return None
    if not math.isfinite(f) or f <= 0:
        return None
    return f


def _safe_nonnegative_float(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        f = float(value)
    except OverflowError:
        return None
    if not math.isfinite(f) or f < 0:
        return None
    return f


def _safe_exact_int(value: Any) -> Optional[int]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _get_normalize_tts_text():
    try:
        from src.tts_stream import normalize_tts_text
        return normalize_tts_text
    except ImportError:
        return None


def _valid_utf16_boundary(text: str, index: int) -> bool:
    if index <= 0 or index >= len(text.encode('utf-16-le')) // 2:
        return True
    code_units = text.encode('utf-16-le')
    high = code_units[2*(index-1)] | (code_units[2*(index-1)+1] << 8)
    low = code_units[2*index] | (code_units[2*index+1] << 8)
    return not (0xD800 <= high <= 0xDBFF and 0xDC00 <= low <= 0xDFFF)


def _build_canonical_prefix_table(display_text: str) -> Optional[List[Tuple[int, int]]]:
    """Build mapping from spoken offsets (NFC code point lengths) to display UTF-16 ends.
    Returns list of (spoken_end, display_end) sorted by spoken_end.
    Uses normalize_tts_text on prefixes, requiring exact match for whole text.
    """
    norm_fn = _get_normalize_tts_text()
    if norm_fn is None:
        return None
    try:
        full_spoken = norm_fn(display_text)
    except Exception:
        return None
    if not isinstance(full_spoken, str):
        return None

    prefix_table = []
    display_prefix = ''
    spoken_prefix = ''
    # Iterate over nonspace spans, preserving original spaces in display_prefix
    import re
    for match in re.finditer(r'\S+', display_text):
        display_prefix = display_text[:match.end()]
        try:
            spoken_prefix = norm_fn(display_prefix)
        except Exception:
            return None
        spoken_end = len(_nfc(spoken_prefix))
        display_end = len(display_prefix.encode('utf-16-le')) // 2
        prefix_table.append((spoken_end, display_end))
    # Verify full text match
    if _nfc(full_spoken) != _nfc(spoken_prefix):
        return None
    return prefix_table


def _build_word_mapping(
    display_text: str, spoken_text: str, words: List[Dict[str, Any]]
) -> Optional[List[Dict[str, Any]]]:
    """Map SDK word events to display UTF-16 end indices.
    Returns list of dicts with offset_ms and end, merging same ends.
    """
    norm_fn = _get_normalize_tts_text()
    if norm_fn is None:
        return None
    try:
        normalized_full = norm_fn(display_text)
    except Exception:
        return None
    if _nfc(normalized_full) != _nfc(spoken_text):
        return None

    prefix_table = _build_canonical_prefix_table(display_text)
    if prefix_table is None:
        return None

    # Map each word sequentially
    result = []
    search_cursor = 0  # in NFC-normalized spoken_text
    spoken_nfc = _nfc(spoken_text)
    prev_offset = -1.0
    for w in words:
        if not isinstance(w, dict) or 'text' not in w or 'offset_ms' not in w:
            return None
        word_text = w['text']
        offset_ms = w['offset_ms']
        if not isinstance(word_text, str) or not word_text:
            return None
        if isinstance(offset_ms, bool) or not isinstance(offset_ms, (int, float)):
            return None
        offset_f = _safe_nonnegative_float(offset_ms)
        if offset_f is None:
            return None
        if offset_f < prev_offset:
            return None
        prev_offset = offset_f
        word_nfc = _nfc(word_text)
        found_idx = spoken_nfc.find(word_nfc, search_cursor)
        if found_idx == -1:
            return None
        spoken_end = found_idx + len(word_nfc)
        # Find earliest prefix with spoken_end >= this
        chosen_display_end = None
        for spoken_pref_end, display_pref_end in prefix_table:
            if spoken_pref_end >= spoken_end:
                chosen_display_end = display_pref_end
                break
        if chosen_display_end is None:
            return None
        # Merge same end: keep first offset
        if not result or result[-1]['end'] != chosen_display_end:
            result.append({'offset_ms': offset_f, 'end': chosen_display_end})
        search_cursor = found_idx + len(word_nfc)
    return result


def synthesize_timed(
    display_text: str,
    spoken_text: str,
    ssml: str,
    key: str,
    region: str,
    timeout: float = 8.0
) -> Tuple[bytes, Optional[Dict[str, Any]], str]:
    if not isinstance(display_text, str) or not isinstance(spoken_text, str) or not isinstance(ssml, str):
        return b'', None, 'invalid input types'
    if not key or not region:
        return b'', None, 'missing Azure credentials'
    timeout_f = _safe_positive_float(timeout)
    if timeout_f is None or timeout_f > 30:
        return b'', None, 'invalid timeout'

    try:
        speechsdk = importlib.import_module('azure.cognitiveservices.speech')
    except Exception:
        return b'', None, 'Azure SDK import failed'

    completion_event = threading.Event()
    closed_event = threading.Event()
    word_events: List[Dict[str, Any]] = []
    viseme_events: List[Dict[str, Any]] = []
    result_holder: Dict[str, Any] = {}
    result_lock = threading.Lock()
    callback_count = 0
    max_callbacks = 100000
    words_cap = 4096
    visemes_cap = 20000
    overflow_failure = False

    def store_result(result):
        nonlocal overflow_failure
        with result_lock:
            if 'result' not in result_holder:
                result_holder['result'] = result
                completion_event.set()
                closed_event.set()

    def on_word_boundary(evt):
        nonlocal callback_count, overflow_failure
        if closed_event.is_set():
            return
        if callback_count >= max_callbacks:
            overflow_failure = True
            closed_event.set()
            return
        callback_count += 1
        try:
            offset_ms = evt.audio_offset / 10000.0
            text = evt.text
            if len(word_events) >= words_cap:
                overflow_failure = True
                closed_event.set()
                return
            word_events.append({'text': text, 'offset_ms': offset_ms})
        except Exception:
            pass

    def on_viseme(evt):
        nonlocal callback_count, overflow_failure
        if closed_event.is_set():
            return
        if callback_count >= max_callbacks:
            overflow_failure = True
            closed_event.set()
            return
        callback_count += 1
        try:
            offset_ms = evt.audio_offset / 10000.0
            viseme_id = evt.viseme_id
            if len(viseme_events) >= visemes_cap:
                overflow_failure = True
                closed_event.set()
                return
            viseme_events.append({'id': viseme_id, 'offset_ms': offset_ms})
        except Exception:
            pass

    def on_completed(evt):
        nonlocal callback_count
        if closed_event.is_set():
            return
        if callback_count >= max_callbacks:
            overflow_failure = True
            closed_event.set()
            return
        callback_count += 1
        store_result(evt.result)

    def on_canceled(evt):
        nonlocal callback_count
        if closed_event.is_set():
            return
        if callback_count >= max_callbacks:
            overflow_failure = True
            closed_event.set()
            return
        callback_count += 1
        store_result(evt.result)

    def worker(future):
        try:
            result = future.get()
            store_result(result)
        except Exception:
            with result_lock:
                if 'error' not in result_holder:
                    result_holder['error'] = 'synthesis worker exception'
                    completion_event.set()
                    closed_event.set()

    synthesizer = None
    try:
        speech_config = speechsdk.SpeechConfig(subscription=key, region=region)
        speech_config.set_speech_synthesis_output_format(
            speechsdk.SpeechSynthesisOutputFormat.Audio16Khz128KBitRateMonoMp3
        )
        speech_config.set_property(
            speechsdk.PropertyId.SpeechServiceResponse_RequestWordBoundary, 'true'
        )
        synthesizer = speechsdk.SpeechSynthesizer(speech_config=speech_config, audio_config=None)
        synthesizer.synthesis_word_boundary.connect(on_word_boundary)
        synthesizer.viseme_received.connect(on_viseme)
        synthesizer.synthesis_completed.connect(on_completed)
        synthesizer.synthesis_canceled.connect(on_canceled)

        future = synthesizer.speak_ssml_async(ssml)

        if future is not None and callable(getattr(future, 'get', None)):
            worker_thread = threading.Thread(target=worker, args=(future,), daemon=True)
            worker_thread.start()

        deadline = time.monotonic() + timeout_f
        try:
            remaining = deadline - time.monotonic()
            if remaining > 0:
                completion_event.wait(remaining)
        except Exception:
            pass

        if not completion_event.is_set():
            # Timeout
            closed_event.set()
            try:
                synthesizer.stop_speaking_async()
            except Exception:
                pass
            return b'', None, 'timeout'

        if 'error' in result_holder:
            return b'', None, result_holder['error']

        if overflow_failure:
            return b'', None, 'callback overflow'

        result = result_holder.get('result')
        if result is None:
            return b'', None, 'no synthesis result'

        if result.reason == speechsdk.ResultReason.Canceled:
            return b'', None, 'canceled'
        if result.reason != speechsdk.ResultReason.SynthesizingAudioCompleted:
            return b'', None, 'unexpected result reason'

        audio_bytes = result.audio_data
        if not audio_bytes:
            return b'', None, 'no audio data'

        duration_ms = None
        if hasattr(result, 'audio_duration') and result.audio_duration is not None:
            try:
                duration_ms = result.audio_duration.total_seconds() * 1000.0
            except AttributeError:
                duration_ms = None
        if duration_ms is None:
            return audio_bytes, None, 'missing audio duration'

        visemes = [{'offset_ms': v['offset_ms'], 'id': v['id']} for v in viseme_events]
        timing = build_timeline(display_text, spoken_text, word_events, visemes, duration_ms, audio_bytes)
        if timing is None:
            return audio_bytes, None, 'timing construction failed'
        return audio_bytes, timing, 'ok'

    except Exception:
        closed_event.set()
        return b'', None, 'synthesis start failed'
    finally:
        if synthesizer is not None:
            try:
                synthesizer.synthesis_word_boundary.disconnect_all()
            except Exception:
                pass
            try:
                synthesizer.viseme_received.disconnect_all()
            except Exception:
                pass
            try:
                synthesizer.synthesis_completed.disconnect_all()
            except Exception:
                pass
            try:
                synthesizer.synthesis_canceled.disconnect_all()
            except Exception:
                pass


def validate_timing(timing: Any, text: str) -> Optional[Dict[str, Any]]:
    if not isinstance(text, str):
        return None
    if not isinstance(timing, dict):
        return None
    version = timing.get('version')
    if type(version) is not int or version != 1:
        return None
    if timing.get('source') not in ('azure', 'edge'):
        return None
    words = timing.get('words')
    visemes = timing.get('visemes')
    duration_ms = timing.get('duration_ms')
    audio_sha256 = timing.get('audio_sha256')
    if not isinstance(words, list) or not isinstance(visemes, list):
        return None
    if not words or (timing.get('source') == 'azure' and not visemes):
        return None
    if len(words) > _MAX_WORDS or len(visemes) > _MAX_VISEMES:
        return None
    duration = _safe_positive_float(duration_ms)
    if duration is None or duration > _MAX_DURATION_MS:
        return None
    if not isinstance(audio_sha256, str) or len(audio_sha256) != 64:
        return None
    if not all(c in '0123456789abcdef' for c in audio_sha256):
        return None

    try:
        text_utf16_bytes = text.encode('utf-16-le')
    except UnicodeEncodeError:
        return None
    text_utf16_len = len(text_utf16_bytes) // 2
    prev_end = 0
    prev_offset = -1.0
    for w in words:
        if not isinstance(w, dict):
            return None
        offset = _safe_nonnegative_float(w.get('offset_ms'))
        end = _safe_exact_int(w.get('end'))
        if offset is None or end is None:
            return None
        if offset < prev_offset:
            return None
        if end <= prev_end:
            return None
        if end > text_utf16_len:
            return None
        if not _valid_utf16_boundary(text, end):
            return None
        prev_offset = offset
        prev_end = end

    prev_vis_offset = -1.0
    for v in visemes:
        if not isinstance(v, dict):
            return None
        offset = _safe_nonnegative_float(v.get('offset_ms'))
        vid = _safe_exact_int(v.get('id'))
        if offset is None or vid is None:
            return None
        if vid < 0 or vid > 21:
            return None
        if offset < prev_vis_offset:
            return None
        prev_vis_offset = offset

    if words[-1]['offset_ms'] > duration or (visemes and visemes[-1]['offset_ms'] > duration):
        return None

    normalized_words = [{'offset_ms': w['offset_ms'], 'end': w['end']} for w in words]
    normalized_visemes = [{'offset_ms': v['offset_ms'], 'id': v['id']} for v in visemes]
    return {
        'version': 1,
        'source': timing['source'],
        'words': normalized_words,
        'visemes': normalized_visemes,
        'duration_ms': duration,
        'audio_sha256': audio_sha256.lower()
    }


def build_timeline(
    display_text: str,
    spoken_text: str,
    words: List[Dict[str, Any]],
    visemes: List[Dict[str, Any]],
    duration_ms: float,
    audio: bytes,
    source: str = 'azure'
) -> Optional[Dict[str, Any]]:
    if not isinstance(display_text, str) or not isinstance(spoken_text, str):
        return None
    if not isinstance(audio, bytes):
        return None
    try:
        display_text.encode('utf-16-le')
        spoken_text.encode('utf-16-le')
    except UnicodeEncodeError:
        return None
    if not isinstance(words, list) or not isinstance(visemes, list):
        return None
    if not words or (source == 'azure' and not visemes):
        return None
    if len(words) > _MAX_WORDS or len(visemes) > _MAX_VISEMES:
        return None
    duration = _safe_positive_float(duration_ms)
    if duration is None or duration > _MAX_DURATION_MS:
        return None
    for w in words:
        if not isinstance(w, dict) or 'text' not in w or 'offset_ms' not in w:
            return None
        if not isinstance(w['text'], str) or not w['text']:
            return None
        offset = _safe_nonnegative_float(w['offset_ms'])
        if offset is None or offset > duration:
            return None
    for v in visemes:
        if not isinstance(v, dict) or 'offset_ms' not in v or 'id' not in v:
            return None
        offset = _safe_nonnegative_float(v['offset_ms'])
        if offset is None or offset > duration:
            return None
        if isinstance(v['id'], bool) or not isinstance(v['id'], int):
            return None
        if v['id'] < 0 or v['id'] > 21:
            return None
    mapped_words = _build_word_mapping(display_text, spoken_text, words)
    if mapped_words is None:
        return None
    timing = {
        'version': 1,
        'source': source,
        'words': mapped_words,
        'visemes': [{'offset_ms': v['offset_ms'], 'id': v['id']} for v in visemes],
        'duration_ms': duration_ms,
        'audio_sha256': _sha256_hex(audio)
    }
    return validate_timing(timing, display_text)
