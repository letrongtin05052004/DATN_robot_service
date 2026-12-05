"""Tìm và phát nhạc Việt Nam qua iTunes Search API (miễn phí, không cần API key).

Trả về đoạn preview 30 giây đã chuyển sang MP3 (mono, 24kHz, 96kbps) để phát
trực tiếp trên loa MAX98357A của Raspberry Pi 5 qua MQTT `robot/audio/output`.
"""

from __future__ import annotations

import glob
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import List, Optional, Tuple


ITUNES_SEARCH_URL = "https://itunes.apple.com/search"

DEFAULT_VIETNAMESE_SONGS = (
    "Nơi Này Có Anh Sơn Tùng",
    "Đi Về Nhà Đen Vâu",
    "See Tình Hoàng Thùy Linh",
    "Cắt Đôi Nỗi Sầu Tăng Duy Tân",
    "Chắc Ai Đó Sẽ Về Sơn Tùng",
    "Mang Tiền Về Cho Mẹ Đen Vâu",
    "Bốn Chữ Lắm Trúc Nhân",
    "Ước Gì Mỹ Tâm",
    "Hơn Cả Yêu Đức Phúc",
    "Bánh Mì Không Đạt G",
)


@dataclass(frozen=True)
class MusicRequest:
    query: str
    is_random: bool


@dataclass(frozen=True)
class SongTrack:
    title: str
    artist: str
    preview_url: str
    artwork_url: str = ""
    source: str = "itunes"
    duration_s: int = 30


def _strip_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", (text or "").lower())
    no_marks = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", no_marks.replace("đ", "d")).strip()


_NEGATION_RE = re.compile(
    r"\b(?:dung|khong|ko|k|ngung|ngừng|tat|dung lai|thoi)\s+(?:hat|mo nhac|phat nhac|bat nhac|nhac)\b"
)

_ACADEMIC_GUARD_RE = re.compile(
    r"\b(?:nganh|tuyen sinh|diem chuan|hoc phi|giang vien|truong khoa|phong\s+x|"
    r"co khi|che tao may|co dien tu|tu dong hoa|plc|pid|scada|esp32|arduino|servo|encoder|cnc)\b"
)

# Các mẫu gọi hát / mở nhạc rõ ràng (so trên văn bản gốc giữ dấu để trích tên bài có dấu)
_MUSIC_CMD_PATTERNS = (
    # "hát bài X", "mở bài hát X", "phát bài X", "bật bài X"
    re.compile(
        r"(?:hát|mở|phát|bật)\s+(?:cho\s+(?:mình|tôi|anh|chị|em|mọi\s+người)\s+(?:nghe\s+)?)?"
        r"(?:giúp\s+(?:mình|tôi|anh|chị)\s+)?"
        r"(?:tặng\s+(?:mình|tôi|anh|chị|mọi\s+người)\s+)?"
        r"(?:một\s+|1\s+)?(?:bài\s+hát|bài|ca\s+khúc|nhạc)\s*(.*)$",
        re.IGNORECASE | re.UNICODE,
    ),
    # "hát cho mình nghe X", "hát đi", "hát tặng mọi người X"
    re.compile(
        r"(?:hát)\s+(?:cho\s+(?:mình|tôi|anh|chị|em|mọi\s+người)\s+(?:nghe\s*)?|"
        r"tặng\s+(?:mình|tôi|anh|chị|mọi\s+người)\s*|"
        r"giúp\s+(?:mình|tôi|anh|chị)\s*)(.*)$",
        re.IGNORECASE | re.UNICODE,
    ),
    # "hát <tên bài>" hoặc "hát đi"
    re.compile(
        r"^(?:(?:adam\s*(?:ơi)?|bạn|em|robot)\s*[,!]?\s*)*"
        r"(?:hãy\s+|thử\s+|có\s+thể\s+|biết\s+)?"
        r"(?:hát)\s*(.*)$",
        re.IGNORECASE | re.UNICODE,
    ),
)

_TRAILING_FILLER_RE = re.compile(
    r"(?:\s+(?:đi|nhé|nha|nhá|nào|với|ạ|bạn\s+ơi|adam\s+ơi|em\s+ơi|ơi|"
    r"giúp\s+(?:mình|tôi|anh|chị)|"
    r"cho\s+(?:mình|tôi|anh|chị|em)\s*(?:nghe)?|nghe\s+chơi|nghe\s+thử|được\s+không|đc\s+ko))+$",
    re.IGNORECASE | re.UNICODE,
)

