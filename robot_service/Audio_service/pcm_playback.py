"""Pausable, frame-accurate PCM playback controller for Raspberry Pi 5 AEC3.

Key guarantees (per architecture review):
  - Pause writes silence frames to the sink (never stops the clock/stream), keeping
    the PipeWire echo-cancel-sink reference stream continuous and avoiding ALSA drain delay.
  - Resume continues from the exact next unplayed frame (`frames_played`) with zero
    dropped or duplicated frames.
  - Stop immediately aborts playback (`sink.abort()`) without draining buffered audio.
  - Chunk size defaults to <= 64 ms (1024 frames @ 48 kHz = 21.3 ms; 512 @ 16 kHz = 32 ms).
"""

from __future__ import annotations

import subprocess
import tempfile
import threading
import os
from typing import Callable, Optional, Protocol
import wave


class PcmSink(Protocol):
    """Minimal injectable PCM output sink (enables deterministic unit tests)."""

    def write(self, pcm_bytes: bytes) -> None: ...
    def abort(self) -> None: ...
    def close(self) -> None: ...


def find_output_device_index(device_name: str) -> Optional[int]:
    """Resolve PyAudio output device index by substring match (e.g., PipeWire 'echo-cancel-sink')."""
    target = str(device_name or "").strip().lower()
    if not target:
        return None
    try:
        import pyaudio

        pa = pyaudio.PyAudio()
        try:
            for idx in range(pa.get_device_count()):
                info = pa.get_device_info_by_index(idx)
                if info.get("maxOutputChannels", 0) > 0 and target in str(info.get("name", "")).lower():
                    return idx
        finally:
            pa.terminate()
    except Exception:
        return None
    return None


class PyAudioPcmSink:
    """Real PyAudio output sink targeting a configured PipeWire/ALSA device."""

    def __init__(
        self,
        *,
        sample_rate: int = 48000,
        channels: int = 2,
        sample_width: int = 2,
        frames_per_buffer: int = 1024,
        output_device_index: Optional[int] = None,
        device_name: str = "",
    ) -> None:
        import pyaudio

        if output_device_index is None and device_name:
            output_device_index = find_output_device_index(device_name)
        self._pa = pyaudio.PyAudio()
        fmt = self._pa.get_format_from_width(sample_width)
        kwargs = {
            "format": fmt,
            "channels": int(channels),
            "rate": int(sample_rate),
            "output": True,
            "frames_per_buffer": int(frames_per_buffer),
        }
        if output_device_index is not None:
            kwargs["output_device_index"] = int(output_device_index)
        self._stream = self._pa.open(**kwargs)
        self._closed = False
        self._lock = threading.Lock()

    def write(self, pcm_bytes: bytes) -> None:
        with self._lock:
            if not self._closed and self._stream is not None:
                self._stream.write(pcm_bytes)

    def abort(self) -> None:
        with self._lock:
            if not self._closed and self._stream is not None:
                try:
                    # Use abort/stop immediately without waiting to drain ALSA buffer.
                    self._stream.stop_stream()
                except Exception:
                    pass

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            try:
                if self._stream is not None:
                    self._stream.close()
            except Exception:
                pass
            try:
                self._pa.terminate()
            except Exception:
                pass


def decode_audio_to_pcm(
    audio_bytes: bytes,
    *,
    sample_rate: int = 48000,
    channels: int = 2,
    boost_factor: float = 1.0,
    timeout_s: float = 60.0,
) -> tuple[bytes, int]:
    """Decode MP3/WAV bytes to raw S16_LE PCM via ffmpeg and return (pcm_bytes, duration_ms)."""
    if not audio_bytes:
        return b"", 0
    af_filter = (
        f"volume={boost_factor:.2f},alimiter=limit=0.95:attack=5:release=50:level=false"
        if boost_factor > 1.0
        else f"volume={boost_factor:.2f}"
    )
    with tempfile.TemporaryDirectory(prefix="adam_pcm_") as tmpdir:
        in_path = os.path.join(tmpdir, "in.bin")
        out_path = os.path.join(tmpdir, "out.wav")
        with open(in_path, "wb") as f:
            f.write(audio_bytes)
        cmd = [
            "ffmpeg", "-y", "-v", "warning",
            "-i", in_path,
            "-af", af_filter,
            "-ar", str(int(sample_rate)),
            "-ac", str(int(channels)),
            "-f", "wav", out_path,
        ]
        res = subprocess.run(cmd, capture_output=True, timeout=timeout_s)
        if res.returncode != 0 or not os.path.exists(out_path):
            return b"", 0
        with wave.open(out_path, "rb") as wf:
            nframes = wf.getnframes()
            rate = wf.getframerate() or sample_rate
            pcm = wf.readframes(nframes)
        duration_ms = int(round((nframes / float(rate)) * 1000.0))
        return pcm, duration_ms


