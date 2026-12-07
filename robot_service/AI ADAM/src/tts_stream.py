import asyncio
import copy
import http.client
import os
import sys
from collections import OrderedDict
import edge_tts
import re
import threading
import time
import urllib.request
import urllib.error
from xml.sax.saxutils import escape as _xml_text_escape
from src.user_affect import get_voice_style, VoiceStyle, clamp_voice_style
from src.language_policy import validate_vietnamese_text, OUTPUT_LANGUAGE_FALLBACK
from src.speech_terms import split_speech_spans, english_speech_text, render_ipa_text
from src.speech_timeline import synthesize_timed, build_timeline

if sys.platform.startswith('win'):
    try:
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        if hasattr(sys.stderr, 'reconfigure'):
            sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

def safe_print(msg: str):
    """In an toàn không bị lỗi charmap UnicodeEncodeError trên Windows."""
    try:
        print(msg)
    except Exception:
        try:
            print(str(msg).encode('ascii', errors='ignore').decode('ascii'))
        except Exception:
            pass

EDGE_TTS_TIMEOUT_PER_ATTEMPT = float(os.getenv("EDGE_TTS_TIMEOUT_PER_ATTEMPT", "12.0"))
EDGE_TTS_MAX_RETRIES = int(os.getenv("EDGE_TTS_MAX_RETRIES", "3"))

AZURE_TTS_VOICE = "vi-VN-NamMinhNeural"
AZURE_TTS_TIMEOUT_SEC = float(os.getenv("ADAM_AZURE_TTS_TIMEOUT", "8.0"))
AZURE_TTS_OUTPUT_FORMAT = "audio-16khz-128kbitrate-mono-mp3"
AZURE_TTS_ENDPOINT_TMPL = "https://{region}.tts.speech.microsoft.com/cognitiveservices/v1"
_AZURE_REGION_RE = re.compile(r"^[a-z0-9]{2,32}$")


def _azure_speech_config():
    """Trả (key, region) nếu cả hai env hợp lệ, ngược lại None. Không log giá trị."""
    key = os.getenv("AZURE_SPEECH_KEY")
    region = os.getenv("AZURE_SPEECH_REGION")
    if not key or not region:
        return None
    region_norm = str(region).strip().lower()
    if not _AZURE_REGION_RE.match(region_norm):
        return None
    return str(key).strip(), region_norm


def _xml_escape(value) -> str:
    """Escape &, <, > và quote: escape() thuần không xử lý quote nên attribute
    rate/pitch/volume chứa dấu " sẽ phá SSML hoặc inject."""
    return _xml_text_escape(str(value)).replace('"', "&quot;").replace("'", "&apos;")


def _build_azure_ssml(clean_text: str, voice_style=None, voice_name: str | None = None) -> str | None:
    """Build SSML for Azure with NamMinh/HoaiMy voice, prosody settings, and IPA rendering.
    Returns SSML string or None if IPA rendering fails."""
    style = clamp_voice_style(
        getattr(voice_style, "rate", "+0%"),
        getattr(voice_style, "pitch", "+0Hz"),
    )
    rate_attr = _xml_escape(str(style.rate))
    pitch_attr = _xml_escape(str(style.pitch))
    volume_attr = "default"

    inner = render_ipa_text(clean_text)
    if inner is None:
        return None
    selected_voice = voice_name or AZURE_TTS_VOICE
    ssml = (
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="vi-VN">'
        f'<voice name="{selected_voice}">'
        f'<prosody rate="{rate_attr}" pitch="{pitch_attr}" volume="{volume_attr}">'
        f'{inner}'
        '</prosody></voice></speak>'
    )
    return ssml


