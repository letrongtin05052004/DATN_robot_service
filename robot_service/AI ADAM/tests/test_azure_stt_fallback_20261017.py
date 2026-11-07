'''Native Azure STT fallback tests (repair65) - fake SDK, no network.'''

import io
import sys
import time
import types
import wave
from unittest.mock import patch

import pytest

try:
    from src import azure_stt_fallback as fb
except ImportError:
    import azure_stt_fallback as fb


SCENARIO = {'name': None}
CAPTURED = {'bytes': None}


class _Event:
    def __init__(self):
        self._handlers = []

    def connect(self, handler):
        self._handlers.append(handler)

    def fire(self, result):
        for handler in list(self._handlers):
            handler(_Wrapped(result))


class _Wrapped:
    def __init__(self, result):
        self.result = result


class _Result:
    def __init__(self, reason, text='', cancel_reason=None):
        self.reason = reason
        self.text = text
        self.cancel_reason = cancel_reason


class _ResultReason:
    RecognizedSpeech = 1
    Canceled = 2
    NoMatch = 3


class _CancellationReason:
    Error = 1
    EndOfStream = 2
    CanceledByUser = 3


class _CancellationDetails:
    def __init__(self, result):
        self.reason = getattr(result, 'cancel_reason', None)


class _SpeechConfig:
    def __init__(self, subscription=None, region=None):
        self.subscription = subscription
        self.region = region
        self.properties = {}

    def set_property(self, prop, value):
        self.properties[prop] = value


class _AudioStreamFormat:
    def __init__(self, **kwargs):
        self.kwargs = kwargs

    @classmethod
    def get_pcm_format(cls, samples_per_second, bits_per_sample, channels=1):
        return cls(samples_per_second=samples_per_second, bits_per_sample=bits_per_sample, channels=channels)


class _PushAudioInputStream:
    def __init__(self, stream_format=None):
        self.stream_format = stream_format
        self._buf = bytearray()
        self._closed = False
        self.on_close = None

    def write(self, data):
        if not self._closed:
            self._buf.extend(data)

    def close(self):
        if self._closed:
            return
        self._closed = True
        CAPTURED['bytes'] = bytes(self._buf)
        if self.on_close is not None:
            self.on_close()


class _AudioConfig:
    def __init__(self, stream=None):
        self.stream = stream


class _PhraseListGrammar:
    def __init__(self):
        self.phrases = []

    @classmethod
    def from_recognizer(cls, recognizer):
        return cls()

    def addPhrase(self, phrase):
        self.phrases.append(phrase)


class _SpeechRecognizer:
    def __init__(self, speech_config=None, audio_config=None):
        self.recognized = _Event()
        self.canceled = _Event()
        self.session_stopped = _Event()
        self.audio_config = audio_config
        self.stream = getattr(audio_config, 'stream', None)

    def start_continuous_recognition(self):
        if self.stream is not None:
            self.stream.on_close = self._emit

    def stop_continuous_recognition(self):
        pass

    def _emit(self):
        name = SCENARIO['name']
        if name == 'multi':
            self.recognized.fire(_Result(_ResultReason.RecognizedSpeech, 'xin chào'))
            self.recognized.fire(_Result(_ResultReason.RecognizedSpeech, 'Adam'))
            self.session_stopped.fire(_Result(_ResultReason.RecognizedSpeech, ''))
        elif name == 'nomatch':
            self.recognized.fire(_Result(_ResultReason.NoMatch, ''))
            self.session_stopped.fire(_Result(_ResultReason.RecognizedSpeech, ''))
        elif name == 'mixed':
            self.recognized.fire(_Result(_ResultReason.RecognizedSpeech, 'xin chào'))
            self.recognized.fire(_Result(_ResultReason.NoMatch, ''))
            self.session_stopped.fire(_Result(_ResultReason.RecognizedSpeech, ''))
        elif name == 'cancel':
            self.canceled.fire(_Result(_ResultReason.Canceled, '', _CancellationReason.Error))
        elif name == 'user':
            self.recognized.fire(_Result(_ResultReason.RecognizedSpeech, 'xin chào'))
            self.canceled.fire(_Result(_ResultReason.Canceled, '', _CancellationReason.CanceledByUser))
        elif name == 'eof':
            self.recognized.fire(_Result(_ResultReason.RecognizedSpeech, 'xin chào'))
            self.recognized.fire(_Result(_ResultReason.RecognizedSpeech, 'Adam'))
            self.canceled.fire(_Result(_ResultReason.Canceled, '', _CancellationReason.EndOfStream))
            self.session_stopped.fire(_Result(_ResultReason.RecognizedSpeech, ''))
        elif name == 'eof_no_stop':
            self.recognized.fire(_Result(_ResultReason.RecognizedSpeech, 'xin chào'))
            self.canceled.fire(_Result(_ResultReason.Canceled, '', _CancellationReason.EndOfStream))
        elif name == 'slow':
            time.sleep(0.2)
            self.recognized.fire(_Result(_ResultReason.RecognizedSpeech, 'trễ'))
            self.session_stopped.fire(_Result(_ResultReason.RecognizedSpeech, ''))
        elif name == 'partial':
            return
        else:
            self.session_stopped.fire(_Result(_ResultReason.RecognizedSpeech, ''))