class PausablePlayback:
    """Frame-accurate pausable PCM player with silence-injection pause and instant abort."""

    def __init__(
        self,
        sink_factory: Callable[[], PcmSink],
        *,
        sample_rate: int = 48000,
        channels: int = 2,
        sample_width: int = 2,
        chunk_frames: int = 1024,  # 21.3 ms @ 48 kHz (<= 64 ms limit)
    ) -> None:
        max_allowed_frames = int(sample_rate * 0.064)
        if chunk_frames < 1 or chunk_frames > max_allowed_frames:
            raise ValueError(
                f"chunk_frames ({chunk_frames}) must be in [1, {max_allowed_frames}] (<= 64 ms)"
            )
        self._sink_factory = sink_factory
        self.sample_rate = int(sample_rate)
        self.channels = int(channels)
        self.sample_width = int(sample_width)
        self.chunk_frames = int(chunk_frames)
        self._frame_bytes = self.channels * self.sample_width

        self._lock = threading.Lock()
        self._paused = threading.Event()
        self._stopped = threading.Event()
        self._active_sink: Optional[PcmSink] = None
        self._playing = False
        self._frames_played = 0
        self._total_frames = 0

    @property
    def frames_played(self) -> int:
        with self._lock:
            return self._frames_played

    @property
    def total_frames(self) -> int:
        with self._lock:
            return self._total_frames

    @property
    def is_paused(self) -> bool:
        return self._paused.is_set()

    @property
    def is_playing(self) -> bool:
        with self._lock:
            return self._playing

    @property
    def ref_active(self) -> bool:
        """True iff real (non-silence) TTS audio is currently being sent to speaker."""
        with self._lock:
            return self._playing and not self._paused.is_set() and not self._stopped.is_set()

    def pause(self) -> None:
        """Pause playback immediately; sink continues receiving silence frames."""
        self._paused.set()

    def resume(self) -> None:
        """Resume playback from the exact next unplayed frame."""
        self._paused.clear()

    def stop(self) -> None:
        """Abort playback immediately without draining buffered audio."""
        self._stopped.set()
        self._paused.clear()
        with self._lock:
            sink = self._active_sink
        if sink is not None:
            try:
                sink.abort()
            except Exception:
                pass

    def play_pcm(
        self,
        pcm_bytes: bytes,
        *,
        cancel_event: Optional[threading.Event] = None,
        on_start: Optional[Callable[[int], None]] = None,
    ) -> bool:
        """Play raw PCM synchronously with pause/resume/abort support.

        Returns True iff all frames were played without stop/cancel; False if aborted/cancelled.
        """
        if not pcm_bytes:
            return False
        total_frames = len(pcm_bytes) // self._frame_bytes
        if total_frames <= 0:
            return False

        self._paused.clear()
        self._stopped.clear()
        sink = self._sink_factory()
        with self._lock:
            self._active_sink = sink
            self._playing = True
            self._frames_played = 0
            self._total_frames = total_frames

        duration_ms = int(round((total_frames / float(self.sample_rate)) * 1000.0))
        if on_start is not None:
            on_start(duration_ms)

        silence_chunk = b"\x00" * (self.chunk_frames * self._frame_bytes)
        frame_cursor = 0
        try:
            while frame_cursor < total_frames:
                if self._stopped.is_set() or (cancel_event is not None and cancel_event.is_set()):
                    try:
                        sink.abort()
                    except Exception:
                        pass
                    return False

                if self._paused.is_set():
                    # Keep stream clock and AEC3 reference alive by writing silence frames.
                    sink.write(silence_chunk)
                    continue

                end_frame = min(frame_cursor + self.chunk_frames, total_frames)
                start_b = frame_cursor * self._frame_bytes
                end_b = end_frame * self._frame_bytes
                chunk = pcm_bytes[start_b:end_b]
                sink.write(chunk)
                frame_cursor = end_frame
                with self._lock:
                    self._frames_played = frame_cursor
            return True
        finally:
            with self._lock:
                self._playing = False
                self._active_sink = None
            try:
                sink.close()
            except Exception:
                pass