_GENERIC_QUERIES = {
    "", "nhac", "nhac viet", "nhac viet nam", "nhac tre", "nhac hay",
    "viet", "viet nam", "tre", "hay", "ban oi", "adam oi",
    "mot bai", "1 bai", "bai hat", "mot bai hat", "1 bai hat",
    "di", "nghe", "cho vui", "vui", "nghe choi", "nghe thu",
    "duoc khong", "dc ko", "khong", "nao", "nhe", "nha",
}


def parse_music_request(text: str) -> Optional[MusicRequest]:
    """Nhận diện lệnh yêu cầu ADAM hát / phát nhạc Việt.

    Trả về None nếu không phải lệnh phát nhạc, là câu phủ định, hoặc câu hỏi học thuật.
    """
    raw = (text or "").strip()
    if not raw:
        return None
    norm = _strip_accents(raw)
    if _NEGATION_RE.search(norm):
        return None
    if _ACADEMIC_GUARD_RE.search(norm):
        return None
    # Phải có ít nhất một động từ/cụm lệnh nhạc rõ ràng
    if not re.search(r"\b(?:hat|mo nhac|phat nhac|bat nhac|mo bai|phat bai|bat bai)\b", norm):
        return None

    # Bỏ các từ gọi đầu câu trước khi khớp mẫu
    cleaned = re.sub(
        r"^(?:(?:này|ơi|adam\s*(?:ơi)?|bạn|em|robot|ê)\s*[,!]?\s*)+",
        "",
        raw,
        flags=re.IGNORECASE | re.UNICODE,
    ).strip()

    extracted = None
    for pat in _MUSIC_CMD_PATTERNS:
        m = pat.search(cleaned)
        if m:
            extracted = (m.group(1) or "").strip()
            break

    if extracted is None:
        return None

    # Dọn dấu câu và từ đệm cuối câu
    extracted = re.sub(r"[?!.,;:\"'`]+", " ", extracted).strip()
    extracted = _TRAILING_FILLER_RE.sub("", extracted).strip()
    extracted = re.sub(r"^(?:của\s+ca\s+sĩ\s+|của\s+|tên\s+là\s+|tên\s+)", "", extracted, flags=re.IGNORECASE | re.UNICODE).strip()

    norm_ext = _strip_accents(extracted)
    if norm_ext in _GENERIC_QUERIES or len(norm_ext) <= 1:
        return MusicRequest(query="", is_random=True)
    return MusicRequest(query=extracted, is_random=False)


def _find_ffmpeg() -> Optional[str]:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for candidate in (
        os.path.expanduser("~/.local/bin/ffmpeg"),
        "/usr/bin/ffmpeg",
        "/usr/local/bin/ffmpeg",
    ):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def search_vietnamese_song(query: str = "", timeout_s: float = 5.0) -> Optional[SongTrack]:
    """Tìm bài hát nhạc Việt qua iTunes Search API (country=VN, miễn phí)."""
    search_term = (query or "").strip() or random.choice(DEFAULT_VIETNAMESE_SONGS)
    params = urllib.parse.urlencode(
        {
            "term": search_term,
            "country": "VN",
            "media": "music",
            "entity": "song",
            "limit": "5",
        }
    )
    url = f"{ITUNES_SEARCH_URL}?{params}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "ADAM-Robot/2.0",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        print(f"[Music Player] iTunes Search API error ({exc})")
        return None

    results = payload.get("results") or []
    for item in results:
        preview_url = (item.get("previewUrl") or "").strip()
        if preview_url:
            return SongTrack(
                title=(item.get("trackName") or search_term).strip(),
                artist=(item.get("artistName") or "").strip(),
                preview_url=preview_url,
                artwork_url=(item.get("artworkUrl100") or "").strip(),
            )
    return None


def _is_valid_mp3(data: bytes) -> bool:
    if not data or len(data) < 64:
        return False
    if data[:3] == b"ID3":
        return True
    return data[0] == 0xFF and (data[1] & 0xE0) == 0xE0


# Audio filter tối ưu cho loa nhỏ MAX98357A (3W):
# - highpass=f=160: cắt trầm sâu <160Hz gây rè/è màng loa nhỏ
# - volume=-8dB: hạ mức nhạc YouTube/iTunes đã master to để không bị vỡ khi Pi 5 áp SPEAKER_VOLUME_BOOST
# - alimiter=limit=0.85: giữ đỉnh âm mềm, không clipping
_MUSIC_AUDIO_FILTER = "highpass=f=160,volume=-8dB,alimiter=limit=0.85"