def _fake_speech_module():
    module = types.ModuleType('azure.cognitiveservices.speech')
    module.ResultReason = _ResultReason
    module.CancellationReason = _CancellationReason
    module.CancellationDetails = _CancellationDetails
    module.SpeechConfig = _SpeechConfig
    module.SpeechRecognizer = _SpeechRecognizer
    module.PhraseListGrammar = _PhraseListGrammar
    module.audio = types.SimpleNamespace(
        AudioConfig=_AudioConfig,
        PushAudioInputStream=_PushAudioInputStream,
        AudioStreamFormat=_AudioStreamFormat,
    )
    return module


def _sdk_modules(speech_module=None):
    speech = speech_module if speech_module is not None else _fake_speech_module()
    cog = types.ModuleType('azure.cognitiveservices')
    cog.speech = speech
    azure = types.ModuleType('azure')
    azure.cognitiveservices = cog
    return {
        'azure': azure,
        'azure.cognitiveservices': cog,
        'azure.cognitiveservices.speech': speech,
    }


class _FakeTTS:
    def __init__(self, config):
        self._config = config

    def _azure_speech_config(self):
        return self._config


def _wav(seconds):
    nframes = int(round(seconds * 16000))
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b'\x00\x00' * nframes)
    return buf.getvalue()


def _pcm_of(wav_bytes):
    with wave.open(io.BytesIO(wav_bytes), 'rb') as wf:
        return wf.readframes(wf.getnframes())


def _patch_tts(monkeypatch):
    config = ('dummy-key', 'dummy-region')
    module = types.SimpleNamespace(_azure_speech_config=lambda: config)
    monkeypatch.setattr(fb, '_load_tts_stream', lambda: module)
    return config


@pytest.fixture(autouse=True)
def _reset():
    SCENARIO['name'] = None
    CAPTURED['bytes'] = None
    yield
    for _ in range(200):
        if not fb._FLIGHT_LOCK.locked():
            break
        time.sleep(0.01)


def test_multi_segment_eof_order_and_raw_content(monkeypatch):
    _patch_tts(monkeypatch)
    SCENARIO['name'] = 'multi'
    wav = _wav(1.0)
    with patch.dict(sys.modules, _sdk_modules()):
        out = fb.transcribe_fallback(wav, timeout=3.0)
    assert out == 'xin chào Adam'
    assert CAPTURED['bytes'] == _pcm_of(wav)


def test_nomatch_returns_none(monkeypatch):
    _patch_tts(monkeypatch)
    SCENARIO['name'] = 'nomatch'
    with patch.dict(sys.modules, _sdk_modules()):
        assert fb.transcribe_fallback(_wav(1.0), timeout=3.0) is None