def _synthesize_azure_speech(clean_text: str, voice_style=None, voice_name: str | None = None) -> bytes | None:
    """Fallback Azure Speech REST, cùng voice vi-VN-NamMinhNeural (hoặc custom voice_name) và cùng rate/pitch/volume.
    Chỉ gọi khi có AZURE_SPEECH_KEY + AZURE_SPEECH_REGION. Không log key/SSML/body/exception thô."""
    cfg = _azure_speech_config()
    if cfg is None:
        return None
    key, region = cfg

    ssml = _build_azure_ssml(clean_text, voice_style, voice_name=voice_name)
    if ssml is None:
        return None

    url = AZURE_TTS_ENDPOINT_TMPL.format(region=region)
    headers = {
        "Ocp-Apim-Subscription-Key": key,
        "Content-Type": "application/ssml+xml",
        "X-Microsoft-OutputFormat": AZURE_TTS_OUTPUT_FORMAT,
        "User-Agent": "Adam",
    }
    req = urllib.request.Request(url, data=ssml.encode("utf-8"), headers=headers, method="POST")

    t0 = time.monotonic()

    def _attempt() -> tuple[int | None, str | None, bytes | None, bool]:
        """One Azure request attempt. Returns (status, err_type, audio_bytes, transient).
        transient=True only for transport/read failures worth one retry; HTTP 4xx non-transient."""
        status = None
        err_type = None
        audio_bytes = None
        transient = False
        try:
            with urllib.request.urlopen(req, timeout=AZURE_TTS_TIMEOUT_SEC) as resp:
                status = getattr(resp, "status", None) or resp.getcode()
                if status is not None and 400 <= int(status) < 500:
                    return status, "HTTPError", None, False
                try:
                    audio_bytes = resp.read()
                except http.client.IncompleteRead:
                    # Never surface partial bytes: truncated MP3 could pass is_valid_mp3.
                    return status, "IncompleteRead", None, True
                except (http.client.HTTPException, OSError, ConnectionError) as e:
                    return status, type(e).__name__, None, True
                return status, None, audio_bytes, False
        except urllib.error.HTTPError as e:
            status = getattr(e, "code", None)
            if status is not None and 400 <= int(status) < 500:
                return status, "HTTPError", None, False
            return status, "HTTPError", None, True
        except urllib.error.URLError as e:
            err_type = type(getattr(e, "reason", e)).__name__
            return status, err_type, None, True
        except (http.client.IncompleteRead, http.client.HTTPException) as e:
            return status, type(e).__name__, None, True
        except (OSError, ConnectionError) as e:
            return status, type(e).__name__, None, True
        except Exception as e:
            return status, type(e).__name__, None, False

    status, err_type, audio_bytes, transient = _attempt()
    if transient:
        # Discard first-attempt bytes entirely: a failed read must never be published,
        # even if the retry also fails or returns a non-transient HTTP error.
        status, err_type, audio_bytes, retry_transient = _attempt()
        if retry_transient:
            audio_bytes = None

    elapsed = time.monotonic() - t0
    valid = is_valid_mp3(audio_bytes)
    byte_count = len(audio_bytes) if audio_bytes else 0

    if valid:
        safe_print(
            f"[TTS Download Azure] OK | status={status} | elapsed={elapsed:.2f}s | "
            f"bytes={byte_count} | valid=True"
        )
        return audio_bytes

    safe_print(
        f"[TTS Download Azure] FAILED | status={status} | elapsed={elapsed:.2f}s | "
        f"bytes={byte_count} | valid=False | err_type={err_type}"
    )
    return None

def expand_room_number(match):
    letter = match.group(1).upper()
    digits1 = match.group(2)
    digits2 = match.group(3)
    suffix = match.group(4).upper() if match.group(4) else ""
    
    letter_pron = {
        "X": "ích",
        "H": "hát",
        "V": "vê",
        "A": "a",
        "B": "bê",
        "C": "xê",
        "D": "dê"
    }.get(letter, letter.lower())
    
    def pron_digits(d):
        digit_map = {
            "0": "không",
            "1": "một",
            "2": "hai",
            "3": "ba",
            "4": "bốn",
            "5": "năm",
            "6": "sáu",
            "7": "bảy",
            "8": "tám",
            "9": "chín"
        }
        if len(d) == 1:
            return digit_map.get(d, d)
        if d.startswith("0"):
            return "không " + digit_map.get(d[1], "")
        else:
            try:
                val = int(d)
                if val == 10: return "mười"
                if val == 11: return "mười một"
                if val == 12: return "mười hai"
                return " ".join([digit_map.get(char, char) for char in d])
            except:
                return " ".join([digit_map.get(char, char) for char in d])
                
    part1 = pron_digits(digits1)
    part2 = pron_digits(digits2)
    
    suffix_pron = {
        "A": " a",
        "B": " bê",
        "C": " xê",
        "D": " dê"
    }.get(suffix, f" {suffix.lower()}" if suffix else "")
    
    return f"{letter_pron} {part1} chấm {part2}{suffix_pron}"