def convert_audio_to_mp3(raw_audio: bytes, timeout_s: float = 10.0) -> Optional[bytes]:
    """Chuyển dữ liệu âm thanh (vd .m4a từ iTunes) sang MP3 mono 44.1kHz trong trẻo cho loa Pi 5."""
    if not raw_audio:
        return None
    if _is_valid_mp3(raw_audio):
        return raw_audio
    ffmpeg_bin = _find_ffmpeg()
    if not ffmpeg_bin:
        print("[Music Player] Không tìm thấy ffmpeg để chuyển định dạng nhạc sang MP3.")
        return None
    try:
        proc = subprocess.run(
            [
                ffmpeg_bin,
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                "pipe:0",
                "-vn",
                "-af",
                _MUSIC_AUDIO_FILTER,
                "-ac",
                "1",
                "-ar",
                "44100",
                "-b:a",
                "160k",
                "-f",
                "mp3",
                "pipe:1",
            ],
            input=raw_audio,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_s,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        print(f"[Music Player] ffmpeg conversion error: {exc}")
        return None

    if proc.returncode != 0 or not _is_valid_mp3(proc.stdout):
        err_msg = (proc.stderr or b"").decode("utf-8", errors="ignore").strip()[:200]
        print(f"[Music Player] ffmpeg failed (rc={proc.returncode}): {err_msg}")
        return None
    return proc.stdout


def fetch_song_mp3(
    preview_url: str,
    timeout_s: float = 12.0,
    max_bytes: int = 3 * 1024 * 1024,
) -> Optional[bytes]:
    """Tải preview nhạc từ URL và chuyển sang MP3 sẵn sàng gửi qua MQTT tới Pi 5."""
    if not preview_url or not preview_url.startswith(("https://", "http://")):
        return None
    req = urllib.request.Request(
        preview_url,
        headers={"User-Agent": "ADAM-Robot/2.0"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw_bytes = resp.read(max_bytes + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"[Music Player] Download preview error: {exc}")
        return None
    if not raw_bytes or len(raw_bytes) > max_bytes:
        print(f"[Music Player] Preview audio empty or too large ({len(raw_bytes)} bytes).")
        return None
    return convert_audio_to_mp3(raw_bytes, timeout_s=timeout_s)


_YT_TITLE_NOISE_RE = re.compile(
    r"\s*[\(\[\|]\s*(?:official\s*(?:music\s*video|mv|audio|lyric\s*video|video)|"
    r"mv\s*official|lyric\s*video|audio\s*official|hd|4k|vietsub|karaoke)[^\)\]]*[\)\]]?",
    re.IGNORECASE | re.UNICODE,
)


def _clean_youtube_title(title: str) -> str:
    cleaned = _YT_TITLE_NOISE_RE.sub("", title or "").strip()
    cleaned = re.sub(r"\s*[\|\-–—]\s*$", "", cleaned).strip()
    return cleaned or (title or "").strip()


def split_audio_file_to_mp3_chunks(
    input_path: str,
    chunk_seconds: int = 25,
    timeout_s: float = 30.0,
) -> List[bytes]:
    """Chuyển file audio sang các đoạn MP3 (mono 24kHz 96kbps) ~25s/đoạn để gửi mượt qua MQTT."""
    ffmpeg_bin = _find_ffmpeg()
    if not ffmpeg_bin or not os.path.isfile(input_path):
        return []
    with tempfile.TemporaryDirectory(prefix="adam_mp3_chunks_") as out_dir:
        out_pattern = os.path.join(out_dir, "chunk_%03d.mp3")
        try:
            proc = subprocess.run(
                [
                    ffmpeg_bin,
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-i",
                    input_path,
                    "-vn",
                    "-af",
                    _MUSIC_AUDIO_FILTER,
                    "-ac",
                    "1",
                    "-ar",
                    "44100",
                    "-b:a",
                    "160k",
                    "-f",
                    "segment",
                    "-segment_time",
                    str(max(10, int(chunk_seconds))),
                    "-reset_timestamps",
                    "1",
                    out_pattern,
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout_s,
                check=False,
            )
        except (subprocess.TimeoutExpired, OSError) as exc:
            print(f"[Music Player] ffmpeg segment error: {exc}")
            return []

        if proc.returncode != 0:
            err_msg = (proc.stderr or b"").decode("utf-8", errors="ignore").strip()[:200]
            print(f"[Music Player] ffmpeg segment failed (rc={proc.returncode}): {err_msg}")
            return []

        chunks: List[bytes] = []
        for chunk_file in sorted(glob.glob(os.path.join(out_dir, "chunk_*.mp3"))):
            try:
                with open(chunk_file, "rb") as fh:
                    data = fh.read()
                if _is_valid_mp3(data):
                    chunks.append(data)
            except OSError:
                continue
        return chunks


def fetch_youtube_full_song(
    query: str = "",
    chunk_seconds: int = 25,
    max_duration_s: int = 420,
    timeout_s: float = 35.0,
) -> Optional[Tuple[SongTrack, List[bytes]]]:
    """Tìm và tải trọn bài nhạc Việt từ YouTube bằng yt-dlp, chia đoạn MP3 sẵn sàng gửi Pi 5."""
    try:
        import yt_dlp
    except ImportError:
        print("[Music Player] yt-dlp chưa được cài đặt; sẽ fallback sang iTunes 30s.")
        return None

    search_term = (query or "").strip() or random.choice(DEFAULT_VIETNAMESE_SONGS)
    ffmpeg_bin = _find_ffmpeg()
    if not ffmpeg_bin:
        print("[Music Player] Không tìm thấy ffmpeg cho YouTube full song.")
        return None

    try:
        with tempfile.TemporaryDirectory(prefix="adam_yt_") as tmp_dir:
            # 1. Tìm ứng viên phù hợp (30s..max_duration_s, tránh video mix 1 tiếng hoặc Shorts)
            search_opts = {
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
                "extract_flat": "in_playlist",
                "socket_timeout": 8,
            }
            chosen = None
            with yt_dlp.YoutubeDL(search_opts) as ydl:
                info = ydl.extract_info(f"ytsearch5:{search_term} official audio", download=False)
                entries = (info or {}).get("entries") or []
                for entry in entries:
                    if not entry:
                        continue
                    dur = entry.get("duration")
                    if dur is not None and (dur < 30 or dur > max_duration_s):
                        continue
                    url = entry.get("url") or entry.get("webpage_url")
                    if url:
                        if not url.startswith("http"):
                            url = f"https://www.youtube.com/watch?v={url}"
                        chosen = (entry, url)
                        break

            if chosen is None:
                print(f"[Music Player] Không tìm thấy video nhạc phù hợp trên YouTube cho {search_term!r}.")
                return None

            entry, video_url = chosen
            out_tmpl = os.path.join(tmp_dir, "song.%(ext)s")
            dl_opts = {
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
                "format": "bestaudio[ext=m4a]/bestaudio/best",
                "outtmpl": out_tmpl,
                "socket_timeout": 12,
                "max_filesize": 25 * 1024 * 1024,
            }
            with yt_dlp.YoutubeDL(dl_opts) as ydl:
                dl_info = ydl.extract_info(video_url, download=True)

            downloaded_files = [
                f for f in glob.glob(os.path.join(tmp_dir, "song.*"))
                if not f.endswith(".part")
            ]
            if not downloaded_files:
                print("[Music Player] yt-dlp không tạo được file audio.")
                return None

            chunks = split_audio_file_to_mp3_chunks(
                downloaded_files[0],
                chunk_seconds=chunk_seconds,
                timeout_s=timeout_s,
            )
            if not chunks:
                return None

            raw_title = (dl_info or {}).get("track") or (dl_info or {}).get("title") or entry.get("title") or search_term
            artist = (
                (dl_info or {}).get("artist")
                or (dl_info or {}).get("channel")
                or (dl_info or {}).get("uploader")
                or ""
            ).strip()
            duration = int((dl_info or {}).get("duration") or entry.get("duration") or (len(chunks) * chunk_seconds))
            track = SongTrack(
                title=_clean_youtube_title(raw_title),
                artist=artist,
                preview_url=video_url,
                source="youtube",
                duration_s=duration,
            )
            return track, chunks
    except Exception as exc:
        print(f"[Music Player] YouTube full song error ({exc}); fallback sang iTunes.")
        return None


def resolve_and_fetch_song(
    query: str = "",
    chunk_seconds: int = 25,
) -> Optional[Tuple[SongTrack, List[bytes]]]:
    """Ưu tiên tải trọn bài từ YouTube (yt-dlp); nếu lỗi tự fallback sang iTunes 30s."""
    yt_res = fetch_youtube_full_song(query, chunk_seconds=chunk_seconds)
    if yt_res is not None:
        return yt_res
    track = search_vietnamese_song(query)
    if track is None:
        return None
    mp3 = fetch_song_mp3(track.preview_url)
    if not mp3:
        return None
    return track, [mp3]