def test_cancel_error_returns_none(monkeypatch):
    _patch_tts(monkeypatch)
    SCENARIO['name'] = 'cancel'
    with patch.dict(sys.modules, _sdk_modules()):
        assert fb.transcribe_fallback(_wav(1.0), timeout=3.0) is None


def test_eof_cancel_then_session_stopped_accepts_full(monkeypatch):
    _patch_tts(monkeypatch)
    SCENARIO['name'] = 'eof'
    with patch.dict(sys.modules, _sdk_modules()):
        assert fb.transcribe_fallback(_wav(1.0), timeout=3.0) == 'xin chào Adam'


def test_eof_cancel_without_session_stopped_returns_none(monkeypatch):
    _patch_tts(monkeypatch)
    monkeypatch.setattr(fb, '_NATIVE_WAIT_S', 0.2)
    SCENARIO['name'] = 'eof_no_stop'
    with patch.dict(sys.modules, _sdk_modules()):
        assert fb.transcribe_fallback(_wav(1.0), timeout=1.0) is None


def test_user_cancel_returns_none(monkeypatch):
    _patch_tts(monkeypatch)
    SCENARIO['name'] = 'user'
    with patch.dict(sys.modules, _sdk_modules()):
        assert fb.transcribe_fallback(_wav(1.0), timeout=3.0) is None


def test_nomatch_mixed_returns_none(monkeypatch):
    _patch_tts(monkeypatch)
    SCENARIO['name'] = 'mixed'
    with patch.dict(sys.modules, _sdk_modules()):
        assert fb.transcribe_fallback(_wav(1.0), timeout=3.0) is None


def test_native_wait_timeout_returns_none(monkeypatch):
    _patch_tts(monkeypatch)
    monkeypatch.setattr(fb, '_NATIVE_WAIT_S', 0.2)
    SCENARIO['name'] = 'partial'
    with patch.dict(sys.modules, _sdk_modules()):
        assert fb.transcribe_fallback(_wav(1.0), timeout=1.0) is None


def test_sdk_missing_returns_none(monkeypatch):
    _patch_tts(monkeypatch)
    SCENARIO['name'] = 'multi'
    modules = _sdk_modules()
    modules['azure.cognitiveservices.speech'] = None
    with patch.dict(sys.modules, modules):
        assert fb.transcribe_fallback(_wav(1.0), timeout=1.0) is None


def test_config_missing_returns_none(monkeypatch):
    monkeypatch.setattr(fb, '_load_tts_stream', lambda: _FakeTTS(None))
    SCENARIO['name'] = 'multi'
    with patch.dict(sys.modules, _sdk_modules()):
        assert fb.transcribe_fallback(_wav(1.0), timeout=1.0) is None


def test_short_invalid_oversize_return_none():
    assert fb.transcribe_fallback(_wav(0.2), timeout=1.0) is None
    assert fb.transcribe_fallback(b'not a wav' * 2000, timeout=1.0) is None
    assert fb.transcribe_fallback(_wav(31.0), timeout=1.0) is None


def test_partial_never_emits_returns_none(monkeypatch):
    _patch_tts(monkeypatch)
    SCENARIO['name'] = 'partial'
    old = fb._NATIVE_WAIT_S
    fb._NATIVE_WAIT_S = 0.1
    try:
        with patch.dict(sys.modules, _sdk_modules()):
            assert fb.transcribe_fallback(_wav(1.0), timeout=1.0) is None
    finally:
        fb._NATIVE_WAIT_S = old