PRONUNCIATION_MAP = {
    r"\bCTM\b": "Chế tạo máy",
    r"\bKTCK\b": "Kỹ thuật Cơ khí",
    r"\bCK\b": "Cơ khí",
    r"\bCĐT\b": "Cơ điện tử",
    r"\bTĐH\b": "Tự động hóa",
    r"\bVL-Toán\b": "Vật lý - Toán",
    r"\bVL -Toán\b": "Vật lý - Toán",
    r"\bPGS\.?\s*TS\.?\b": "Phó Giáo sư Tiến sĩ",
    r"\bPGS\b\.?": "Phó Giáo sư",
    r"\bGS\.?\s*TS\.?\b": "Giáo sư Tiến sĩ",
    r"\bGS\b\.?": "Giáo sư",
    r"\bTS\b\.?": "Tiến sĩ",
    r"\bThS\b\.?": "Thạc sĩ",
    r"\bKS\b\.?": "Kỹ sư",
    r"\bCN\b\.?": "Cử nhân",
    r"\bCH\b\.?": "Cao học",
    r"\bBM\b\.?": "Bộ môn",
    r"\bPTN\b\.?": "phòng thí nghiệm",
    r"\bPTH\b\.?": "phòng thực hành",
    r"\bP\b\.?": "phòng",
    r"\bAdam\b": "A Đam",
    r"\bIUH\b": "Ai U Hát",
    r"\bTP\.HCM\b": "Thành phố Hồ Chí Minh",
    r"\bVNĐ\b": "đồng",
    r"\bCLC\b": "Chất lượng cao",
    r"\bSĐT\b": "Số điện thoại",
}

def normalize_tts_text(text: str) -> str:
    """Tách chuẩn hóa text khỏi provider: giữ ngoặc đơn, bỏ markdown, expand room và mapping học thuật."""
    if not text:
        return ""
    # Giữ nguyên nội dung trong ngoặc đơn (chứa tên tiếng Anh/ghi chú phụ)
    # để không rơi mất tên English; catalog English đã tách sang span riêng.
    clean_text = text
    # Loại bỏ các ký tự định dạng markdown
    clean_text = re.sub(r'[*#_`~\[\]]', '', clean_text).strip()
    # Chuyển đổi mã phòng học thành cụm từ đọc tiếng Việt liền mạch
    clean_text = re.sub(r'\b([A-Za-z])(\d+)\.(\d+)([A-Za-z]?)\b', expand_room_number, clean_text)
    # Chuẩn hóa phát âm các thuật ngữ viết tắt trong Khoa Cơ khí cho Edge TTS
    for pattern, repl in PRONUNCIATION_MAP.items():
        clean_text = re.sub(pattern, repl, clean_text, flags=re.IGNORECASE)

    # Chuyển đổi số thứ tự đầu ý (ví dụ '1. ', '2. ') để tránh Microsoft SSML lỗi parse
    clean_text = re.sub(r'\b(\d+)\.\s+(\S)', r'\1 \2', clean_text)
    # Chuyển dấu gạch ngang phân cách thành dấu phẩy
    clean_text = re.sub(r'\s+-\s+', ', ', clean_text)
    # Dọn dẹp dấu câu dính liền hoặc trùng lặp (ví dụ '.,', '..', ':,')
    clean_text = re.sub(r'([.?!,;:])\s*[,;:]+', r'\1 ', clean_text)
    clean_text = re.sub(r'\.{2,}', '.', clean_text)
    clean_text = re.sub(r'\s+([.?!,;:])', r'\1', clean_text)

    # Rút gọn khoảng trắng thừa
    clean_text = re.sub(r'\s+', ' ', clean_text).strip()
    return clean_text

