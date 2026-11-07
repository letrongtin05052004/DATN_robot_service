import pytest
from unittest.mock import patch, MagicMock
from src.tts_stream import download_tts, _build_azure_ssml, AZURE_TTS_VOICE, normalize_tts_text


class DummyVoiceStyle:
    rate = "+0%"
    pitch = "+0Hz"
    volume = "+100%"


@pytest.fixture
def azure_config():
    with patch("src.tts_stream._azure_speech_config", return_value=("dummy_key", "westus")):
        yield


@pytest.fixture
def validate_allowed():
    with patch("src.tts_stream.validate_vietnamese_text", return_value=MagicMock(allowed=True)):
        yield


@pytest.fixture
def voice_style():
    with patch("src.tts_stream.get_voice_style", return_value=DummyVoiceStyle()):
        yield


@pytest.fixture
def ipa_render():
    with patch("src.tts_stream.render_ipa_text", return_value="<phoneme alphabet='ipa' ph='test'>test</phoneme>"):
        yield


def test_with_timing_true_azure_calls_native_once(azure_config, validate_allowed, voice_style, ipa_render):
    fake_audio = b"fake_audio"
    fake_timing = {"words": []}
    with patch("src.tts_stream.synthesize_timed", return_value=(fake_audio, fake_timing, "success")) as mock_syn:
        audio, meta = download_tts("   Xin chào   ", with_timing=True, provider="azure_speech", return_meta=True)
        mock_syn.assert_called_once()
        assert audio == fake_audio
        assert meta["provider"] == "azure_speech"
        assert meta["timing"] == fake_timing
        assert meta["timing_reason"] == "success"
        args, kwargs = mock_syn.call_args
        assert args[0] == "   Xin chào   "  # original display text before normalization
        assert args[1] == "Xin chào"        # normalized spoken text
        ssml = args[2]
        assert f'voice name="{AZURE_TTS_VOICE}"' in ssml
        assert "<phoneme" in ssml
        assert args[3] == "dummy_key"
        assert args[4] == "westus"
        assert args[5] == 8.0  # AZURE_TTS_TIMEOUT_SEC
        assert meta["text"] == "   Xin chào   "
        assert meta["spoken_text"] == "Xin chào"


def test_default_rest_when_with_timing_false(azure_config, validate_allowed, voice_style, ipa_render):
    fake_audio = b"rest_audio"
    with patch("src.tts_stream._synthesize_with_provider", return_value=fake_audio) as mock_rest:
        with patch("src.tts_stream.synthesize_timed") as mock_native:
            audio, meta = download_tts("Xin chào", with_timing=False, return_meta=True)
            mock_rest.assert_called_once()
            mock_native.assert_not_called()
            assert audio == fake_audio
            assert meta["provider"] == "azure_speech"
            # meta text should be normalized
            assert meta["text"] == "Xin chào"


def test_native_failure_no_fallback(azure_config, validate_allowed, voice_style, ipa_render):
    with patch("src.tts_stream.synthesize_timed", return_value=(None, None, "timeout")) as mock_syn:
        with patch("src.tts_stream._synthesize_with_provider") as mock_rest:
            audio = download_tts("Xin chào", with_timing=True, provider="azure_speech", allow_fallback=False)
            mock_syn.assert_called_once()
            mock_rest.assert_not_called()
            assert audio is None


def test_native_failure_fallback_only_if_allowed(azure_config, validate_allowed, voice_style, ipa_render):
    fake_edge_audio = b"edge_audio"
    with patch("src.tts_stream.synthesize_timed", return_value=(None, None, "timeout")) as mock_syn:
        with patch("src.tts_stream._synthesize_edge_tts", return_value=fake_edge_audio) as mock_edge:
            audio, meta = download_tts("Xin chào", with_timing=True, provider="azure_speech", allow_fallback=True, return_meta=True)
            mock_syn.assert_called_once()
            mock_edge.assert_called_once()
            assert audio == fake_edge_audio
            assert meta["provider"] == "edge_tts"
            assert meta["timing"] is None
            assert meta["timing_reason"] == "timeout"
            assert meta["text"] == "Xin chào"
            assert meta["spoken_text"] == "Xin chào"


def test_pinned_provider_edge_ignores_native(azure_config, validate_allowed, voice_style, ipa_render):
    fake_edge_audio = b"edge_audio"
    with patch("src.tts_stream.synthesize_timed") as mock_native:
        with patch("src.tts_stream._synthesize_edge_tts", return_value=fake_edge_audio) as mock_edge:
            audio, meta = download_tts("Xin chào", with_timing=True, provider="edge_tts", return_meta=True)
            mock_native.assert_not_called()
            mock_edge.assert_called_once()
            assert audio == fake_edge_audio
            assert meta["provider"] == "edge_tts"
            assert meta["timing"] is None
            assert meta["timing_reason"] is None
            assert meta["text"] == "Xin chào"
            assert meta["spoken_text"] == "Xin chào"