def test_single_flight_deadline_and_late_result(monkeypatch):
    _patch_tts(monkeypatch)
    SCENARIO['name'] = 'slow'
    wav = _wav(1.0)
    with patch.dict(sys.modules, _sdk_modules()):
        first = fb.transcribe_fallback(wav, timeout=0.05)
        assert first is None
        second = fb.transcribe_fallback(wav, timeout=0.5)
        assert second is None
        for _ in range(200):
            if not fb._FLIGHT_LOCK.locked():
                break
            time.sleep(0.01)
        SCENARIO['name'] = 'multi'
        third = fb.transcribe_fallback(wav, timeout=3.0)
        assert third == 'xin chào Adam'


def test_listener_gate_matrix():
    assert fb.fallback_gate('hello', 'ok', True) is False
    assert fb.fallback_gate('', 'ok', True) is True
    assert fb.fallback_gate('', 'unknown', True) is True
    assert fb.fallback_gate('   ', 'unknown', True) is True
    assert fb.fallback_gate('', 'error', True) is False
    assert fb.fallback_gate('', 'unknown', False) is False


def test_listener_accept_stale_after():
    assert fb.fallback_accept('hi', True) is True
    assert fb.fallback_accept('', True) is False
    assert fb.fallback_accept('hi', False) is False


def test_build_fallback_info_provider_metadata():
    info = fb.build_fallback_info('  xin chào  ')
    assert info['transcript'] == 'xin chào'
    assert info['provider'] == 'azure'
    assert info['alternatives'][0]['provider'] == 'azure'
    assert info['alternatives'][0]['transcript'] == 'xin chào'


def _install_fake_speech_sdk(monkeypatch):
    for name, module in _sdk_modules().items():
        monkeypatch.setitem(sys.modules, name, module)


def test_resolve_speech_config_explicit_vi_vn(monkeypatch):
    _install_fake_speech_sdk(monkeypatch)
    _patch_tts(monkeypatch)
    config = fb._resolve_speech_config()
    assert config is not None
    assert getattr(config, 'speech_recognition_language', None) == 'vi-VN'


def test_resolve_speech_config_rejects_native_object(monkeypatch):
    module = types.SimpleNamespace(_azure_speech_config=lambda: _SpeechConfig())
    monkeypatch.setattr(fb, '_load_tts_stream', lambda: module)
    assert fb._resolve_speech_config() is None


def test_soft_hints_uses_speech_terms(monkeypatch):
    terms = types.SimpleNamespace(ENGLISH_TERMS=('PLC', 'Python'))
    monkeypatch.setitem(sys.modules, 'src.speech_terms', terms)
    hints = fb._soft_hints()
    assert 'PLC' in hints
    assert 'Python' in hints


def test_extract_pcm_rejects_truncated_and_oversize():
    wav = _wav(0.5)
    assert fb._extract_pcm(wav[:-2]) is None
    assert fb._extract_pcm(wav + b'x' * (fb.MAX_WAV_BYTES + 1)) is None


def test_mixed_recognized_nomatch_rejects(monkeypatch):
    _install_fake_speech_sdk(monkeypatch)
    _patch_tts(monkeypatch)
    wav = _wav(3.0)
    SCENARIO['name'] = 'mixed'
    assert fb.transcribe_fallback(wav, timeout=3.0) is None