def is_valid_mp3(data: bytes) -> bool:
    """Xác thực tối thiểu MP3 bytes: loại bỏ stream rỗng, <100 bytes, payload lỗi HTML/JSON hoặc dữ liệu binary không phải MP3 header."""
    if not data or not isinstance(data, (bytes, bytearray)):
        return False
    if len(data) <= 100:
        return False

    # Loại bỏ BOM UTF-8 nếu có trước khi kiểm tra text lỗi
    stripped = data.lstrip()
    if stripped.startswith(b'\xef\xbb\xbf'):
        stripped = stripped[3:].lstrip()

    lower_prefix = stripped[:100].lower()
    if (
        lower_prefix.startswith(b"<html")
        or lower_prefix.startswith(b"<!doctype")
        or lower_prefix.startswith(b"<?xml")
        or lower_prefix.startswith(b'{"error"')
        or lower_prefix.startswith(b'{"message"')
        or lower_prefix.startswith(b"error:")
    ):
        return False

    # Kiểm tra MP3 ID3 header
    if data.startswith(b"ID3"):
        return True

    # Kiểm tra MPEG Audio Frame Sync (11 bits 1: 0xFF theo sau bởi 0b111xxxxx)
    if data[0] == 0xFF and (data[1] & 0xE0) == 0xE0:
        version_bits = (data[1] & 0x18) >> 3
        layer_bits = (data[1] & 0x06) >> 1
        if version_bits != 1 and layer_bits != 0:
            return True

    return False

def split_text_for_tts(text: str, max_chars: int = 160) -> list:
    """
    Chia text theo dấu câu/mệnh đề/từ với giới hạn ký tự an toàn.
    Bảo đảm:
    - Không làm mất nội dung hay từ ngữ nào.
    - Gom các câu/mệnh đề ngắn liên tiếp để giảm số request TTS không cần thiết.
    - Xử lý bullet/Markdown, danh sách đánh số và ghép dấu phân cách hợp lý.
    - Tuyệt đối không trả bất kỳ segment nào mà normalize_tts_text(segment) không có ký tự chữ/số.
    """
    if not text:
        return []
    raw = text.strip()
    if not raw:
        return []

    # 1. Bảo vệ dấu chấm giữa các ký tự từ (như X1.02, 3.14, TP.HCM)
    protected = re.sub(r'(?<=\w)\.(?=\w)', '@@DOT@@', raw)
    # Tạm bảo vệ dấu chấm của các từ viết tắt học vị / phòng ban / số thứ tự
    abbr_pattern = r'\b(ThS|TS|PGS|GS|TP|Tp|Co|Dr|Prof|vs|ĐH|CĐ|đh|cđ|PTN|PTH|P|SĐT|cty|[A-Za-z]|\d+)\.'
    protected = re.sub(abbr_pattern, r'\1@@DOT@@', protected, flags=re.IGNORECASE)

    # 2. Tách theo dòng trước để giữ nguyên cấu trúc các ý / bullet Markdown độc lập
    lines = [line.strip() for line in protected.split('\n') if line.strip()]

    # 3. Với mỗi dòng, tách theo dấu kết thúc câu (. ? !)
    sentence_pattern = r'([^.?!]+(?:[.?!]+|$))'
    raw_sentences = []
    for line in lines:
        matches = [m.group(0).strip() for m in re.finditer(sentence_pattern, line) if m.group(0).strip()]
        if matches:
            raw_sentences.extend(matches)
        else:
            raw_sentences.append(line)

    first_pass = []
    for s in raw_sentences:
        restored = s.replace('@@DOT@@', '.').strip()
        if restored:
            first_pass.append(restored)

    if not first_pass:
        first_pass = [raw]

    # 4. Gom các câu ngắn trong cùng dòng/ngữ cảnh lại nếu không vượt quá max_chars
    # để giảm số request Edge TTS nhỏ vụn không cần thiết
    merged_pass = []
    curr_chunk = ""
    for s in first_pass:
        s = s.strip()
        if not s:
            continue
        if len(s) > max_chars:
            if curr_chunk:
                merged_pass.append(curr_chunk)
                curr_chunk = ""
            merged_pass.append(s)
        else:
            if not curr_chunk:
                curr_chunk = s
            elif len(curr_chunk) + 1 + len(s) <= max_chars:
                curr_chunk += " " + s
            else:
                merged_pass.append(curr_chunk)
                curr_chunk = s
    if curr_chunk:
        merged_pass.append(curr_chunk)

    # 5. Xử lý các đoạn dài hơn max_chars: gom theo mệnh đề hoặc từ
    intermediate = []
    for chunk in merged_pass:
        chunk = chunk.strip()
        if not chunk:
            continue
        if len(chunk) <= max_chars:
            intermediate.append(chunk)
            continue

        # Tách theo dấu phân cách mệnh đề (, ; : hoặc dấu gạch ngang phân cách ' - ')
        clause_splits = re.split(r'(;\s*|:\s*|,\s*|\s+-\s+)', chunk)
        recomposed = []
        curr = ""
        for part in clause_splits:
            if not part:
                continue
            if len(curr) + len(part) <= max_chars:
                curr += part
            else:
                if curr.strip():
                    recomposed.append(curr.strip())
                curr = part
        if curr.strip():
            recomposed.append(curr.strip())

        # Nếu có mẩu nào vẫn > max_chars, chia theo từ
        for sub in recomposed:
            if len(sub) <= max_chars:
                intermediate.append(sub)
            else:
                words = sub.split()
                w_curr = []
                w_len = 0
                for w in words:
                    add_len = len(w) if not w_curr else len(w) + 1
                    if w_curr and (w_len + add_len > max_chars):
                        intermediate.append(" ".join(w_curr))
                        w_curr = [w]
                        w_len = len(w)
                    else:
                        w_curr.append(w)
                        w_len += add_len
                if w_curr:
                    intermediate.append(" ".join(w_curr))

    # 6. Khâu chuẩn hóa và ghép nối: Tuyệt đối không để lại segment không có chữ/số
    clean_segments = []
    dangling_prefix = ""
    for seg in intermediate:
        seg = seg.strip()
        if not seg:
            continue
        has_alnum = any(c.isalnum() for c in normalize_tts_text(seg))
        if has_alnum:
            if dangling_prefix:
                combined = f"{dangling_prefix} {seg}".strip()
                dangling_prefix = ""
                clean_segments.append(combined)
            else:
                clean_segments.append(seg)
        else:
            # seg này chỉ chứa dấu câu hoặc ký hiệu phân cách rỗng (ví dụ '-', '*', ':', v.v.)
            if clean_segments:
                if seg.startswith(('-', '*', '+', '•')):
                    dangling_prefix = f"{dangling_prefix} {seg}".strip() if dangling_prefix else seg
                else:
                    clean_segments[-1] = f"{clean_segments[-1]} {seg}".strip()
            else:
                dangling_prefix = f"{dangling_prefix} {seg}".strip() if dangling_prefix else seg

    if dangling_prefix and clean_segments:
        clean_segments[-1] = f"{clean_segments[-1]} {dangling_prefix}".strip()

    # Bảo đảm tuyệt đối: Mọi segment trả về bắt buộc phải có ít nhất một ký tự chữ hoặc số
    final_segments = [s for s in clean_segments if any(c.isalnum() for c in normalize_tts_text(s))]
    return final_segments


