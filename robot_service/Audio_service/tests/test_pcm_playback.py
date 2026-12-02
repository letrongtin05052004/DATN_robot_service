"""Unit tests for Audio_service/pcm_playback.py using deterministic fake sink."""

import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pcm_playback import PausablePlayback


class FakePcmSink:
    def __init__(self, on_write=None) -> None:
        self.writes: list[bytes] = []
        self.aborted = False
        self.closed = False
        self._on_write = on_write

    def write(self, pcm_bytes: bytes) -> None:
        self.writes.append(pcm_bytes)
        if self._on_write is not None:
            self._on_write(self, pcm_bytes)

    def abort(self) -> None:
        self.aborted = True

    def close(self) -> None:
        self.closed = True


def _make_distinct_pcm(num_frames: int, frame_bytes: int = 4) -> bytes:
    """Create PCM where every frame has a unique non-zero byte pattern."""
    out = bytearray()
    for i in range(1, num_frames + 1):
        b0 = (i % 255) or 1
        b1 = ((i >> 8) % 255) or 2
        out.extend(bytes([b0, b1, 0x55, 0xAA])[:frame_bytes])
    return bytes(out)


def test_chunk_frames_rejects_buffer_over_64ms():
    with pytest.raises(ValueError):
        PausablePlayback(lambda: FakePcmSink(), sample_rate=16000, channels=1, sample_width=2, chunk_frames=1200)


def test_pause_writes_silence_and_resume_has_zero_dropped_or_duplicated_frames():
    frame_bytes = 4  # stereo S16_LE
    chunk_frames = 64
    total_frames = chunk_frames * 6  # 6 chunks
    pcm = _make_distinct_pcm(total_frames, frame_bytes=frame_bytes)
    silence = b"\x00" * (chunk_frames * frame_bytes)

    player_holder: list[PausablePlayback] = []
    silence_count = 0
    paused_once = False

    def _on_write(sink: FakePcmSink, data: bytes) -> None:
        nonlocal silence_count, paused_once
        player = player_holder[0]
        if not paused_once and len(sink.writes) == 2:
            # Pause right after 2nd real chunk (frames 0..127 played)
            paused_once = True
            player.pause()
        elif paused_once and data == silence:
            silence_count += 1
            assert player.ref_active is False
            if silence_count >= 3:
                player.resume()

    sink = FakePcmSink(on_write=_on_write)
    player = PausablePlayback(
        lambda: sink,
        sample_rate=48000,
        channels=2,
        sample_width=2,
        chunk_frames=chunk_frames,
    )
    player_holder.append(player)

    ok = player.play_pcm(pcm)
    assert ok is True
    assert sink.closed is True
    assert sink.aborted is False
    assert silence_count == 3
    assert player.frames_played == total_frames

    # Non-silence chunks concatenated MUST match original PCM byte-for-byte
    non_silence = b"".join(w for w in sink.writes if w != silence)
    assert non_silence == pcm


def test_stop_aborts_immediately_without_finishing_remaining_frames():
    frame_bytes = 4
    chunk_frames = 64
    pcm = _make_distinct_pcm(chunk_frames * 10, frame_bytes=frame_bytes)
    player_holder: list[PausablePlayback] = []

    def _on_write(sink: FakePcmSink, _data: bytes) -> None:
        if len(sink.writes) == 2:
            player_holder[0].stop()

    sink = FakePcmSink(on_write=_on_write)
    player = PausablePlayback(
        lambda: sink,
        sample_rate=48000,
        channels=2,
        sample_width=2,
        chunk_frames=chunk_frames,
    )
    player_holder.append(player)

    ok = player.play_pcm(pcm)
    assert ok is False
    assert sink.aborted is True
    assert sink.closed is True
    assert player.frames_played == chunk_frames * 2