def _run_listener_once(monkeypatch, *, google=None, google_raises=None,
                       current=None, fallback_text='fallback', initial=False,
                       native_error=False, context_callback=None):
    import importlib
    import threading

    vl = importlib.import_module('src.voice_listener')
    src_pkg = importlib.import_module('src')

    wav = _wav(0.5)
    state = {
        'thinking': False,
        'speaking': False,
        'conversation_active': not initial,
        'face_detected': initial,
        'voice_query': None,
        'voice_query_envelope': None,
    }
    feedback = []
    published = []
    pops = {'n': 0}
    tokens = {'value': None if initial else ('session_id', 'tok-a')}

    def _token():
        return tokens['value']

    def _pop_audio_input():
        pops['n'] += 1
        if pops['n'] == 1:
            listener.running = False
            return wav
        return None

    def _publish_voice_query(*args, **kwargs):
        published.append((args, kwargs))
        return True

    fake_cam = types.SimpleNamespace(
        STATE=state,
        STATE_LOCK=threading.RLock(),
        pop_audio_input=_pop_audio_input,
        publish_voice_query=_publish_voice_query,
    )
    monkeypatch.setitem(sys.modules, 'src.camera_server', fake_cam)
    monkeypatch.setattr(src_pkg, 'camera_server', fake_cam, raising=False)

    class _Rec:
        def record(self, source):
            return object()

    listener = vl.WakeWordListener.__new__(vl.WakeWordListener)
    listener.recognizer = _Rec()
    listener.running = True
    listener.thread = None
    listener.mic = None
    listener.last_input_time = None
    listener._was_busy = False
    listener.last_stt_info = None
    listener.last_repair_result = None
    listener.feedback_callback = lambda *a, **k: feedback.append((a, k))
    listener.session_token_callback = _token
    listener.correction_context_callback = context_callback
    listener._packet_session_checked = False
    listener._packet_session_token = None

    calls = {'transcribe': 0, 'google': 0}

    def _transcribe(wav_bytes, timeout=None):
        calls['transcribe'] += 1
        if native_error:
            raise RuntimeError('SDK failed')
        if current == 'switch_after':
            tokens['value'] = 'tok-b'
        return fallback_text

    monkeypatch.setattr(fb, 'transcribe_fallback', _transcribe)

    def _google(rec, audio):
        calls['google'] += 1
        if google_raises == 'unknown':
            raise vl.sr.UnknownValueError()
        if google_raises == 'request':
            raise vl.sr.RequestError()
        if current == 'switch_before':
            tokens['value'] = 'tok-b'
        text = google or ''
        return {
            'alternative': ([{'transcript': text, 'confidence': 1.0}]
                            if text else []),
        }

    monkeypatch.setattr(vl, '_recognize_google_phrases', _google, raising=False)
    monkeypatch.setattr(vl, '_prepare_weak_speech_wav',
                        lambda *a, **k: None, raising=False)
    monkeypatch.setattr(vl, '_run_secondary_confirmation_with_guard',
                        lambda *a, **k: ('', False, False), raising=False)

    try:
        vl.WakeWordListener._loop(listener)
    finally:
        listener.running = False
    return {
        'calls': calls,
        'feedback': feedback,
        'published': published,
        'pops': pops['n'],
        'listener': listener,
    }


def _published_envelope(result, index=0):
    item = result['published'][index]
    candidates = []
    if isinstance(item, tuple) and len(item) == 2:
        args, kwargs = item
        candidates.extend(args)
        candidates.extend(kwargs.values())
    else:
        candidates.append(item)
    for candidate in candidates:
        if isinstance(candidate, dict):
            info = candidate
        elif hasattr(candidate, 'to_dict'):
            info = candidate.to_dict()
        else:
            continue
        if isinstance(info, dict) and ('raw_stt' in info or 'alternatives' in info):
            return info
    raise AssertionError('no stt envelope captured: ' + repr(result['published']))


def test_listener_loop_google_success_skips_fallback(monkeypatch):
    result = _run_listener_once(monkeypatch, google='đã nghe')
    assert result['calls']['transcribe'] == 0
    assert len(result['published']) == 1
    info = _published_envelope(result)
    assert info['raw_stt'] == 'đã nghe'
    assert info['alternatives'][0]['transcript'] == 'đã nghe'


def test_azure_primary_preserves_plc_and_skips_google(monkeypatch):
    monkeypatch.setenv('ADAM_STT_PROVIDER', 'azure')
    actual = 'PLC dùng làm gì trong dây chuyền cơ điện tử'
    context_calls = []
    result = _run_listener_once(monkeypatch, google='PNJ dùng làm gì', fallback_text=actual,
                                context_callback=lambda text: context_calls.append(text))
    assert result['calls'] == {'transcribe': 1, 'google': 0}
    assert _published_envelope(result)['raw_stt'] == actual
    assert result['listener'].last_stt_info['reason'] == 'azure_primary'
    assert result['listener'].last_stt_info['provider'] == 'azure'
    assert context_calls == []