def _synthesize_edge_tts(clean_text: str, voice_style=None, timing_output=None) -> bytes | None:
    style = clamp_voice_style(
        getattr(voice_style, "rate", "+0%"),
        getattr(voice_style, "pitch", "+0Hz"),
    )
    rate = style.rate
    pitch = style.pitch

    spans = list(split_speech_spans(clean_text))
    if not spans:
        return None
    # ponytail: Edge Communicate không nhận custom SSML nên không render được
    # <phoneme> IPA của single-voice. Utterance trộn catalog term -> fail closed
    # (None): tuyệt đối không đổi sang en-US-GuyNeural, không phát sai/partial.
    # Nâng cấp khi Edge hỗ trợ SSML hoặc có voice đa ngữ native.
    if any(span_lang == "en" for span_lang, _ in spans):
        safe_print(
            "[TTS Edge] unsupported: single-voice mode cannot render English "
            "catalog terms via Edge Communicate (no custom SSML)"
        )
        return None

    async def _stream_edge_tts(vol):
        # Chỉ còn span tiếng Việt: đúng một request NamMinh cho cả utterance.
        audio_data = b""
        if timing_output is not None:
            timing_output.clear()
        for _span_lang, span_text in spans:
            communicate = edge_tts.Communicate(
                span_text,
                AZURE_TTS_VOICE,
                rate=rate,
                pitch=pitch,
                volume=vol,
                **({"boundary": "WordBoundary"} if timing_output is not None else {}),
            )
            span_audio = b""
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    span_audio += chunk["data"]
                elif chunk["type"] == "WordBoundary" and timing_output is not None and len(spans) == 1:
                    timing_output.setdefault("words", []).append({
                        "text": chunk["text"], "offset_ms": chunk["offset"] / 10000,
                    })
                    timing_output["duration_ms"] = (chunk["offset"] + chunk["duration"]) / 10000
            # Kiểm tra MP3 hợp lệ TỪNG span trước khi ghép
            if not is_valid_mp3(span_audio):
                raise ValueError("edge span invalid (lang=vi)")
            audio_data += span_audio
        return audio_data

    max_retries = EDGE_TTS_MAX_RETRIES
    timeout_sec = EDGE_TTS_TIMEOUT_PER_ATTEMPT

    # Thử tải lại tối đa max_retries lần với timeout cưỡng bức và backoff
    for attempt in range(max_retries):
        t0 = time.monotonic()
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        audio_bytes = None
        err_msg = None
        try:
            audio_bytes = loop.run_until_complete(
                asyncio.wait_for(_stream_edge_tts("+0%"), timeout=timeout_sec)
            )
        except asyncio.TimeoutError:
            err_msg = f"hard timeout ({timeout_sec}s)"
        except Exception as e:
            err_msg = str(e)
        finally:
            try:
                pending = [t for t in asyncio.all_tasks(loop) if not t.done()]
                for task in pending:
                    task.cancel()
                if pending:
                    loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            except Exception:
                pass
            try:
                loop.close()
            except Exception:
                pass

        elapsed = time.monotonic() - t0
        valid = is_valid_mp3(audio_bytes)
        byte_count = len(audio_bytes) if audio_bytes else 0

        # Log attempt, elapsed, timeout, byte count và validation; không log secret/nội dung dài
        text_snippet = clean_text[:20].replace("\n", " ")
        if valid:
            safe_print(
                f"[TTS Download Edge] Attempt {attempt+1}/{max_retries} OK | "
                f"elapsed={elapsed:.2f}s | bytes={byte_count} | valid=True | text='{text_snippet}...'"
            )
            return audio_bytes
        else:
            reason = err_msg if err_msg else ("invalid MP3 header" if byte_count > 0 else "empty stream")
            safe_print(
                f"[TTS Download Edge] Attempt {attempt+1}/{max_retries} FAILED | "
                f"elapsed={elapsed:.2f}s | bytes={byte_count} | valid=False | reason={reason}"
            )

        if attempt < max_retries - 1:
            time.sleep(0.5 * (attempt + 1))
    return None