def test_short_prevalidated_segment(azure_config, voice_style, ipa_render):
    with patch("src.tts_stream.validate_vietnamese_text", side_effect=AssertionError("should not be called")):
        fake_audio = b"prevalidated_audio"
        with patch("src.tts_stream.synthesize_timed", return_value=(fake_audio, None, "no_word_boundaries")) as mock_syn:
            audio, meta = download_tts("Có.", prevalidated=True, with_timing=True, provider="azure_speech", return_meta=True)
            mock_syn.assert_called_once()
            assert audio == fake_audio
            assert meta["timing"] is None
            assert meta["timing_reason"] == "no_word_boundaries"


def test_native_failure_timeout_metadata(azure_config, validate_allowed, voice_style, ipa_render):
    with patch("src.tts_stream.synthesize_timed", return_value=(None, None, "timeout")) as mock_syn:
        audio, meta = download_tts("Xin chào", with_timing=True, provider="azure_speech", allow_fallback=False, return_meta=True)
        mock_syn.assert_called_once()
        assert audio is None
        assert meta["provider"] is None
        assert meta["timing"] is None
        assert meta["timing_reason"] == "timeout"
        assert meta["text"] == "Xin chào"
        assert meta["spoken_text"] == "Xin chào"


def test_adam_iuh_display_preservation(azure_config, validate_allowed, voice_style, ipa_render):
    fake_audio = b"adam_audio"
    fake_timing = {"words": [{"word": "Adam", "offset": 0, "duration": 100}]}
    with patch("src.tts_stream.synthesize_timed", return_value=(fake_audio, fake_timing, "success")) as mock_syn:
        audio, meta = download_tts("Adam IUH", with_timing=True, provider="azure_speech", return_meta=True)
        mock_syn.assert_called_once()
        assert audio == fake_audio
        assert meta["text"] == "Adam IUH"
        assert meta["spoken_text"] == normalize_tts_text("Adam IUH")
        assert meta["timing"] == fake_timing
        assert meta["timing_reason"] == "success"


def test_edge_fallback_timing_none(azure_config, validate_allowed, voice_style, ipa_render):
    fake_edge_audio = b"edge_audio"
    with patch("src.tts_stream.synthesize_timed", return_value=(None, None, "timeout")) as mock_syn:
        with patch("src.tts_stream._synthesize_edge_tts", return_value=fake_edge_audio) as mock_edge:
            audio, meta = download_tts("Xin chào", with_timing=True, provider="azure_speech", allow_fallback=True, return_meta=True)
            mock_syn.assert_called_once()
            mock_edge.assert_called_once()
            assert audio == fake_edge_audio
            assert meta["provider"] == "edge_tts"
            assert meta["timing"] is None
            assert meta["timing_reason"] == "timeout"
            assert meta["text"] == "Xin chào"
            assert meta["spoken_text"] == "Xin chào"


def test_edge_native_words_match_audio_and_preserve_display_text():
    import hashlib
    from src.speech_timeline import validate_timing

    class Communicate:
        def __init__(self, *args, **kwargs):
            assert kwargs['boundary'] == 'WordBoundary'

        async def stream(self):
            yield {'type': 'audio', 'data': b'ID3' + b'\x00' * 200}
            yield {'type': 'WordBoundary', 'text': 'Xin', 'offset': 1000000, 'duration': 2000000}
            yield {'type': 'WordBoundary', 'text': 'chào', 'offset': 4000000, 'duration': 3000000}

    with patch('src.tts_stream.edge_tts.Communicate', Communicate):
        audio, meta = download_tts('  Xin chào  ', provider='edge_tts', with_timing=True, return_meta=True)
    timing = meta['timing']
    assert timing is not None
    assert timing['source'] == 'edge'
    assert timing['visemes'] == []  # Edge does not provide visemes.
    assert timing['audio_sha256'] == hashlib.sha256(audio).hexdigest()
    assert timing['words'] == [{'offset_ms': 100.0, 'end': 5}, {'offset_ms': 400.0, 'end': 10}]
    assert validate_timing(timing, meta['text']) == timing
    assert validate_timing(dict(timing, source='azure'), meta['text']) is None
    assert validate_timing(dict(timing, words=[{'offset_ms': 800, 'end': 5}]), meta['text']) is None


def test_edge_unmapped_native_words_keep_audio_without_invented_timing():
    def synthesize(text, voice_style=None, timing_output=None):
        timing_output.update(words=[{'text': 'wrong', 'offset_ms': 0}], duration_ms=100)
        return b'ID3' + b'\x00' * 200

    with patch('src.tts_stream._synthesize_edge_tts', synthesize):
        audio, meta = download_tts('Xin chào', provider='edge_tts', with_timing=True, return_meta=True)
    assert audio
    assert meta['timing'] is None
    assert meta['timing_reason'] == 'word_mapping_failed'