def test_azure_primary_first_wake_does_not_need_existing_session(monkeypatch):
    monkeypatch.setenv('ADAM_STT_PROVIDER', 'azure')
    actual = 'Adam ơi, PLC dùng làm gì trong dây chuyền cơ điện tử?'
    result = _run_listener_once(monkeypatch, initial=True, fallback_text=actual)
    assert result['calls'] == {'transcribe': 1, 'google': 0}
    assert _published_envelope(result)['raw_stt'] == actual


def test_azure_primary_exception_falls_back_to_google(monkeypatch):
    monkeypatch.setenv('ADAM_STT_PROVIDER', 'azure')
    result = _run_listener_once(monkeypatch, google='cảm biến cơ khí', native_error=True)
    assert result['calls'] == {'transcribe': 1, 'google': 1}
    assert _published_envelope(result)['raw_stt'] == 'cảm biến cơ khí'


def test_azure_primary_unavailable_uses_google_once(monkeypatch):
    monkeypatch.setenv('ADAM_STT_PROVIDER', 'azure')
    result = _run_listener_once(monkeypatch, google='cảm biến cơ khí', fallback_text=None)
    assert result['calls'] == {'transcribe': 1, 'google': 1}
    assert _published_envelope(result)['raw_stt'] == 'cảm biến cơ khí'


def test_azure_primary_and_google_empty_do_not_retry_azure(monkeypatch):
    monkeypatch.setenv('ADAM_STT_PROVIDER', 'azure')
    result = _run_listener_once(monkeypatch, google='', fallback_text=None)
    assert result['calls'] == {'transcribe': 1, 'google': 1}


def test_azure_primary_stale_result_is_not_published(monkeypatch):
    monkeypatch.setenv('ADAM_STT_PROVIDER', 'azure')
    result = _run_listener_once(monkeypatch, current='switch_after', fallback_text='PLC dùng làm gì')
    assert result['calls'] == {'transcribe': 1, 'google': 0}
    assert result['published'] == []


def test_listener_loop_empty_calls_fallback(monkeypatch):
    result = _run_listener_once(monkeypatch, google='')
    assert result['calls']['transcribe'] == 1
    assert len(result['published']) == 1
    info = _published_envelope(result)
    assert info['raw_stt'] == 'fallback'
    assert info['alternatives'][0]['provider'] == 'azure'
    assert result['listener'].last_stt_info['provider'] == 'azure'


def test_listener_loop_unknown_calls_fallback(monkeypatch):
    result = _run_listener_once(monkeypatch, google_raises='unknown')
    assert result['calls']['transcribe'] == 1
    assert len(result['published']) == 1
    info = _published_envelope(result)
    assert info['raw_stt'] == 'fallback'
    assert info['alternatives'][0]['provider'] == 'azure'
    assert result['listener'].last_stt_info['provider'] == 'azure'


def test_listener_loop_request_error_skips_fallback(monkeypatch):
    result = _run_listener_once(monkeypatch, google_raises='request')
    assert result['calls']['transcribe'] == 0


def test_listener_loop_stale_before_skips_fallback(monkeypatch):
    result = _run_listener_once(monkeypatch, google='', current='switch_before')
    assert result['calls']['transcribe'] == 0
    assert result['published'] == []
    assert not any('stt_final' in repr(item) for item in result['feedback'])


def test_listener_loop_stale_after_no_publish(monkeypatch):
    result = _run_listener_once(
        monkeypatch, google='', current='switch_after', fallback_text='stale text'
    )
    assert result['calls']['transcribe'] == 1
    assert result['published'] == []
    assert not any('stt_final' in repr(item) for item in result['feedback'])
    assert any('stt_receipt' in repr(item) for item in result['feedback'])