def _synthesize_with_provider(provider_name, clean_text, style):
    """Gọi đúng một provider theo tên. Trả bytes hoặc None. Không log key."""
    if provider_name == "azure_speech":
        return _synthesize_azure_speech(clean_text, voice_style=style)
    if provider_name == "edge_tts":
        return _synthesize_edge_tts(clean_text, voice_style=style)
    return None


_TTS_CACHE: OrderedDict = OrderedDict()
_TTS_CACHE_LOCK = threading.Lock()
_TTS_CACHE_MAX_ITEMS = 32


def clear_tts_cache() -> None:
    """Clear the in-memory TTS audio cache (used by tests or runtime resets)."""
    with _TTS_CACHE_LOCK:
        _TTS_CACHE.clear()


def _tts_cache_enabled() -> bool:
    return os.getenv("ADAM_TTS_CACHE", "1").strip().lower() not in ("0", "false", "no", "off")


def download_tts(
    text,
    lang='vi',
    affect=None,
    voice_style=None,
    return_meta: bool = False,
    provider: str = None,
    allow_fallback: bool = False,
    prevalidated: bool = False,
    with_timing: bool = False,
    use_cache: bool = False,
):
    """Tổng hợp TTS cho một segment.

    Hành vi mặc định (provider=None, allow_fallback=False) giữ nguyên như cũ:
    - Có AZURE_SPEECH_KEY + AZURE_SPEECH_REGION hợp lệ => Azure-only.
    - Thiếu config => Edge-only.
    - Không gọi provider thứ hai dù primary lỗi.

    Khi allow_fallback=True:
    - Primary lỗi thì thử provider còn lại TUẦN TỰ (không song song).
    - Chỉ thử Azure nếu config Azure hợp lệ.
    - Cùng voice vi-VN-NamMinhNeural cho cả hai provider.
    - Metadata phản ánh provider thật đã tạo ra audio.
    """
    # Text gốc rỗng/whitespace: không synthesize, không fallback.
    if text is None or not str(text).strip():
        if return_meta:
            return None, {"provider": None, "text": "", "size": 0, "status": "empty_text"}
        return None

    # Validate trên text gốc tại trust boundary trước khi transliterate cho phát âm,
    # tránh false-positive với thuật ngữ kỹ thuật Việt (PLC, SCADA...) sau normalize.
    # prevalidated=True: caller đã validate toàn câu (full answer) nên bỏ qua revalidate
    # trên segment ngắn rời ngữ cảnh (ví dụ 'Có.'), tránh fallback sai giữa câu trả lời hợp lệ.
    if not prevalidated:
        validation = validate_vietnamese_text(text)
        if not getattr(validation, "allowed", False):
            safe_print(f"[TTS Language Guard] Blocked non-Vietnamese text (reason={getattr(validation, 'reason', None)}); using Vietnamese fallback.")
            text = OUTPUT_LANGUAGE_FALLBACK

    original_display_text = text
    clean_text = normalize_tts_text(text)
    if not clean_text or not any(c.isalnum() for c in clean_text):
        if return_meta:
            return None, {"provider": None, "text": clean_text, "size": 0, "status": "empty_text"}
        return None

    style = voice_style if voice_style is not None else get_voice_style(affect)

    azure_cfg = _azure_speech_config()
    azure_available = azure_cfg is not None

    # Xác định primary theo runtime config (giữ nguyên hành vi cũ khi provider=None).
    if provider in ("azure_speech", "edge_tts"):
        primary = provider
    else:
        primary = "azure_speech" if azure_available else "edge_tts"

    cache_key = None
    if use_cache and _tts_cache_enabled():
        cache_key = (
            clean_text,
            original_display_text if with_timing else "",
            primary,
            AZURE_TTS_VOICE,
            bool(with_timing),
            repr(style),
        )
        with _TTS_CACHE_LOCK:
            cached_entry = _TTS_CACHE.get(cache_key)
            if cached_entry is not None:
                _TTS_CACHE.move_to_end(cache_key)
                cached_audio, cached_meta = cached_entry
                if return_meta:
                    meta_copy = copy.deepcopy(cached_meta)
                    meta_copy["cache_hit"] = True
                    return cached_audio, meta_copy
                return cached_audio

    # Nếu caller pin Azure nhưng config không hợp lệ: coi như primary lỗi ngay,
    # không gọi Azure, không log key.
    timing_info = None
    timing_reason = None
    used_native_timing = False

    if primary == "azure_speech" and not azure_available:
        safe_print(
            "[TTS Provider] Azure Speech được yêu cầu nhưng config không hợp lệ; "
            "không gọi Azure."
        )
        audio_bytes = None
    elif primary == "azure_speech" and with_timing:
        # Native timing path
        try:
            ssml = _build_azure_ssml(clean_text, style)
            if ssml is None:
                audio_bytes = None
                timing_reason = "ipa_rendering_failed"
            else:
                key, region = azure_cfg
                result = synthesize_timed(
                    original_display_text,
                    clean_text,
                    ssml,
                    key,
                    region,
                    AZURE_TTS_TIMEOUT_SEC,
                )
                # Actual contract: (audio_bytes, timing_or_None, reason_string)
                audio_bytes, timing_info, timing_reason = result
                if audio_bytes is not None:
                    used_native_timing = True
                if timing_reason is None:
                    timing_reason = "success" if timing_info is not None else "no_word_boundaries"
        except Exception:
            # Never log raw exception text; could leak credentials.
            safe_print("[TTS Native Azure] Native synthesis failed.")
            audio_bytes = None
            timing_info = None
            timing_reason = "native_error"
    elif primary == "edge_tts" and with_timing:
        edge_timing = {}
        audio_bytes = _synthesize_edge_tts(clean_text, voice_style=style, timing_output=edge_timing)
        if audio_bytes and edge_timing.get("words"):
            timing_info = build_timeline(
                original_display_text, clean_text, edge_timing["words"], [],
                edge_timing["duration_ms"], audio_bytes, source="edge",
            )
            timing_reason = "success" if timing_info else "word_mapping_failed"
    else:
        audio_bytes = _synthesize_with_provider(primary, clean_text, style)

    provider_used = primary if audio_bytes else None

    if not audio_bytes and allow_fallback:
        # Chọn secondary tuần tự, không song song.
        if primary == "azure_speech":
            secondary = "edge_tts"
        else:
            secondary = "azure_speech" if azure_available else None

        if secondary is not None:
            safe_print(
                f"[TTS Provider] Primary {primary} thất bại; thử fallback {secondary} "
                "tuần tự với cùng voice vi-VN-NamMinhNeural."
            )
            audio_bytes = _synthesize_with_provider(secondary, clean_text, style)
            if audio_bytes:
                provider_used = secondary
        else:
            safe_print(
                f"[TTS Provider] Primary {primary} thất bại; không có fallback hợp lệ "
                "(Azure config thiếu/không hợp lệ)."
            )

    if not audio_bytes and not allow_fallback:
        # Giữ log cũ để không phá consumer/test hiện tại.
        if primary == "azure_speech":
            safe_print(
                "[TTS Provider] Azure Speech REST thất bại; giữ Azure-only cho lượt này, "
                "không chuyển sang Edge."
            )
        else:
            safe_print(
                "[TTS Provider] Edge TTS giọng Adam (vi-VN-NamMinhNeural) thất bại sau retry; "
                "giữ Edge-only cho lượt này, không chuyển sang Azure."
            )

    meta = {
        "provider": provider_used,
        "voice": AZURE_TTS_VOICE,
        "text": original_display_text if with_timing else clean_text,
        "size": len(audio_bytes) if audio_bytes else 0,
        "status": "success" if audio_bytes else "failed",
    }
    if with_timing:
        meta["spoken_text"] = clean_text
        meta["timing"] = timing_info
        meta["timing_reason"] = timing_reason

    if cache_key is not None and audio_bytes and provider_used == primary:
        with _TTS_CACHE_LOCK:
            _TTS_CACHE[cache_key] = (audio_bytes, copy.deepcopy(meta))
            _TTS_CACHE.move_to_end(cache_key)
            while len(_TTS_CACHE) > _TTS_CACHE_MAX_ITEMS:
                _TTS_CACHE.popitem(last=False)

    if return_meta:
        return audio_bytes, meta

    return audio_bytes


class RealtimeSentenceTTS:
    def __init__(self, on_chunk_callback, lang='vi', affect=None, voice_style=None):
        self.on_chunk_callback = on_chunk_callback
        self.lang = lang
        self.voice_style = voice_style if voice_style is not None else get_voice_style(affect)
        self.buffer = ""
        self.threads = []

    def _process_sentence(self, text):
        try:
            audio_bytes = download_tts(text, lang=self.lang, voice_style=self.voice_style)
            if audio_bytes and self.on_chunk_callback:
                self.on_chunk_callback(audio_bytes)
        except Exception as e:
            print(f"[Realtime TTS] Error converting sentence: {e}")

    def feed(self, text_chunk):
        self.buffer += text_chunk
        pattern = r'((?:[^.?!;\n]|\.[a-zA-Z0-9])+(?:\.(?![a-zA-Z0-9])|[?!;\n])+(?=\s))'
        matches = list(re.finditer(pattern, self.buffer))
        
        if matches:
            last_end = 0
            for m in matches:
                sentence = m.group(0)
                
                # Tránh ngắt câu sai lệch ở các dấu chấm viết tắt hoặc số thứ tự chưa hoàn chỉnh
                clean_s = sentence.strip()
                if clean_s.endswith('.'):
                    if (re.search(r'\b\d+\.$', clean_s) or 
                        re.search(r'\b(ThS|TS|PGS|GS|TP|Tp|Co|Dr|Prof|vs|ĐH|CĐ|đh|cđ|Th|ts|ths|pgs|gs|tp|cty|Sđt|sđt|PTN|PTH|P)\.$', clean_s, re.IGNORECASE) or
                        re.search(r'\b[A-Za-z]\.$', clean_s)):
                        break
                        
                last_end = m.end()
                
                if len(sentence.strip()) > 5:
                    t = threading.Thread(target=self._process_sentence, args=(sentence,), daemon=True)
                    t.start()
                    self.threads.append(t)
                
            self.buffer = self.buffer[last_end:]

    def finalize(self):
        remaining = self.buffer.strip()
        if remaining and len(remaining) > 2:
            t = threading.Thread(target=self._process_sentence, args=(remaining,), daemon=True)
            t.start()
            self.threads.append(t)
            self.buffer = ""

        for t in self.threads:
            t.join(timeout=3.0)
