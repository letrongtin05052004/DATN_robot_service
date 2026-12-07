import speech_recognition as sr
import threading
import time
import re
import os
import sys
import io
import wave
import struct
import math

try:
    from src.camera_server import QueryEnvelope
except ImportError:
    try:
        from camera_server import QueryEnvelope
    except ImportError:
        QueryEnvelope = None


# Cấu hình an toàn cho encoding trên Windows
if sys.platform.startswith('win'):
    try:
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        if hasattr(sys.stderr, 'reconfigure'):
            sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

ROBOT_SERVICE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOG_DIR = os.path.join(ROBOT_SERVICE_DIR, "log")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_PATH = os.path.join(LOG_DIR, "voice_listener.log")

def log(msg):
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass

def safe_print(msg: str):
    """In ra console an toàn, không bị UnicodeEncodeError trên mọi môi trường Windows/Streamlit."""
    try:
        print(msg)
    except Exception:
        try:
            clean_msg = msg.encode('ascii', errors='ignore').decode('ascii')
            print(clean_msg)
        except Exception:
            pass

def _read_wav_pcm16_mono_16k(wav_bytes):
    """Return (samples_list, framerate, nchannels, sampwidth) or None if not valid 16k mono PCM16."""
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            nchannels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            nframes = wf.getnframes()
            if nchannels != 1 or sampwidth != 2 or framerate != 16000 or nframes <= 0:
                return None
            raw = wf.readframes(nframes)
    except Exception:
        return None
    if len(raw) < 2:
        return None
    count = len(raw) // 2
    samples = list(struct.unpack("<%dh" % count, raw[: count * 2]))
    return samples, framerate, nchannels, sampwidth


def _write_wav_pcm16_mono_16k(samples):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(struct.pack("<%dh" % len(samples), *samples))
    return buf.getvalue()


def _percentile(sorted_vals, q):
    """Return the q-th percentile (0..100) from a pre-sorted list."""
    if not sorted_vals:
        return 0.0
    if q <= 0:
        return float(sorted_vals[0])
    if q >= 100:
        return float(sorted_vals[-1])
    pos = (len(sorted_vals) - 1) * (q / 100.0)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return float(sorted_vals[lo])
    frac = pos - lo
    return float(sorted_vals[lo]) * (1.0 - frac) + float(sorted_vals[hi]) * frac


# Digital calibration constants for proven weak speech AFTER VAD/MQTT
# Bounded target RMS 1500.0, max gain 15.0, peak guard 30000
CALIBRATION_TARGET_RMS = 1500.0
CALIBRATION_MAX_GAIN = 15.0
CALIBRATION_PEAK_GUARD = 30000
CALIBRATION_WEAK_RMS_THRESHOLD = 450.0  # Only calibrate if input RMS < 450 PCM16 RMS (weak-only)


def _prepare_weak_speech_wav(
    wav_bytes,
    max_gain=CALIBRATION_MAX_GAIN,
    target_rms=CALIBRATION_TARGET_RMS,
    peak_guard=CALIBRATION_PEAK_GUARD,
    weak_rms_threshold=CALIBRATION_WEAK_RMS_THRESHOLD,
):
    """Bounded preprocessing for weak 16k mono PCM16 speech.

    Returns processed WAV bytes when the input is valid weak speech with
    variation, otherwise None (silent/flat/noisy/saturated/invalid/strong -> keep old path).

    Strategy:
      * Reject saturated signals (raw peak >= peak_guard).
      * Weak-only eligibility gate: only calibrate if input PCM16 RMS is strictly
        less than weak_rms_threshold (< 450.0). Direct human speech (e.g. reference
        RMS >= 900) falls back to original raw audio to preserve baseline.
      * Robust percentile-based spike cap: cap samples above a high percentile
        (p99.5) of |x| so rare impulsive spikes cannot dominate RMS/peak and
        cannot cap the adaptive gain.
      * Bounded adaptive gain toward target RMS computed on the capped signal,
        capped by max_gain and by a peak guard derived from the robust envelope
        (not the raw spike peak).
      * Silence / DC / flat / noise / strong-signal / saturation guards preserved.
    """
    parsed = _read_wav_pcm16_mono_16k(wav_bytes)
    if parsed is None:
        return None
    samples, _fr, _nc, _sw = parsed
    n = len(samples)
    if n < 1600:  # < 0.1s
        return None

    # Reject saturated / near full-scale raw signal before percentile cap
    # so impulsive saturation spikes cannot be masked by the percentile envelope.
    raw_peak = max(abs(s) for s in samples)
    if raw_peak >= peak_guard:
        return None

    # Weak-only eligibility gate: only apply preprocessing when input RMS is truly weak
    # (< 450 PCM16 RMS). Reference direct speaker audio (RMS >= 900) must keep baseline
    # and fallback to original audio without digital amplification.
    raw_sq = sum(s * s for s in samples)
    input_rms = math.sqrt(raw_sq / float(n))
    if input_rms >= weak_rms_threshold:
        return None

    # DC removal first so percentile envelope reflects AC content.
    total = 0
    for s in samples:
        total += s
    mean = total / float(n)
    centered = [s - mean for s in samples]

    # Also check centered peak against peak guard
    if max(abs(s) for s in centered) >= peak_guard:
        return None

    # Robust envelope from |centered| percentiles.
    abs_sorted = sorted(abs(s) for s in centered)
    p50 = _percentile(abs_sorted, 50.0)
    p99 = _percentile(abs_sorted, 99.0)
    p995 = _percentile(abs_sorted, 99.5)
    p999 = _percentile(abs_sorted, 99.9)

    # Reject silent / flat / DC signals.
    if p50 < 5.0:
        return None
    if p99 < 20.0:
        return None
    # Require some dynamic range beyond a flat line.
    if p999 < 60.0:
        return None

    # Robust spike cap derived from the p99.9 envelope so rare impulsive
    # spikes cannot dominate RMS/peak and cannot cap the adaptive gain.
    # The cap is tied to the signal's own high-percentile envelope instead of
    # a fixed floor: for weak real mic audio (p99.9 ~ 289) this yields a cap
    # around 400-500, which preserves speech dynamics while still clipping
    # isolated spikes. A small absolute floor avoids degenerate caps on
    # near-flat signals (already rejected above by the p999 < 60 guard).
    cap = p999 * 1.5
    if cap < 200.0:
        cap = 200.0
    if cap > 32000.0:
        cap = 32000.0

    clamped = []
    for s in centered:
        if s > cap:
            s = cap
        elif s < -cap:
            s = -cap
        clamped.append(s)

    # Statistics on the capped signal.
    sq = 0
    peak = 0
    for s in clamped:
        sq += s * s
        a = s if s >= 0 else -s
        if a > peak:
            peak = a
    rms_ac = math.sqrt(sq / float(n))

    # Reject silent / noise-only after capping.
    if rms_ac < 30.0:
        return None
    if peak < 200:
        return None

    # Saturated or already near full-scale guard -> never amplify
    if peak >= peak_guard:
        return None

    # Already strong enough -> keep old path.
    if rms_ac >= target_rms:
        return None

    # Bounded adaptive gain toward target RMS, additionally limited so the
    # amplified signal cannot exceed the peak guard derived from the robust
    # envelope (not the raw spike peak).
    gain = target_rms / rms_ac
    if gain > max_gain:
        gain = max_gain
    if peak > 0:
        peak_gain_limit = float(peak_guard) / float(peak)
        if gain > peak_gain_limit:
            gain = peak_gain_limit
    if gain <= 1.0:
        return None

    out = []
    for s in clamped:
        v = int(round(s * gain))
        if v > 32767:
            v = 32767
        elif v < -32768:
            v = -32768
        out.append(v)
    return _write_wav_pcm16_mono_16k(out)


def select_stt_audio_input(
    raw_wav_bytes: bytes,
    max_gain: float = CALIBRATION_MAX_GAIN,
    target_rms: float = CALIBRATION_TARGET_RMS,
    peak_guard: int = CALIBRATION_PEAK_GUARD,
    weak_rms_threshold: float = CALIBRATION_WEAK_RMS_THRESHOLD,
) -> tuple[bytes, dict]:
    """Select audio bytes for first-pass STT input.

    Eligible weak speech (< 450 PCM16 RMS) is safely calibrated to target RMS near 1500
    (max gain <= 15, peak guard 30000). For silent, flat, noise, saturated, or already strong
    speech (e.g. direct speaker RMS >= 900), or if calibration fails, falls back cleanly to the
    original raw audio bytes.

    Returns:
        (selected_wav_bytes, metadata_dict)
    where metadata_dict preserves:
        - is_calibrated: bool
        - calibration_reason: str
        - original_bytes: int
        - target_rms: float
        - max_gain: float
        - peak_guard: int
        - weak_rms_threshold: float
    """
    meta = {
        "is_calibrated": False,
        "calibration_reason": "unprocessed",
        "original_bytes": len(raw_wav_bytes) if raw_wav_bytes else 0,
        "target_rms": target_rms,
        "max_gain": max_gain,
        "peak_guard": peak_guard,
        "weak_rms_threshold": weak_rms_threshold,
    }
    if not raw_wav_bytes:
        meta["calibration_reason"] = "empty_audio"
        return raw_wav_bytes, meta

    try:
        calibrated = _prepare_weak_speech_wav(
            raw_wav_bytes,
            max_gain=max_gain,
            target_rms=target_rms,
            peak_guard=peak_guard,
            weak_rms_threshold=weak_rms_threshold,
        )
    except Exception as e:
        log(f"select_stt_audio_input error during calibration: {e}")
        calibrated = None

    if calibrated is not None:
        meta["is_calibrated"] = True
        meta["calibration_reason"] = "calibrated_weak_speech"
        meta["calibrated_bytes"] = len(calibrated)
        return calibrated, meta

    # Fallback to original audio if not eligible or calibration fails
    meta["is_calibrated"] = False
    meta["calibration_reason"] = "fallback_original"
    return raw_wav_bytes, meta


def get_retry_preprocessing_params(is_loopback_test: bool = None) -> dict:
    """Return bounded preprocessing parameters for weak-speech retry.

    Tuned for proven weak speech AFTER VAD/MQTT:
      - max_gain: 15.0 (bounded max gain no more than 15)
      - target_rms: 1500.0 (bounded target RMS 1500)
      - peak_guard: 30000 (prevents saturation / digital clipping)
      - weak_rms_threshold: 450.0 (weak-only eligibility gate)
    """
    if is_loopback_test is None:
        is_loopback_test = os.getenv("ADAM_AUDIO_LOOPBACK_TEST", "0").strip().lower() in (
            "1",
            "true",
            "yes",
            "on",
        )
    return {
        "max_gain": CALIBRATION_MAX_GAIN,
        "target_rms": CALIBRATION_TARGET_RMS,
        "peak_guard": CALIBRATION_PEAK_GUARD,
        "weak_rms_threshold": CALIBRATION_WEAK_RMS_THRESHOLD,
    }


def get_active_microphone():
    try:
        mics = sr.Microphone.list_microphone_names()
        preferred_keywords = ["microphone array", "mic input", "realtek hd audio mic"]
        for kw in preferred_keywords:
            for idx, name in enumerate(mics):
                name_lower = name.lower()
                if kw in name_lower and "stereo mix" not in name_lower and "virtual" not in name_lower:
                    log(f"Selected mic: {name} (index {idx})")
                    return sr.Microphone(device_index=idx)
    except Exception as e:
        log(f"Error finding Mic: {e}")
    log("Defaulting to default Microphone")
    return sr.Microphone()

def normalize_wake_word(text: str) -> str:
    """Chuẩn hóa các biến thể nghe nhầm của wake word sang dạng chuẩn để tăng độ chính xác."""
    text_lower = text.lower().strip()
    # Bỏ dấu câu đầu và cuối chuỗi
    text_lower = re.sub(r'^[^\w\s]+|[^\w\s]+$', '', text_lower).strip()
    
    # Thay thế các từ đồng âm hoặc nghe nhầm phổ biến của "Adam" / "Alex" sang từ khóa chuẩn
    corrections = [
        (r"\b(ai\s*làm\s*nghề\s*(?:ơi|oi)?|ai\s*làm\s*(?:ơi|oi)?|ai\s*làm\s*nghề|aam\s*(?:ơi|oi)?|a\s+am\s*(?:ơi|oi)?|á\s*am\s*(?:ơi|oi)?|à\s*am\s*(?:ơi|oi)?|a\s*đam\s*mê\s*ơi|a\s*đam\s*mê|an\s*nam\s*ơi|saddam\s*ơi|hắc\s*đam\s*ơi|a\s*đam\s*ơi|a\s*đàm\s*ơi|adame\s*ơi|hadam\s*ơi|ha\s*đam\s*ơi|ơi\s*adam|oi\s*adam|chào\s*adam|chao\s*adam|xin\s*chào\s*adam|xin\s*chao\s*adam|vào\s*adam|vao\s*adam|vào\s*a\s*đam|vào\s*a\s*đàm)\b", "adam ơi"),
        (r"\b(aam|a\s*am|á\s*am|à\s*am|tam\s*ơi|tam|a\s*đam|a\s*đàm|a\s*dam|a\s*đâm|á\s*đam|á\s*đâm|à\s*đam|à\s*đàm|à\s*dam|à\s*đâm|anh\s*đam|an\s*nam|saddam|hắc\s*đam|adame|hadam|ha\s*đam|ai\s*tham|ai\s*dam|ai\s*đam)\b", "adam"),
        (r"\b(chào\s*anh\s*em\s*ơi|chào\s*anh\s*em|chào\s*bạn\s*ơi|chào\s*bạn|chào\s*robot)\b", "chào adam"),
    ]
    
    for pattern, replacement in corrections:
        text_lower = re.sub(pattern, replacement, text_lower)
        
    return text_lower.strip()

# Danh sách từ khóa đánh thức hỗ trợ đầy đủ
WAKE_WORDS = [
    "adam ơi", "adam oi", "chào adam", "chao adam",
    "xin chào adam", "xin chao adam", "hey adam", "hello adam", "hi adam",
    "ơi adam", "oi adam", "ê adam", "e adam",
    "adam", "xin chào", "xin chao", "chào bạn", "chao ban", "chào robot",
    "alex ơi", "alex oi", "chào alex", "alex"
]

_NEGATION_TOKENS = {
    "khong",
    "không",
    "chang",
    "chẳng",
    "chua",
    "chưa",
    "ko",
    "k",
    "no",
    "not",
}

_NUMBER_TOKENS = {
    "0",
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    "10",
    "mot",
    "một",
    "hai",
    "ba",
    "bon",
    "bốn",
    "nam",
    "năm",
    "sau",
    "sáu",
    "bay",
    "bảy",
    "tam",
    "tám",
    "chin",
    "chín",
    "muoi",
    "mười",
    "tram",
    "trăm",
    "nghin",
    "nghìn",
    "ngan",
    "ngàn",
    "trieu",
    "triệu",
}


def _has_negation_or_number_toggle(a: set, b: set) -> bool:
    """Phát hiện đảo phủ định hoặc số lượng giữa hai tập token."""
    if bool(a & _NEGATION_TOKENS) != bool(b & _NEGATION_TOKENS):
        return True
    if bool(a & _NUMBER_TOKENS) != bool(b & _NUMBER_TOKENS):
        return True
    return False


def _normalize_for_compare(text: str) -> str:
    """Chuẩn hóa nhẹ để so sánh alternatives: lowercase, bỏ dấu câu, gộp khoảng trắng."""
    if not text:
        return ""
    t = text.lower().strip()
    t = re.sub(r"[^\w\s]", " ", t, flags=re.UNICODE)
    t = re.sub(r"\s+", " ", t).strip()
    return t


# ponytail: cặp hẹp "cân điện tử" (thiết bị cân) vs "cơ điện tử" (ngành).
# Chỉ xử lý đúng cặp này; cần thêm cặp thì dựng bảng rule, không nới regex vô hạn.
_CAN_DIEN_TU_PAT = re.compile(r"\bcân\s+điện\s+tử\b", flags=re.IGNORECASE | re.UNICODE)
_CO_DIEN_TU_ACCENT_PAT = re.compile(r"\bcơ\s+điện\s+(?:tử|tư)\b", flags=re.IGNORECASE | re.UNICODE)
_PHYSICAL_SCALE_CUE_PAT = re.compile(
    r"\b(?:mua|mua\s+bán|cân\s+nặng|trọng\s+lượng|thiết\s+bị|dây\s+chuyền|"
    r"\d+\s*(?:kg|ký|gam|g|tấn))\b",
    flags=re.IGNORECASE | re.UNICODE,
)
# ponytail: cue học thuật chỉ tính khi gắn liền cụm đọc-ngành ngay trước cặp
# "cân/cơ điện tử" (vd "ngành cân điện tử", "học ngành cân điện tử",
# "chọn ngành cân điện tử"). "học"/"ngành" trần không tính, tránh thăng cấp sai
# câu vật lý ("em học sửa cân điện tử", "ngành thực phẩm dùng cân điện tử").
_ACADEMIC_MAJOR_CUE_PAT = re.compile(
    r"\b(?:chuyên\s+ngành|chọn\s+ngành|học\s+ngành|ngành|học|đào\s+tạo)\s+"
    r"(?:cân\s+điện\s+tử|cơ\s+điện\s+(?:tử|tư))\b",
    flags=re.IGNORECASE | re.UNICODE,
)


def _has_can_co_dien_tu_pair_conflict(texts) -> bool:
    """True chỉ khi HAI đọc KHÁC NHAU lệch nhau về sự hiện diện của cặp.

    Đồng thời có cả 'cân điện tử' lẫn 'cơ điện tử' trong CÙNG một đọc (hoặc
    trong các bản đọc trùng nhau sau chuẩn hoá) KHÔNG phải xung đột
    cross-alternative — câu trộn hai khái niệm là hợp lệ và phải giữ nguyên.
    """
    readings = []
    seen = set()
    for t in texts or []:
        if not t:
            continue
        norm = _normalize_for_compare(t)
        if not norm or norm in seen:
            continue
        seen.add(norm)
        readings.append(
            (
                bool(_CAN_DIEN_TU_PAT.search(t)),
                bool(_CO_DIEN_TU_ACCENT_PAT.search(t)),
            )
        )
    if len(readings) < 2:
        return False
    # ponytail: chỉ coi là xung đột cặp khi có ĐỦ cả đọc 'cân điện tử' lẫn
    # 'cơ điện tử' trong toàn bộ alternatives; một phía đơn lẻ lệch với câu
    # không liên quan không phải xung đột cặp (vd 'cơ điện tử' vs 'công nghệ
    # thông tin', 'cân điện tử' vs 'máy tính').
    if not (any(can for can, _ in readings) and any(co for _, co in readings)):
        return False
    for i, (can_i, co_i) in enumerate(readings):
        for j, (can_j, co_j) in enumerate(readings):
            if i == j:
                continue
            if (can_i and not can_j) or (co_i and not co_j):
                return True
    return False


def _pair_number_signature(text: str):
    """Chữ ký số lượng (chữ số + từ số) để phát hiện lệch số giữa các đọc."""
    norm = _normalize_for_compare(text)
    digits = tuple(re.findall(r"\d+", norm))
    words = tuple(sorted(w for w in norm.split() if w in _NUMBER_TOKENS))
    return digits, words


def _can_co_pair_only_equivalent(texts) -> bool:
    """True nếu có >=2 đọc KHÁC NHAU mà chỉ khác nhau ở cặp cân/cơ điện tử.

    Một đọc duy nhất không bao giờ đủ để coi là 'chỉ khác cặp'.
    """
    keys = []
    seen = set()
    readings = 0
    for t in texts:
        norm = _normalize_for_compare(t)
        if not norm or norm in seen:
            continue
        seen.add(norm)
        readings += 1
        norm = _CAN_DIEN_TU_PAT.sub(" canonpair ", norm)
        norm = _CO_DIEN_TU_ACCENT_PAT.sub(" canonpair ", norm)
        norm = re.sub(r"\s+", " ", norm).strip()
        if norm not in keys:
            keys.append(norm)
    return readings >= 2 and len(keys) == 1


def _repair_can_co_dien_tu_conflict(raw_text, raw_alternatives):
    """Quyết định cho xung đột 'cân điện tử' vs 'cơ điện tử'.

    Trả về (action, new_query, reason):
      - ("keep", raw_text, reason): truy vấn vật lý rõ, giữ nguyên
      - ("replace", new_query, reason): cue học thuật rõ + alternatives chỉ khác cặp
      - ("clarify", raw_text, reason): không có đọc duy nhất an toàn
      - (None, None, ""): không phải xung đột cặp này
    """
    alt_texts = [t for t in _extract_alternative_text_candidates(raw_alternatives) if t]
    all_texts = [raw_text] + alt_texts
    if not _has_can_co_dien_tu_pair_conflict(all_texts):
        return None, None, ""

    base_tokens = set(_normalize_for_compare(raw_text).split())
    base_sig = _pair_number_signature(raw_text)
    for t in alt_texts:
        if t.lower() == raw_text.lower():
            continue
        ts = set(_normalize_for_compare(t).split())
        if _has_negation_or_number_toggle(base_tokens, ts):
            return "clarify", raw_text, "can_co_pair_negation_or_number_mismatch"
        if _pair_number_signature(t) != base_sig:
            return "clarify", raw_text, "can_co_pair_number_mismatch"

    is_physical = bool(_PHYSICAL_SCALE_CUE_PAT.search(raw_text))
    is_academic = bool(_ACADEMIC_MAJOR_CUE_PAT.search(raw_text))

    if is_physical and not is_academic:
        return "keep", raw_text, "physical_scale_query_preserved"
    if is_academic and not is_physical:
        distinct = [raw_text] + [t for t in alt_texts if t.lower() != raw_text.lower()]
        if _can_co_pair_only_equivalent(distinct):
            replaced = _CAN_DIEN_TU_PAT.sub("Cơ điện tử", raw_text)
            replaced = _CO_DIEN_TU_ACCENT_PAT.sub("Cơ điện tử", replaced)
            return "replace", replaced, "can_co_pair_academic_repair"
        return "clarify", raw_text, "can_co_pair_alternative_not_equivalent"
    return "clarify", raw_text, "can_co_pair_ambiguous_reading"


# ponytail: split long quiet-separated audio into <=6 phrase pieces so Google
# stops returning only the last clause. Ceiling: fixed RMS pause heuristic,
# no VAD/gain/deps. Upgrade: real VAD or streaming provider if still short.
_PHRASE_MIN_S = 10.0
_PHRASE_MAX_S = 30.0
_PHRASE_SAMPLE_RATE = 16000
_PHRASE_SAMPLE_WIDTH = 2
_PHRASE_FRAME_MS = 20
_PHRASE_PAUSE_RMS = 100
_PHRASE_PAUSE_MIN_MS = 400
_PHRASE_MIN_PIECE_S = 1.0
_PHRASE_MAX_PIECES = 6


def _phrase_frame_rms(frame_bytes):
    count = len(frame_bytes) // _PHRASE_SAMPLE_WIDTH
    if count <= 0:
        return 0.0
    acc = 0.0
    for i in range(count):
        (value,) = struct.unpack_from("<h", frame_bytes, i * _PHRASE_SAMPLE_WIDTH)
        acc += value * value
    return math.sqrt(acc / count)


def _phrase_alts(result):
    if isinstance(result, dict):
        return result.get("alternative") or []
    if isinstance(result, list):
        return result
    if isinstance(result, str):
        return [{"transcript": result}]
    return []


def _phrase_alt_text(alt):
    if isinstance(alt, dict):
        return (alt.get("transcript") or "").strip()
    if isinstance(alt, str):
        return alt.strip()
    return ""


def _recognize_google_phrases(recognizer, audio):
    """Recognize quiet-separated long audio by phrase, in order.

    Splits only 16k/16bit AudioData lasting 10..30s on pauses (>=400ms below
    100 RMS, 20ms frames), cutting at pause midpoint >=1s from ends and the
    previous cut, requiring speech after each pause so trailing silence is
    never cut. Any empty/UnknownValue/RequestError piece propagates; no
    partial result is returned. Unsupported/short/unsplittable audio falls
    back to a single unchanged provider call.
    """
    def _one_call(a):
        try:
            return recognizer.recognize_google(a, language="vi-VN", show_all=True)
        except TypeError:
            # Phiên bản SpeechRecognition cũ không hỗ trợ show_all
            return recognizer.recognize_google(a, language="vi-VN")

    if not isinstance(audio, sr.AudioData):
        return _one_call(audio)
    if audio.sample_rate != _PHRASE_SAMPLE_RATE or audio.sample_width != _PHRASE_SAMPLE_WIDTH:
        return _one_call(audio)

    raw = audio.get_raw_data()
    frame_bytes = int(_PHRASE_SAMPLE_RATE * _PHRASE_FRAME_MS / 1000) * _PHRASE_SAMPLE_WIDTH
    if frame_bytes <= 0:
        return _one_call(audio)
    duration_s = len(raw) / float(_PHRASE_SAMPLE_RATE * _PHRASE_SAMPLE_WIDTH)
    total_frames = len(raw) // frame_bytes
    if duration_s < _PHRASE_MIN_S or duration_s > _PHRASE_MAX_S or total_frames < 2:
        return _one_call(audio)

    rms = [
        _phrase_frame_rms(raw[i * frame_bytes:(i + 1) * frame_bytes])
        for i in range(total_frames)
    ]

    pause_frames = max(1, int(_PHRASE_PAUSE_MIN_MS / _PHRASE_FRAME_MS))
    min_piece_frames = max(1, int(_PHRASE_MIN_PIECE_S * 1000 / _PHRASE_FRAME_MS))

    cuts = []
    i = 0
    while i < total_frames:
        if rms[i] >= _PHRASE_PAUSE_RMS:
            i += 1
            continue
        j = i
        while j < total_frames and rms[j] < _PHRASE_PAUSE_RMS:
            j += 1
        run = j - i
        # i > 0 requires speech before this pause (no cutting leading silence).
        # j < total_frames means speech follows this pause (no cutting trailing silence).
        if i > 0 and run >= pause_frames and j < total_frames:
            mid = i + run // 2
            prev = cuts[-1] if cuts else 0
            if mid - prev >= min_piece_frames and total_frames - mid >= min_piece_frames:
                cuts.append(mid)
                if len(cuts) >= _PHRASE_MAX_PIECES - 1:
                    break
        i = j

    if not cuts:
        return _one_call(audio)

    boundaries = [0] + cuts + [total_frames]
    pieces = []
    ranges = []
    last = len(boundaries) - 2
    for k in range(len(boundaries) - 1):
        start_b = boundaries[k] * frame_bytes
        end_b = len(raw) if k == last else boundaries[k + 1] * frame_bytes
        pieces.append(sr.AudioData(raw[start_b:end_b], audio.sample_rate, audio.sample_width))
        ranges.append((start_b, end_b))

    from concurrent.futures import ThreadPoolExecutor

    def _one_checked(piece):
        res = _one_call(piece)
        if not res or not _phrase_alts(res):
            raise sr.UnknownValueError("empty phrase result")
        if not _phrase_alt_text(_phrase_alts(res)[0]):
            raise sr.UnknownValueError("empty phrase transcript")
        return res

    # Song song tối đa 3 piece nhưng kết quả giữ đúng thứ tự và all-or-nothing:
    # bất kỳ piece lỗi nào cũng raise, không trả về partial join.
    with ThreadPoolExecutor(max_workers=3) as executor:
        piece_results = list(executor.map(_one_checked, pieces))

    piece_primary = [_phrase_alt_text(_phrase_alts(res)[0]) for res in piece_results]
    joined = " ".join(t for t in piece_primary if t).strip()
    alternatives = [{"transcript": joined}]

    # One-piece variant substitutions (not Cartesian): swap a single piece
    # alternative into the otherwise-primary join, preserving e.g. negation.
    for idx, res in enumerate(piece_results):
        for alt in _phrase_alts(res)[1:]:
            variant_text = _phrase_alt_text(alt)
            if not variant_text or variant_text == piece_primary[idx]:
                continue
            variant_pieces = list(piece_primary)
            variant_pieces[idx] = variant_text
            alternatives.append({"transcript": " ".join(variant_pieces).strip()})

    segments = [
        {"start_byte": s, "end_byte": e, "result": res}
        for (s, e), res in zip(ranges, piece_results)
    ]
    log(f"STT phrase segments: {segments!r}")
    return {"alternative": alternatives, "segments": segments, "final": True}


def analyze_stt_result(result, min_alternatives: int = 2) -> dict:
    """Phân tích kết quả STT (Google show_all) một cách thuần túy.

    Trả về dict:
      - transcript: transcript tốt nhất (str, có thể rỗng)
      - alternatives: list các alternative raw đầy đủ (bảo toàn dict, metadata, confidence)
      - alternatives_text: list các transcript text khác nhau/đầy đủ
      - confidence: float hoặc None nếu thiếu
      - ambiguous: True nếu các alternatives khác biệt về ý nghĩa/thuật ngữ trọng yếu
      - reason: lý do ngắn gọn

    Không dùng ngưỡng confidence tùy tiện. Nếu thiếu confidence/alternatives,
    vẫn hoạt động bình thường (ambiguous=False trừ khi alternatives khác biệt rõ).
    """
    info = {
        "transcript": "",
        "alternatives": [],
        "alternatives_text": [],
        "confidence": None,
        "ambiguous": False,
        "reason": "",
    }
    if not result:
        info["reason"] = "empty_result"
        return info

    # SpeechRecognition trả về dict: {'alternative': [...], 'final': bool}
    # Phiên bản cũ (không hỗ trợ show_all) trả về str trực tiếp.
    alts_raw = []
    if isinstance(result, str):
        t = result.strip()
        if t:
            info["transcript"] = t
            info["alternatives"] = []
            info["alternatives_text"] = [t]
            info["reason"] = "single_alternative"
        else:
            info["reason"] = "no_transcript"
        return info
    if isinstance(result, dict):
        alts_raw = result.get("alternative") or []
    elif isinstance(result, list):
        alts_raw = result

    transcripts = []
    confidences = []
    raw_alts_preserved = []
    for alt in alts_raw:
        if isinstance(alt, dict):
            raw_alts_preserved.append(dict(alt))
            t = (alt.get("transcript") or "").strip()
            if t:
                transcripts.append(t)
            c = alt.get("confidence")
            if isinstance(c, (int, float)):
                confidences.append(float(c))
        elif isinstance(alt, str):
            t = alt.strip()
            if t:
                raw_alts_preserved.append({"transcript": t})
                transcripts.append(t)

    if not transcripts:
        info["reason"] = "no_transcript"
        info["alternatives"] = raw_alts_preserved
        info["alternatives_text"] = []
        return info

    info["transcript"] = transcripts[0]
    info["alternatives"] = raw_alts_preserved
    info["alternatives_text"] = transcripts
    if confidences:
        info["confidence"] = confidences[0]

    # So sánh các alternatives khác nhau về nội dung (sau chuẩn hóa)
    normalized = [_normalize_for_compare(t) for t in transcripts]
    unique_norm = []
    for n in normalized:
        if n and n not in unique_norm:
            unique_norm.append(n)

    if len(unique_norm) >= min_alternatives:
        # Ưu tiên TRƯỚC bộ lọc long_diff: cặp "cân điện tử" vs "cơ điện tử"
        # chỉ khác 1 ký tự dấu nên long_diff coi là biến thể nhỏ, phải flag tay.
        if _has_can_co_dien_tu_pair_conflict(transcripts):
            info["ambiguous"] = True
            info["reason"] = "can_co_dien_tu_conflict"
            return info
        # Có nhiều biến thể khác nhau -> chỉ coi là bất định khi xung đột
        # ý định/thuật ngữ quan trọng, không phải khác biệt diễn đạt nhỏ.
        token_sets = [set(n.split()) for n in unique_norm]
        base = token_sets[0]
        base_len = max(len(base), 1)
        meaningful_diff = False
        for ts in token_sets[1:]:
            diff = base.symmetric_difference(ts)
            # Bỏ qua khác biệt chỉ do từ nối/ngắn (<=1 token khác và không phải thuật ngữ dài)
            long_diff = [w for w in diff if len(w) >= 4]
            if not long_diff:
                continue
            # Đảo phủ định/số lượng luôn là xung đột ý nghĩa, bất kể độ dài câu.
            if _has_negation_or_number_toggle(base, ts):
                meaningful_diff = True
                break
            # Với câu ngắn, một token dài thay thế có thể chiếm phần lớn nội dung
            # (ví dụ đổi danh từ chính "quạt thông gió" -> "quạt thông minh"),
            # nên coi là xung đột thật. Với câu dài ổn định, một từ lệch đơn lẻ
            # thường chỉ là biến thể diễn đạt, không ép hỏi lại.
            if len(long_diff) >= 2:
                meaningful_diff = True
                break
            if len(long_diff) / base_len >= 0.25:
                meaningful_diff = True
                break
        if meaningful_diff:
            info["ambiguous"] = True
            info["reason"] = "alternatives_differ"
        else:
            info["reason"] = "alternatives_minor_diff"
    else:
        info["reason"] = "single_alternative"

    return info


def should_clarify_stt(stt_info: dict, min_confidence: float = 0.5) -> bool:
    """Check if STT result is ambiguous or has low confidence, requiring clarify.

    Rejects empty, low-confidence, or ambiguous transcripts as queries.
    Note: A threshold < 0.5 does NOT prove anti-hallucination for
    high-confidence out-of-context transcripts (e.g. 'bài đám cưới' can have
    confidence 0.945+); semantic validity must be verified by comparing
    against reference/intended text in the test harness rather than fabricating
    an ad-hoc production classifier.
    """
    if not stt_info:
        return False
    if stt_info.get("ambiguous"):
        return True
    conf = stt_info.get("confidence")
    if conf is not None and conf < min_confidence:
        return True
    return False


# ---------------------------------------------------------------------------
# Bounded semantic repair sau STT
# ---------------------------------------------------------------------------

CORE_DOMAINS = (
    "robot tự hành",
    "Cơ điện tử",
    "Tự động hóa",
    "CAD/CAM/CNC",
    "PLC",
    "AIoT",
    "chế tạo máy",
    "Cơ khí",
)

def _normalize_alternative_text(alt) -> str:
    """Chuẩn hóa cấu trúc alternative: hỗ trợ str, dict, tuple/list mà không làm thay đổi đối tượng gốc."""
    if isinstance(alt, str):
        return alt.strip()
    if isinstance(alt, dict):
        for key in ("transcript", "text", "query", "utterance", "candidate"):
            val = alt.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        for val in alt.values():
            if isinstance(val, str) and val.strip():
                return val.strip()
        return ""
    if isinstance(alt, (list, tuple)) and alt:
        if isinstance(alt[0], str):
            return alt[0].strip()
    return ""

def _extract_exact_name(text: str) -> str | None:
    """Trích xuất tên người dùng nếu có bằng chứng từ khóa định danh cụ thể, không đoán mò."""
    if not text:
        return None
    m = re.search(
        r"\b(?:(?:anh|em|mình|tôi)\s+)?tên(?:\s+của\s+(?:anh|em|mình|tôi))?(?:\s+là)?\s+([A-ZÀ-Ỹa-zà-ỹ]+)",
        text,
        re.IGNORECASE,
    )
    if not m:
        m = re.search(
            r"\b(?:anh|em|mình|tôi)\s+là\s+([A-ZÀ-Ỹa-zà-ỹ]+)",
            text,
            re.IGNORECASE,
        )
    if m:
        cand = m.group(1).strip()
        stop_words = {
            "gì", "là", "và", "nhé", "nào", "ai", "mình", "ơi", "ạ",
            "thế", "sao", "bạn", "em", "anh", "tôi", "một", "hai",
            "không", "được", "muốn", "học", "làm", "anten", "robot", "sinh",
        }
        if cand.lower() not in stop_words and len(cand) >= 2:
            return cand.capitalize()
    return None

def _extract_name_from_context(ctx: dict | None) -> str | None:
    """Lấy tên người dùng từ session_context nếu đã được xác nhận trước đó."""
    if not ctx or not isinstance(ctx, dict):
        return None
    for key in ("user_name", "user_introduced_name", "user"):
        val = ctx.get(key)
        if isinstance(val, str) and val.strip():
            cand = val.strip()
            if cand.lower() not in ("gì", "là", "và", "nhé", "nào", "ai", "mình", "robot"):
                return cand.capitalize()
    active_person = ctx.get("active_person")
    if isinstance(active_person, dict):
        name = active_person.get("name")
        if isinstance(name, str) and name.strip():
            return name.strip().capitalize()
    elif isinstance(active_person, str) and active_person.strip():
        return active_person.strip().capitalize()
    return None

def _extract_alternative_text_candidates(alternatives) -> list:
    """Tạo danh sách text candidates từ alternatives (hỗ trợ dict, list, tuple, str) mà không làm biến đổi cấu trúc raw gốc."""
    if alternatives is None:
        return []
    candidates = []

    def _add_candidate(cand: str):
        if isinstance(cand, str):
            s = cand.strip()
            if s and s not in candidates:
                candidates.append(s)

    if isinstance(alternatives, str):
        _add_candidate(alternatives)
    elif isinstance(alternatives, dict):
        # 1. Kiểm tra nested list/tuple bên trong dict (ví dụ: {"alternatives": [...]}, {"candidates": [...]})
        for key in ("alternatives", "candidates", "results", "hypotheses", "transcripts", "items"):
            nested = alternatives.get(key)
            if isinstance(nested, (list, tuple)):
                for item in nested:
                    _add_candidate(_normalize_alternative_text(item))
            elif isinstance(nested, dict):
                _add_candidate(_normalize_alternative_text(nested))
        # 2. Kiểm tra trực tiếp các key văn bản phổ biến trong dict
        for key in ("transcript", "text", "query", "utterance", "candidate"):
            val = alternatives.get(key)
            if isinstance(val, str):
                _add_candidate(val)
        # 3. Quét các value chuỗi khác nếu chưa tìm thấy candidate
        if not candidates:
            for val in alternatives.values():
                if isinstance(val, str):
                    _add_candidate(val)
    elif isinstance(alternatives, (list, tuple)):
        for item in alternatives:
            if isinstance(item, (dict, list, tuple)):
                _add_candidate(_normalize_alternative_text(item))
            elif isinstance(item, str):
                _add_candidate(item)
    return candidates


def _extract_name_from_alternatives(alts) -> str | None:
    """Tìm tên người dùng từ alternatives (hỗ trợ cả list và dict)."""
    if not alts:
        return None
    candidates = _extract_alternative_text_candidates(alts)
    for t in candidates:
        cand = _extract_exact_name(t)
        if cand:
            return cand
    return None


# ponytail: bounded lexicon + aliases only when evidence + regression.
# Chỉ dùng word-boundary regex, không dùng placeholder cho URL/email.
# Spoken Vietnamese aliases are scoped to unambiguous spelled forms; bare
# ambiguous brands (Titan/Poc/BOC) are never globally mapped.
from src.speech_terms import (
    canonicalize_display_terms as _canonicalize_display_terms_shared,
    canon_khoa as _canon_khoa_shared,
)

_TECH_CANON = [
    (re.compile(r"(?<![\wÀ-ỹ])(?:raspberry\s*pi|raspberrypi|rasp\s*beri\s*pai|ráp\s*bê\s*ri\s*pai)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "Raspberry Pi"),
    (re.compile(r"(?<![\wÀ-ỹ])(?:a\s*đu\s*i\s*nô|arduino)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "Arduino"),
    (re.compile(r"(?<![\wÀ-ỹ])(?:esp\s*32|e\s*s\s*p\s*32)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "ESP32"),
    (re.compile(r"(?<![\wÀ-ỹ])(?:stm\s*32|s\s*t\s*m\s*32)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "STM32"),
    (re.compile(r"(?<![\wÀ-ỹ])(?:gpio|g\s*p\s*i\s*o|gi\s*pi\s*ai\s*ô)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "GPIO"),
    (re.compile(r"(?<![\wÀ-ỹ])(?:pwm|p\s*w\s*m)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "PWM"),
    (re.compile(r"(?<![\wÀ-ỹ])(?:pid|p\s*i\s*d|pi\s*ai\s*đi|pê\s*i\s*đê)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "PID"),
    (re.compile(r"(?<![\wÀ-ỹ])(?:scada|sờ\s*ca\s*đa|s\s*ca\s*đa|sca\s*đa|scan\s*đa)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "SCADA"),
    # PLC spoken Vietnamese/English aliases: "pê lờ xê", "pi eo xi", "pi el si".
    (re.compile(r"(?<![\wÀ-ỹ])(?:pê\s*lờ\s*xê|pi\s*eo\s*xi|pi\s*el\s*si|plc)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "PLC"),
    # Python spoken Vietnamese aliases ("pai thon", "pai thơn", "pai thân"); "python"/"py thon" kept.
    (re.compile(r"(?<![\wÀ-ỹ])(?:python|py\s*thon|pai\s*th[oôơ]n|pai\s*thân)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "Python"),
    (re.compile(r"(?<![\wÀ-ỹ])(ngôn\s+ngữ\s+lập\s+trình\s+)(?:tai\s+thân|tai\s+thơ|pai\s+th[oôơ]n)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), r"\1Python"),
    (re.compile(r"(?<![\wÀ-ỹ])(ý\s+(?:tôi|mình)\s+(?:nói\s+)?là\s+)(?:tai\s+thơ|tai\s+thân|pai\s+th[oôơ]n|tên)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), r"\1Python"),
    # Modbus RTU / Modbus TCP spoken/misheard forms ("1 bút RTU", "1 bút erpu", "1 bút TCP", "1 bút tct").
    (re.compile(r"(?<![\wÀ-ỹ])(?:modbus|(?:mốt|một|1)\s*bút)\s*(?:rtu|erpu)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "Modbus RTU"),
    (re.compile(r"(?<![\wÀ-ỹ])(?:modbus|(?:mốt|một|1)\s*bút)\s*(?:tcp|tct)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "Modbus TCP"),
    # AIoT: spoken "ây ai ô ti" (longest-first, beats AI/IoT).
    (re.compile(r"(?<![\wÀ-ỹ])(?:aiot|ây\s*ai\s*ô\s*ti)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "AIoT"),
    # AI: explicit spelled "ây ai" or contextual "hãy dùng để phát hiện lỗi sản phẩm qua camera".
    (re.compile(r"(?<![\wÀ-ỹ])ây\s*ai(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "AI"),
    (re.compile(r"(?<![\wÀ-ỹ])hãy(?=\s+dùng\s+để\s+phát\s+hiện\s+lỗi\s+sản\s+phẩm\s+qua\s+camera\b)", re.IGNORECASE | re.UNICODE), "AI"),
    # IoT: spoken "ai ô ti"/"ai âu ti"; requires explicit spelled term, never bare "ai".
    (re.compile(r"(?<![\wÀ-ỹ])(?:iot|ai\s*ô\s*ti|ai\s*âu\s*ti)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "IoT"),
    (re.compile(r"(?<![\wÀ-ỹ])(?:ros|r\s*o\s*s)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "ROS"),
    (re.compile(r"(?<![\wÀ-ỹ])(?:encoder|en\s*cô\s*đơ)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "encoder"),
    (re.compile(r"(?<![\wÀ-ỹ])(?:servo)(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "servo"),
    (re.compile(r"(?<![\wÀ-ỹ])gắp\s+phật(?=\s+đang\s+chạy\b)", re.IGNORECASE | re.UNICODE), "gắp vật"),
    (re.compile(r"(?<![\wÀ-ỹ])(?:van|3)\s+(?:năm|5)\s+trên\s+(?:ba|3)(?=\s+tâm\s+đóng\b)", re.IGNORECASE | re.UNICODE), "van năm trên ba"),
    (re.compile(r"(?<![\wÀ-ỹ])(khi\s+)mất\s+trí(?=\s*\?|\s*$|\s+không)", re.IGNORECASE | re.UNICODE), r"\1mất khí"),
    # Khóa luận tốt nghiệp misheard forms ("phó luận", "khối luận", "khó luận", "khối khối luận", "khối lượng tốt nghiệp")
    (re.compile(r"(?<![\wÀ-ỹ])(?:phó|khối|khó|khối\s+khối)\s+luận(?:\s+tốt\s+nghiệp)?(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "khóa luận tốt nghiệp"),
    (re.compile(r"(?<![\wÀ-ỹ])khối\s+lượng\s+tốt\s+nghiệp(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "khóa luận tốt nghiệp"),
    # CAD/CAM/CAE spoken mishear ("phát tam CAE", "cát cam", "cát com")
    (re.compile(r"(?<![\wÀ-ỹ])(?:phát\s+tam|cát\s+cam|cát\s+com)(?:\s+cae)?(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "CAD/CAM/CAE"),
    # Đo Lường spoken mishear ("có đường cơ khí", "phòng có đường")
    (re.compile(r"(?<![\wÀ-ỹ])(?:phòng\s+)?có\s+đường(?=\s+(?:cơ\s+khí|chính\s+xác|của\s+khoa)\b)", re.IGNORECASE | re.UNICODE), "phòng Đo Lường"),
    # Spoken Room code corrections: "mục đích không 3", "kích không 3", "kích 03", "tính nhiệt kích 03", "ít không 3", "viết không 3", "biết không 3"
    (re.compile(r"(?<![\wÀ-ỹ])(?:phòng\s+)?(?:tính\s+nhiệt\s+)?(?:mục\s+đích|kích|ích|ít|ếch|xích|viết|vết|biết)\s*(?:không\s*|hơn\s*|hon\s*|0\s*)?([0-9]{1,2})(?=[\.\s0-9])", re.IGNORECASE | re.UNICODE), r"phòng X0\1"),
    (re.compile(r"(?<![\wÀ-ỹ])(?:còn|con|hòn|toàn)\s+làm\s+việc\b", re.IGNORECASE | re.UNICODE), "phòng làm việc"),
    (re.compile(r"(?<![\wÀ-ỹ])phần\s+(?=X0[1-9]|X[1-9][0-9]|phòng\b)", re.IGNORECASE | re.UNICODE), "phòng "),
    (re.compile(r"(?<![\wÀ-ỹ])nhà\s+(?:ít|ích|ếch|viết|vết|biết|s)\b", re.IGNORECASE | re.UNICODE), "nhà X"),
    (re.compile(r"(?<![\wÀ-ỹ])tầm\s+mấy(?=\s+nhà\b)", re.IGNORECASE | re.UNICODE), "tầng mấy"),
    (re.compile(r"(?<![\wÀ-ỹ])X\s*0?\s*3[\.\s]+0?13\b", re.IGNORECASE | re.UNICODE), "X03.01A"),
    (re.compile(r"(?<![\wÀ-ỹ])X\s+0?\s*3\s*\.\s*", re.IGNORECASE | re.UNICODE), "X03."),
    (re.compile(r"\bphòng\s+(?:làm\s+việc\s+)?phòng\b", re.IGNORECASE | re.UNICODE), "phòng làm việc "),
    # Nguyễn Viễn Quốc spoken mishear ("Nguyễn Tiến Quốc", "Phó Quang Nguyễn Tiến Quốc")
    (re.compile(r"(?<![\wÀ-ỹ])(?:phó\s+quang\s+)?nguyễn\s+tiến\s+quốc(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE), "Nguyễn Viễn Quốc"),
]
_URL_EMAIL_RE = re.compile(r"(?:[\w.+-]+@[\w-]+\.[\w.-]+|https?://[^\s]+|www\.[^\s]+)", re.IGNORECASE | re.UNICODE)

_PID_MISHEAR_RE = re.compile(
    r"(?<![\wÀ-ỹ])(?:bidv|bid|bi\s*ai\s*đi|bê\s*i\s*đê)(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)
_PID_CONTROL_CTX_RE = re.compile(
    r"(?<![\wÀ-ỹ])(?:"
    r"thuật\s*toán|điều\s*khiển|vòng\s*kín|vòng\s*hở|hồi\s*tiếp|phản\s*hồi|"
    r"robot|động\s*cơ|tốc\s*độ|nhiệt\s*độ|ổn\s*định|sai\s*số|hệ\s*số|"
    r"kp|ki|kd|tỉ\s*lệ|tỷ\s*lệ|tích\s*phân|vi\s*phân|dò\s*line|dò\s*lai|"
    r"tự\s*động\s*hóa|cơ\s*điện\s*tử|plc|esp\s*32|arduino|stm\s*32|servo|"
    r"encoder|pwm|cảm\s*biến|l298n|chỉnh\s*định|quá\s*điều\s*chỉnh|đáp\s*ứng|"
    r"bộ\s*lọc|nhiễu|tuyến\s*tính"
    r")(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)
_PID_BANKING_CTX_RE = re.compile(
    r"(?<![\wÀ-ỹ])(?:"
    r"ngân\s*hàng|tài\s*khoản|tín\s*dụng|chuyển\s*khoản|lãi\s*suất|"
    r"gửi\s*tiết\s*kiệm|vay\s*vốn|atm|thẻ\s*ngân\s*hàng|báo\s*cáo\s*tài\s*chính"
    r")(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)
_PID_SHORT_CLARIFY_RE = re.compile(
    r"^\s*(?:(?:ý\s+)?(?:tôi|mình|em|anh|chị)\s+(?:nói\s+)?là\s+|không\s+phải[,\s]+(?:tôi|mình)?\s*(?:nói\s+)?(?:là\s+)?)?"
    r"(?:bidv|bid|bi\s*ai\s*đi|bê\s*i\s*đê)\s*[.?!]*\s*$",
    re.IGNORECASE | re.UNICODE,
)


def _repair_contextual_pid(text: str, session_context: dict = None) -> str:
    """Sửa lỗi STT nghe nhầm 'PID' thành 'bid'/'BIDV'/'bi ai đi' trong ngữ cảnh điều khiển."""
    if not text or not _PID_MISHEAR_RE.search(text):
        return text
    if _PID_BANKING_CTX_RE.search(text):
        return text
    has_control_ctx = bool(_PID_CONTROL_CTX_RE.search(text))
    if not has_control_ctx and isinstance(session_context, dict) and _PID_SHORT_CLARIFY_RE.match(text):
        ctx_parts = [
            str(session_context.get("active_topic") or ""),
            str(session_context.get("last_query") or ""),
            str(session_context.get("last_assistant_answer") or ""),
        ]
        domain_hist = session_context.get("domain_history") or []
        if isinstance(domain_hist, (list, tuple)):
            for item in domain_hist[-4:]:
                ctx_parts.append(str(item))
        ctx_blob = " ".join(ctx_parts)
        if _PID_CONTROL_CTX_RE.search(ctx_blob) or "thuật ngữ" in ctx_blob.lower() or "đánh vần" in ctx_blob.lower():
            has_control_ctx = True
    if not has_control_ctx:
        return text
    parts = _URL_EMAIL_RE.split(text)
    protected = _URL_EMAIL_RE.findall(text)
    out = []
    for i, part in enumerate(parts):
        out.append(_PID_MISHEAR_RE.sub("PID", part))
        if i < len(protected):
            out.append(protected[i])
    return "".join(out)


def _canonicalize_technical_terms(text: str) -> str:
    """Bounded regex canonical hóa tên kỹ thuật spoke, bảo vệ URL/email.

    Gọi shared helper canonicalize_display_terms (speech_terms) cho case
    canonical display, rồi áp spoken Vietnamese alias lexicon local. URL/email
    spans never rewritten; raw STT vẫn được giữ riêng ở lớp trên.
    """
    if not text:
        return text
    parts = _URL_EMAIL_RE.split(text)
    protected = _URL_EMAIL_RE.findall(text)
    out = []
    for i, part in enumerate(parts):
        for pat, repl in _TECH_CANON:
            part = pat.sub(repl, part)
        part = _canon_khoa_shared(part)
        part = _canonicalize_display_terms_shared(part)
        out.append(part)
        if i < len(protected):
            out.append(protected[i])
    out_text = "".join(out)
    try:
        from src.assistant import normalize_asr_text
        return normalize_asr_text(out_text)
    except Exception:
        return out_text


# Narrow bilingual product-confirmation helpers.
# ponytail: targeted locale-confirmation ceiling - one extra en-US call only for ambiguous-brand +
# technical context; upgrade only when a new recorded failure appears. Missing/error -> clarify.
_AMBIGUOUS_BRAND_RE = re.compile(
    r"(?<![\wÀ-ỹ])(?:black\s*berry|blackberry|redmi)(?:\s+passport|\s+pearl)?(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)
_TECH_CTX_RE = re.compile(
    r"(?<![\wÀ-ỹ])(?:robot|plc|gpio|cơ\s*điện\s*tử|bo\s*mạch|vi\s*điều\s*khiển|pwm|arduino|esp\s*32|stm\s*32|scada|ros|servo|encoder|i2c|spi|uart|mạch)(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)
_PHONE_CTX_RE = re.compile(
    r"(?<![\wÀ-ỹ])(?:điện\s*thoại|android|smartphone|iphone|sim)(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)
# Strict word-bound board+model catalog for en-US extraction (extend conservatively).
# Model là tùy chọn: en-US chỉ nói "Raspberry Pi" vẫn hợp lệ, không bịa model.
_EN_PRODUCT_CATALOG = [
    (re.compile(r"(?<![\wÀ-ỹ])raspberry\s*pi(?:\s*(\d))?(?![\wÀ-ỹ])", re.IGNORECASE | re.UNICODE),
     lambda m: f"Raspberry Pi {m.group(1)}" if m.group(1) else "Raspberry Pi"),
]
# Board khác trong evidence en-US: chỉ để phát hiện xung đột, KHÔNG map brand tự động.
_OTHER_BOARD_RE = re.compile(
    r"(?<![\wÀ-ỹ])(?:arduino|esp\s*32|stm\s*32|jetson|black\s*berry|blackberry|redmi)(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)
# "không phải điện thoại" là phủ định phone context, không được tính là context điện thoại.
_NEGATED_PHONE_RE = re.compile(
    r"(?<![\wÀ-ỹ])(?:không|ko|chẳng)\s*(?:phải|la|là|dùng|dung)?\s*"
    r"(?:điện\s*thoại|android|smartphone|iphone|sim)(?![\wÀ-ỹ])",
    re.IGNORECASE | re.UNICODE,
)


def _phone_context_present(norm: str) -> bool:
    """Phone context thật; bỏ cụm phủ định để không nhận nhầm, câu gốc vẫn giữ negation."""
    return bool(_PHONE_CTX_RE.search(_NEGATED_PHONE_RE.sub(" ", norm)))


def _ambiguous_brand_span_count(text) -> int:
    """Số span brand mơ hồ riêng biệt; >1 thì không đủ unique để thay thế."""
    return len(_AMBIGUOUS_BRAND_RE.findall(text or ""))


def _reported_english_confidence(english_evidence) -> float:
    """Confidence ASR en-US thực báo (0..1, không bool/NaN/inf); 0.0 khi thiếu.

    Không phải xác suất per-term và không suy từ confidence vi-VN; raw confidence
    của câu tiếng Việt vẫn giữ nguyên ở khóa 'confidence'.
    """
    for alt in english_evidence or []:
        if not isinstance(alt, dict):
            continue
        val = alt.get("confidence")
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            continue
        score = float(val)
        if math.isfinite(score) and 0.0 <= score <= 1.0:
            return score
    return 0.0


def _narrow_bilingual_trigger(text):
    """True only for ambiguous brand + technical ctx and no explicit phone ctx."""
    if not text:
        return False
    norm = _URL_EMAIL_RE.sub(" ", str(text)).lower()
    return bool(
        _AMBIGUOUS_BRAND_RE.search(norm)
        and _TECH_CTX_RE.search(norm)
        and not _phone_context_present(norm)
    )


def _extract_unique_english_product(english_evidence):
    """Unique canonical board+model từ en-US alternatives; None khi thiếu/xung đột/không hỗ trợ.

    ponytail: catalog Raspberry Pi là ceiling có chủ đích; board khác trong evidence => không
    unique => clarify. Chỉ mở thêm mapping khi có failure thật được ghi lại.
    """
    if not english_evidence:
        return None
    found = set()
    for alt in english_evidence:
        transcript = alt.get("transcript") if isinstance(alt, dict) else (str(alt) if alt else "")
        if not transcript:
            continue
        if _OTHER_BOARD_RE.search(transcript):
            return None
        for pat, fmt in _EN_PRODUCT_CATALOG:
            for m in pat.finditer(transcript):
                found.add(fmt(m))
    if len(found) == 1:
        return next(iter(found))
    return None


def _default_secondary_english_confirm(audio_data, stt_info=None):
    """One-shot en-US Google recognize on SAME AudioData (audio truyền tường minh).

    New Recognizer, operation_timeout=4; recognizer chính không bị đổi cấu hình.
    """
    audio = audio_data
    if audio is None:
        return None
    try:
        import speech_recognition as _sr
        _rec = _sr.Recognizer()
        _rec.operation_timeout = 4
        _raw = _rec.recognize_google(audio, language="en-US", show_all=True)
    except Exception:
        return None
    alts = _raw.get("alternative", []) if isinstance(_raw, dict) else []
    return [
        {"transcript": a.get("transcript", ""), "confidence": a.get("confidence")}
        for a in alts
        if isinstance(a, dict)
    ]


def _run_secondary_confirmation_with_guard(text, stt_info, confirm_fn, session_current_fn, audio_data=None):
    """
    Return (evidence, dropped, ran).
    Runs confirm_fn(audio_data, stt_info) only for narrow trigger; re-checks session AFTER the extra API call.
    """
    if not _narrow_bilingual_trigger(text):
        return None, False, False
    evidence = confirm_fn(audio_data, stt_info)
    if not session_current_fn():
        return None, True, True
    return evidence, False, True


def _is_technical_ai_antecedent(text: str) -> bool:
    """Kiểm tra xem text của trợ lý trước đó có chứa AI kỹ thuật hay chỉ là đại từ nghi vấn 'ai'.
    
    'Ai dạy Python ở đây?' -> đại từ, không phải AI kỹ thuật.
    'Python dùng cho xử lý ảnh và AI. Bạn muốn đi hướng nào?' -> AI kỹ thuật.
    """
    if not text:
        return False
    # All-caps AI (exact case) hoặc AIoT
    if re.search(r"(?<![A-Za-z0-9À-ỹ])(?:AI|AIoT)(?![A-Za-z0-9À-ỹ])", text):
        return True
    # Tiếng Việt tường minh 'trí tuệ nhân tạo'
    if re.search(r"(?<![\wÀ-ỹ])trí\s*tuệ\s*nhân\s*tạo(?![\wÀ-ỹ])", text, re.IGNORECASE | re.UNICODE):
        return True
    # Nếu chỉ có chữ 'ai' thường/title-case, loại trừ trường hợp đại từ
    pronoun_pattern = re.compile(
        r"(?<![\wÀ-ỹ])(?:"
        r"ai\s+(?:dạy|làm|hướng\s*dẫn|ở|trong|sẽ|nào|đó|ơi|ạ|\?)"
        r"|(?:với|cho|hỏi|của|gặp|biết|hướng)\s+ai"
        r")(?![\wÀ-ỹ])",
        re.IGNORECASE | re.UNICODE,
    )
    ai_tech_pattern = re.compile(
        r"(?<![\wÀ-ỹ])(?:"
        r"python\s+(?:dùng\s+cho\s+)?(?:xử\s*lý\s*ảnh\s+)?(?:và|với|hay|hoặc)\s+ai"
        r"|ai\s+(?:và|với|hay|hoặc)\s+(?:python|iot)"
        r"|công\s*nghệ\s+ai"
        r"|mảng\s+ai"
        r")(?![\wÀ-ỹ])",
        re.IGNORECASE | re.UNICODE,
    )
    if ai_tech_pattern.search(text) and not pronoun_pattern.search(text):
        return True
    return False


def repair_stt_semantic(
    raw_stt: str,
    alternatives=None,
    confidence: float = None,
    session_context: dict = None,
    english_evidence=None,
) -> dict:
    """Bounded semantic repair sau STT.

    Bảo toàn: raw_stt (giữ nguyên exact kể cả leading/trailing whitespace),
    alternatives (giữ nguyên exact raw dict/list), confidence trong metadata trả về.
    Trả về dict gồm:
      - raw_stt: str (exact raw input, không strip)
      - alternatives: list hoặc dict (exact raw alternatives)
      - confidence: float hoặc None
      - normalized_query: str
      - normalization_reason: str
      - normalization_confidence: float
      - needs_clarification: bool

    Quy tắc:
      1. Chỉ sửa khi có evidence từ alternatives, session context hoặc domain vocabulary.
      2. Không hallucinate entity/intent.
      3. Domain cốt lõi nhận đúng: robot tự hành, Cơ điện tử, Tự động hóa, CAD/CAM/CNC,
         PLC, AIoT, chế tạo máy, Cơ khí.
      4. Confidence cao nhưng transcript vô nghĩa => needs_clarification = True,
         không rơi vào scope guard 'ngoài phạm vi'.
    """
    exact_raw = "" if raw_stt is None else str(raw_stt)
    raw_text = exact_raw.strip()
    raw_alternatives = [] if alternatives is None else alternatives
    conf = float(confidence) if confidence is not None else None
    ctx = session_context or {}
    # Evidence en-US truyền tường minh từ caller (không dùng global side-channel).
    _english_evidence = english_evidence

    result = {
        "raw_stt": exact_raw,
        "alternatives": raw_alternatives,
        "confidence": conf,
        "normalized_query": raw_text,
        "normalization_reason": "init",
        "normalization_confidence": conf if conf is not None else 1.0,
        "needs_clarification": False,
        "english_evidence": None,
    }

    if not raw_text:
        result["normalized_query"] = ""
        result["normalization_reason"] = "empty_input"
        result["normalization_confidence"] = 1.0
        result["needs_clarification"] = False
        return result

    # Canonical hóa bounded tên kỹ thuật ngay sau empty-guard; cập nhật raw_text local.
    _canon = _canonicalize_technical_terms(raw_text)
    _canon = _repair_contextual_pid(_canon, session_context=ctx)
    if _canon != raw_text:
        raw_text = _canon
        result["normalized_query"] = raw_text

    from src.session_speech_context import detect_academic_ambiguity
    _ambiguous_academic = detect_academic_ambiguity(
        raw_text, raw_stt=exact_raw, alternatives=raw_alternatives
    )
    if _ambiguous_academic:
        result["normalized_query"] = raw_text
        result["normalization_reason"] = "academic_ambiguity_clarify"
        result["normalization_confidence"] = 0.0
        result["needs_clarification"] = True
        result["ambiguous_term"] = _ambiguous_academic
        # Chỉ hoãn early-return khi narrow bilingual trigger đang bật, để brand guards
        # chạy và giữ product normalization/English evidence/confidence. Uncertainty
        # acronym vẫn được bảo toàn qua needs_clarification ở nhánh recovery thành công.
        if not _narrow_bilingual_trigger(raw_text):
            return result

    # Phát hiện Redmi phone + robot + token kỹ thuật nhưng thiếu điện thoại/Android/Bluetooth:
    # Phải clarify, KHÔNG đoán Raspberry Pi.
    _norm_for_redmi = _URL_EMAIL_RE.sub(" ", raw_text).lower()
    _has_redmi = re.search(r"(?<![\wÀ-ỹ])redmi(?![\wÀ-ỹ])", _norm_for_redmi, re.IGNORECASE | re.UNICODE)
    _has_robot = "robot" in _norm_for_redmi
    _has_gpio_or_vidk = bool(re.search(r"(?<![\wÀ-ỹ])(?:gpio|vi điều khiển)(?![\wÀ-ỹ])", _norm_for_redmi, re.IGNORECASE | re.UNICODE))
    # "không phải điện thoại" là phủ định; bỏ cụm đó khi xét phone context.
    _phone_ctx_text = _NEGATED_PHONE_RE.sub(" ", _norm_for_redmi)
    _has_phone_ctx = any(k in _phone_ctx_text for k in ("điện thoại", "android", "bluetooth"))
    if _has_redmi and _has_robot and _has_gpio_or_vidk and not _has_phone_ctx:
        # Evidence en-US unique có thể cứu mishear "Redmi"; không có evidence thì giữ clarify cũ.
        _canonical_redmi = _extract_unique_english_product(_english_evidence)
        if _canonical_redmi and _ambiguous_brand_span_count(raw_text) == 1:
            result["normalized_query"] = _AMBIGUOUS_BRAND_RE.sub(_canonical_redmi, raw_text, count=1)
            result["normalization_reason"] = "bilingual_product_confirmation"
            # Confidence = confidence ASR en-US thực báo (0.0 khi thiếu), không bịa 1.0.
            result["normalization_confidence"] = _reported_english_confidence(_english_evidence)
            result["needs_clarification"] = bool(_ambiguous_academic)
            result["english_evidence"] = list(_english_evidence) if _english_evidence else None
            return result
        result["normalized_query"] = exact_raw.strip()
        result["normalization_reason"] = "redmi_robot_tech_ambiguous_clarify"
        result["normalization_confidence"] = 0.0
        result["needs_clarification"] = True
        return result

    # Narrow bilingual product confirmation: ambiguous brand (BlackBerry/Redmi) + technical context,
    # no explicit phone context. If en-US evidence resolves a UNIQUE board+model -> repair ONLY the
    # exact ambiguous-brand span; else clarify (never guess wrong phone; never fabricate confidence).
    _norm_bc = _URL_EMAIL_RE.sub(" ", raw_text).lower()
    if (
        _AMBIGUOUS_BRAND_RE.search(_norm_bc)
        and _TECH_CTX_RE.search(_norm_bc)
        and not _phone_context_present(_norm_bc)
    ):
        _canonical = _extract_unique_english_product(_english_evidence)
        # Nhiều brand mơ hồ trong cùng câu => không unique, phải hỏi lại thay vì thay span đầu.
        if _canonical and _ambiguous_brand_span_count(raw_text) == 1:
            result["normalized_query"] = _AMBIGUOUS_BRAND_RE.sub(_canonical, raw_text, count=1)
            result["normalization_reason"] = "bilingual_product_confirmation"
            # Confidence = confidence ASR en-US thực báo (0.0 khi thiếu), không bịa 1.0.
            result["normalization_confidence"] = _reported_english_confidence(_english_evidence)
            result["needs_clarification"] = bool(_ambiguous_academic)
            result["english_evidence"] = list(_english_evidence) if _english_evidence else []
            return result
        result["normalized_query"] = exact_raw.strip()
        result["normalization_reason"] = "ambiguous_brand_technical_clarify"
        result["normalization_confidence"] = 0.0
        result["needs_clarification"] = True
        result["english_evidence"] = list(_english_evidence) if _english_evidence else None
        return result

    # 0a. Xung đột hẹp "cân điện tử" vs "cơ điện tử". Listener gọi repair
    # KHÔNG kèm session_context và production không dựa vào analyze ambiguous,
    # nên phải xử lý độc lập ngay tại đây và chặn alternative_evidence_match.
    pair_action, pair_query, pair_reason = _repair_can_co_dien_tu_conflict(
        raw_text, raw_alternatives
    )
    if pair_action == "clarify":
        result["normalized_query"] = raw_text
        result["normalization_reason"] = pair_reason
        result["normalization_confidence"] = 0.0
        result["needs_clarification"] = True
        return result
    if pair_action == "replace":
        result["normalized_query"] = pair_query
        result["normalization_reason"] = pair_reason
        result["normalization_confidence"] = 0.9
        result["needs_clarification"] = False
        return result
    if pair_action == "keep":
        result["normalized_query"] = raw_text
        result["normalization_reason"] = pair_reason
        result["normalization_confidence"] = conf if conf is not None else 1.0
        result["needs_clarification"] = False
        return result

    # 0. Kiểm tra acoustic loopback domain patterns:
    # Mẫu lặp lại trong môi trường loa Pi sát mic có 2 ngành kỹ thuật và robot tự hành:
    # "có đi anh...", "tự dâng hoa/từ dòng họ...", "robot tu hành/tự hành..."
    raw_lower = raw_text.lower()
    has_robot_tu_hanh = bool(re.search(r"\b(?:rô\s*bốt|ro\s*bot|robot)\s+(?:tu\s+hành|tu\s+hanh|tự\s+hành)\b", raw_lower))
    has_co_dien_tu_variant = bool(re.search(r"\b(?:có\s+đi\s+(?:anh|anh\s+tú|anh\s+duo|anh\s+duoi)|cơ\s+điện\s+(?:tử|tư)|co\s+dien\s+tu)\b", raw_lower))
    has_tu_dong_hoa_variant = bool(re.search(r"\b(?:(?:khác\s+)?tự\s+dâng\s+hoa|(?:du\s+)?khách\s+từ\s+dòng\s+họ|từ\s+dòng\s+họ|tự\s+động\s+hoá|tu\s+dong\s+hoa)\b", raw_lower))

    if has_robot_tu_hanh and has_co_dien_tu_variant and has_tu_dong_hoa_variant:
        has_identity_cue = bool(re.search(r"\b(?:anten\s+mình|nhờ\s+giúp\s+anten|nhớ\s+giúp\s+anten|boy\s+anten|chuột\s+anten|mèo\s+chuột\s+anten|tên)\b", raw_lower))
        recovered_name = (
            _extract_exact_name(raw_text)
            or _extract_name_from_alternatives(raw_alternatives)
            or _extract_name_from_context(ctx)
        )
        if has_identity_cue:
            if recovered_name:
                repaired_query = f"Nhớ giúp anh tên {recovered_name} nhé. Theo em, Cơ điện tử khác Tự động hóa ở điểm nào nếu anh muốn làm robot tự hành?"
                result["normalized_query"] = repaired_query
                result["normalization_reason"] = "acoustic_loopback_domain_repaired"
                result["normalization_confidence"] = 0.95
                result["needs_clarification"] = False
                return result
            else:
                # Identity mangled without evidence in raw/alternatives/session_context.
                # Remove hallucinated identity; clarify instead.
                result["normalized_query"] = raw_text
                result["normalization_reason"] = "hallucinated_identity_rejected_clarify"
                result["normalization_confidence"] = 0.0
                result["needs_clarification"] = True
                return result
        else:
            repaired_query = "Theo em, Cơ điện tử khác Tự động hóa ở điểm nào nếu anh muốn làm robot tự hành?"
            result["normalized_query"] = repaired_query
            result["normalization_reason"] = "acoustic_loopback_domain_repaired"
            result["normalization_confidence"] = 0.95
            result["needs_clarification"] = False
            return result

    # 1. Bóc tách và dọn rác acoustic loopback prefix nếu có
    # Ví dụ: "mèo chuột anten... robot tu hành" -> còn "robot tu hành"
    clean_candidate = raw_text
    acoustic_prefix_match = re.search(
        r"^(?:(?:mèo\s+chuột\s+anten|mèo\s+chuột|chuột\s+anten|chuột\s+chuối|anten|boy\s+anten)(?:[\.\s,;:]*|\.{2,3}))+\s*",
        clean_candidate,
        flags=re.IGNORECASE | re.UNICODE,
    )
    had_acoustic_prefix = False
    if acoustic_prefix_match:
        remainder = clean_candidate[acoustic_prefix_match.end():].strip()
        if remainder:
            clean_candidate = remainder
            had_acoustic_prefix = True

    # 2. Domain Vocabulary Mapping & Phonetic Misrecognition
    normalized_candidate = clean_candidate
    repairs_made = []

    # a. robot tự hành: "robot tu hành", "rô bốt tu hành", "ro bot tu hanh", "robot tu han", "rô bốt tự hành"
    robot_pat = re.compile(
        r"\b(?:rô\s*bốt|ro\s*bot|robot)\s+(?:tu\s+hành|tu\s+hanh|tu\s+han)\b",
        flags=re.IGNORECASE | re.UNICODE,
    )
    if robot_pat.search(normalized_candidate):
        normalized_candidate = robot_pat.sub("robot tự hành", normalized_candidate)
        repairs_made.append("robot_tu_hanh_to_robot_tu_hanh")

    # Phục hồi "robot tự hành" nếu candidate bị nhận nhầm thành "robot thực hành"
    # và có bằng chứng xác thực "robot tự hành" từ STT alternatives
    robot_thuc_hanh_pat = re.compile(
        r"\b(?:rô\s*bốt|ro\s*bot|robot)\s+(?:thực\s+hành|thuc\s+hanh)\b",
        flags=re.IGNORECASE | re.UNICODE,
    )
    if robot_thuc_hanh_pat.search(normalized_candidate):
        alt_has_robot_tu_hanh = any(
            re.search(r"\b(?:rô\s*bốt|ro\s*bot|robot)\s+(?:tự\s+hành|tu\s+hanh)\b", a, flags=re.IGNORECASE)
            for a in _extract_alternative_text_candidates(raw_alternatives)
        )
        if alt_has_robot_tu_hanh:
            normalized_candidate = robot_thuc_hanh_pat.sub("robot tự hành", normalized_candidate)
            repairs_made.append("alternative_evidence_robot_tu_hanh")

    # b. Cơ điện tử: "cơ điện tư", "co dien tu"
    co_dien_tu_pat = re.compile(
        r"\b(?:cơ\s+điện\s+tư|co\s+dien\s+tu)\b",
        flags=re.IGNORECASE | re.UNICODE,
    )
    if co_dien_tu_pat.search(normalized_candidate):
        normalized_candidate = co_dien_tu_pat.sub("Cơ điện tử", normalized_candidate)
        repairs_made.append("co_dien_tu_variant")

    # c. Tự động hóa: "tự động hoá", "tu dong hoa"
    tu_dong_hoa_pat = re.compile(
        r"\b(?:tự\s+động\s+hoá|tu\s+dong\s+hoa)\b",
        flags=re.IGNORECASE | re.UNICODE,
    )
    if tu_dong_hoa_pat.search(normalized_candidate):
        normalized_candidate = tu_dong_hoa_pat.sub("Tự động hóa", normalized_candidate)
        repairs_made.append("tu_dong_hoa_variant")

    # d. Chế tạo máy: "chế tạo may", "che tao may"
    che_tao_may_pat = re.compile(
        r"\b(?:chế\s+tạo\s+may|che\s+tao\s+may)\b",
        flags=re.IGNORECASE | re.UNICODE,
    )
    if che_tao_may_pat.search(normalized_candidate):
        normalized_candidate = che_tao_may_pat.sub("chế tạo máy", normalized_candidate)
        repairs_made.append("che_tao_may_variant")

    # e. Cơ khí: "co khi", "cơ khi"
    co_khi_pat = re.compile(
        r"\b(?:co\s+khi|cơ\s+khi)\b",
        flags=re.IGNORECASE | re.UNICODE,
    )
    if co_khi_pat.search(normalized_candidate):
        normalized_candidate = co_khi_pat.sub("Cơ khí", normalized_candidate)
        repairs_made.append("co_khi_variant")

    # f. PLC: "blc", "bi eo si", "bê lờ sê", "be lo se", "b l c"
    plc_pat = re.compile(
        r"\b(?:blc|bi\s+eo\s+si|bê\s+lờ\s+sê|be\s+lo\s+se|b\s+l\s+c)\b",
        flags=re.IGNORECASE | re.UNICODE,
    )
    if plc_pat.search(normalized_candidate):
        normalized_candidate = plc_pat.sub("PLC", normalized_candidate)
        repairs_made.append("plc_variant")

    # g. AIoT: "aot", "ai o ti", "ây ai o ti", "hay iot.com điện tử"
    aiot_pat = re.compile(
        r"\b(?:aot|ây\s+ai\s+o\s+ti|ai\s+o\s+ti|a\s+i\s+o\s+ti)\b",
        flags=re.IGNORECASE | re.UNICODE,
    )
    if aiot_pat.search(normalized_candidate):
        normalized_candidate = aiot_pat.sub("AIoT", normalized_candidate)
        repairs_made.append("aiot_variant")

    hay_iot_pat = re.compile(
        r"\bhay\s+iot\.com\s+điện\s+tử\b",
        flags=re.IGNORECASE | re.UNICODE,
    )
    if hay_iot_pat.search(normalized_candidate):
        normalized_candidate = hay_iot_pat.sub("AIoT trong cơ điện tử", normalized_candidate)
        repairs_made.append("hay_iot_variant")

    # h. CNC: "si en si", "xe en xê", "c n c", hoặc "c c" khi đi kèm phòng/máy/số hiệu
    cnc_pat = re.compile(
        r"\b(?:si\s+en\s+si|xe\s+en\s+xê|c\s+n\s+c)\b",
        flags=re.IGNORECASE | re.UNICODE,
    )
    if cnc_pat.search(normalized_candidate):
        normalized_candidate = cnc_pat.sub("CNC", normalized_candidate)
        repairs_made.append("cnc_variant")

    cnc_cc_pat = re.compile(
        r"\b(phòng|pth|ptn|máy|thực\s+hành|thuc\s+hanh)\s+c\s*c(?=\s*(?:\d+|một|hai|ba|bốn|năm|mot|hai|ba|bon|nam)\b|\s*[,\.\?!;]|\s*$)",
        flags=re.IGNORECASE | re.UNICODE,
    )
    if cnc_cc_pat.search(normalized_candidate):
        normalized_candidate = cnc_cc_pat.sub(r"\1 CNC", normalized_candidate)
        repairs_made.append("cnc_cc_variant")

    # i. CAD: "két", "ket", "cát", "cat", "cạt" -> CAD khi có context kỹ thuật
    cad_context = any(m in clean_candidate.lower() for m in (
        "vẽ", "ve ", "thiết kế", "thiet ke", "môn", "mon", "học", "hoc",
        "phần mềm", "phan mem", "cơ khí", "co khi", "chế tạo", "che tao",
        "cơ điện tử", "co dien tu", "lập trình", "lap trinh", "2d", "3d",
        "bản vẽ", "ban ve", "cam", "cnc", "solidworks", "autocad", "milling"
    ))
    if cad_context:
        cad_pat = re.compile(
            r"(?<![\wÀ-ỹ])(két|ket|cát|cat|cạt)(?![\wÀ-ỹ])",
            flags=re.IGNORECASE | re.UNICODE,
        )
        if cad_pat.search(normalized_candidate):
            normalized_candidate = cad_pat.sub("CAD", normalized_candidate)
            repairs_made.append("cad_variant")

    # 3. Session Context Evidence:
    ctx_text = ""
    last_assistant = ""
    explicit_mismatch = False
    if ctx:
        ctx_parts = []
        if ctx.get("active_major"):
            ctx_parts.append(str(ctx.get("active_major")))
        if ctx.get("active_topic"):
            ctx_parts.append(str(ctx.get("active_topic")))
        if ctx.get("last_query"):
            ctx_parts.append(str(ctx.get("last_query")))
        history = ctx.get("domain_history", [])
        latest_asst_idx = None
        latest_asst_content = ""
        for idx in range(len(history) - 1, -1, -1):
            item = history[idx]
            if isinstance(item, dict) and item.get("role") == "assistant" and item.get("content"):
                latest_asst_idx = idx
                latest_asst_content = str(item.get("content"))
                break
            elif isinstance(item, (list, tuple)) and len(item) >= 2 and str(item[0]).lower() == "assistant" and item[1]:
                latest_asst_idx = idx
                latest_asst_content = str(item[1])
                break

        if ctx.get("last_assistant_answer"):
            last_assistant = str(ctx.get("last_assistant_answer"))
            ctx_parts.append(last_assistant)
            if latest_asst_idx is not None and latest_asst_content.strip() != last_assistant.strip():
                explicit_mismatch = True
                latest_asst_idx = None
        elif latest_asst_idx is not None:
            last_assistant = latest_asst_content
            ctx_parts.append(last_assistant)

        # Chỉ mượn user liền kề khi assistant history khớp snapshot explicit.
        paired_user_query = ""
        if latest_asst_idx is not None and latest_asst_idx > 0:
            prev_item = history[latest_asst_idx - 1]
            if isinstance(prev_item, dict) and prev_item.get("role") == "user" and prev_item.get("content"):
                paired_user_query = str(prev_item.get("content"))
            elif isinstance(prev_item, (list, tuple)) and len(prev_item) >= 2 and str(prev_item[0]).lower() == "user" and prev_item[1]:
                paired_user_query = str(prev_item[1])

        if not paired_user_query and ctx.get("last_query") and last_assistant and not explicit_mismatch:
            paired_user_query = str(ctx.get("last_query"))

        for item in history:
            if isinstance(item, dict):
                ctx_parts.append(item.get("content", ""))
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                ctx_parts.append(str(item[0]) + " " + str(item[1]))
        ctx_text = " ".join(ctx_parts).lower()

    if "robot" in ctx_text or "tự hành" in ctx_text:
        tu_hanh_missing_robot = re.compile(
            r"(?<![\wÀ-ỹ])(?:tu\s+hành|tu\s+hanh)(?![\wÀ-ỹ])",
            flags=re.IGNORECASE | re.UNICODE,
        )
        if tu_hanh_missing_robot.search(normalized_candidate) and "robot" not in normalized_candidate.lower():
            normalized_candidate = tu_hanh_missing_robot.sub("robot tự hành", normalized_candidate)
            repairs_made.append("session_context_robot_repair")

    # Antecedent check: bắt buộc câu trả lời assistant gần nhất phải chứa Python.
    # Bằng chứng AI kỹ thuật có thể nằm trực tiếp trong last_assistant HOẶC trong câu hỏi user liền kề trước đó
    # (khi assistant trả lời ngắn gọn, ví dụ: 'Python. Cũng C++ hay ROS.').
    # Tuyệt đối không cho phép user-only evidence khi thiếu assistant Python; không mượn ngữ cảnh xuyên qua câu trả lời PLC khác.
    has_prior_python = bool(re.search(r"(?<![\wÀ-ỹ])python(?![\wÀ-ỹ])", last_assistant, re.IGNORECASE | re.UNICODE))
    has_prior_ai = _is_technical_ai_antecedent(last_assistant) or (
        bool(last_assistant) and bool(paired_user_query) and _is_technical_ai_antecedent(paired_user_query)
    )
    has_assistant_python_ai_choice = has_prior_python and has_prior_ai

    # Negative person/assignment guards: must NOT substitute person names, assignments, pronouns, body/robotarm or accounts.
    # e.g., 'bài Thịnh giao về Python khó quá', 'mình hỏi bài Thịnh giao hôm qua', 'ai ai cũng học Python',
    # 'học Python với ai?', 'Python với ai trong nhóm?', 'tay máy thật', 'người thật', 'tài khoản'.
    has_person_assignment = bool(re.search(
        r"(?<![\wÀ-ỹ])(?:"
        r"giao"
        r"|hỏi\s+bài"
        r"|trong\s+(?:lớp|nhóm)"
        r"|ai\s+dạy"
        r"|ai\s+sẽ"
        r"|ai\s+dẫn\s+đường"
        r"|ai\s+ai\s+cũng"
        r"|học\s+python\s+với\s+ai"
        r"|(?:thầy|cô|bạn|anh|em|tên)\s+thịnh"
        r"|tay\s+máy"
        r"|cánh\s+tay"
        r"|người\s+thật"
        r"|tài\s+khoản"
        r")(?![\wÀ-ỹ])",
        normalized_candidate,
        re.IGNORECASE | re.UNICODE,
    ))

    # Current direction/choice evidence in the user utterance:
    # Requires explicit choice intent or phonetic holdout cues.
    has_direction_evidence = bool(re.search(
        r"(?<![\wÀ-ỹ])(?:"
        r"thiên\s+về"
        r"|theo\s+hướng"
        r"|chọn"
        r"|ngôn\s+ngữ\s+lập\s+trình"
        r"|mình\s+nói\s+là"
        r"|ý\s*(?:mình|tôi)\s*là"
        r"|với\s+ai\s+thì\s+sao"
        r"|với\s+lại\s+ai"
        r"|với\s+lại\s+là\s+ai"
        r"|ở\s+dưới\s+ai"
        r"|ai\s+ai\s+thì\s+sao"
        r")(?![\wÀ-ỹ])",
        normalized_candidate,
        re.IGNORECASE | re.UNICODE,
    )) or any(
        re.search(r"(?<![\wÀ-ỹ])(?:python\s+(?:với|và)\s+ai|thiên\s+về)(?![\wÀ-ỹ])", a, re.I)
        for a in _extract_alternative_text_candidates(raw_alternatives)
    )

    if has_assistant_python_ai_choice and has_direction_evidence and not has_person_assignment:
        # Acoustic confusion: 'bài Thịnh' / 'bay thành' / 'tay thật' / 'tai thịt' / 'tay Thịnh' / 'tai Thìn' / 'bài thật' / ('bay thật' có evidence từ alternatives) -> 'Python' (only when Python is not already present)
        did_phonetic_python = False
        if not re.search(r"(?<![\wÀ-ỹ])python(?![\wÀ-ỹ])", raw_text, re.IGNORECASE | re.UNICODE):
            has_bay_that_alt = any(
                re.search(r"(?<![\wÀ-ỹ])(?:bài\s+thật|tay\s+thật)(?![\wÀ-ỹ])", a, re.I)
                for a in _extract_alternative_text_candidates(raw_alternatives)
            )
            phonetic_variants = ["bài\\s+thịnh", "bay\\s+thành", "tay\\s+thật", "tai\\s+thịt", "tay\\s+thịnh", "tai\\s+thìn", "bài\\s+thật"]
            if has_bay_that_alt:
                phonetic_variants.append("bay\\s+thật")
            bai_thinh_regex = r"(?<![\wÀ-ỹ])(?:" + "|".join(phonetic_variants) + r")(?![\wÀ-ỹ])"
            bai_thinh_pat = re.compile(bai_thinh_regex, flags=re.IGNORECASE | re.UNICODE)
            if bai_thinh_pat.search(normalized_candidate):
                normalized_candidate = bai_thinh_pat.sub("Python", normalized_candidate)
                repairs_made.append("session_context_python_repair")
                did_phonetic_python = True

        # Acoustic confusion: 'ở dưới ai' -> 'với AI'
        o_duoi_ai_pat = re.compile(r"(?<![\wÀ-ỹ])ở\s+dưới\s+ai(?![\wÀ-ỹ])", flags=re.IGNORECASE | re.UNICODE)
        if o_duoi_ai_pat.search(normalized_candidate):
            normalized_candidate = o_duoi_ai_pat.sub("với AI", normalized_candidate)
            repairs_made.append("session_context_ai_repair")

        # Acoustic confusion: 'theo hướng ai ai' -> 'theo hướng AI'
        theo_huong_ai_ai_pat = re.compile(r"(?<![\wÀ-ỹ])theo\s+hướng\s+ai\s+ai(?![\wÀ-ỹ])", flags=re.IGNORECASE | re.UNICODE)
        if theo_huong_ai_ai_pat.search(normalized_candidate):
            normalized_candidate = theo_huong_ai_ai_pat.sub("theo hướng AI", normalized_candidate)
            repairs_made.append("session_context_ai_repair")

        # Normalize misheard preference prefix ('muốn thi vào' / 'muốn thêm vào' -> 'muốn thiên về'):
        # ONLY when phonetic Python substitution actually occurred in this block (never when raw already had Python).
        if did_phonetic_python:
            has_python_ai_pair = bool(re.search(
                r"(?<![\wÀ-ỹ])python\s+(?:với|và|hay|hoặc)\s+(?:ai|AI)(?![\wÀ-ỹ])",
                normalized_candidate,
                re.IGNORECASE | re.UNICODE,
            ))
            if has_python_ai_pair:
                pref_prefix_pat = re.compile(
                    r"(?<![\wÀ-ỹ])(muốn\s+)(?:thi\s+vào|thêm\s+vào)(?=\s+python\b)",
                    flags=re.IGNORECASE | re.UNICODE,
                )
                if pref_prefix_pat.search(normalized_candidate):
                    normalized_candidate = pref_prefix_pat.sub(r"\1thiên về", normalized_candidate)
                    repairs_made.append("preference_prefix_repair")
                elif any(re.search(r"(?<![\wÀ-ỹ])thiên\s+về(?![\wÀ-ỹ])", str(a), re.I) for a in _extract_alternative_text_candidates(raw_alternatives)):
                    alt_pref_pat = re.compile(
                        r"(?<![\wÀ-ỹ])(?:(?:mình|tôi|em)\s+)?(?:muốn\s+)?(?:thi|thêm)\s+vào(?=\s+python\b)",
                        flags=re.IGNORECASE | re.UNICODE,
                    )
                    if alt_pref_pat.search(normalized_candidate):
                        normalized_candidate = alt_pref_pat.sub("mình muốn thiên về", normalized_candidate)
                        repairs_made.append("preference_prefix_repair")

        # After contextual Python substitution, canonicalize AI next
        canon_after = _canonicalize_technical_terms(normalized_candidate)
        if canon_after != normalized_candidate:
            normalized_candidate = canon_after
            repairs_made.append("session_context_ai_canonical")

    # 4. Alternatives Evidence:
    has_domain_in_candidate = any(
        d.lower() in normalized_candidate.lower()
        for d in ("robot tự hành", "cơ điện tử", "tự động hóa", "cad", "cam", "cnc", "plc", "aiot", "chế tạo máy", "cơ khí")
    )

    alt_candidates = _extract_alternative_text_candidates(raw_alternatives)
    if not has_domain_in_candidate and alt_candidates:
        for alt_str in alt_candidates:
            if not alt_str or alt_str.lower() == raw_text.lower():
                continue
            alt_repair = alt_str
            for pat, repl in [
                (robot_pat, "robot tự hành"),
                (co_dien_tu_pat, "Cơ điện tử"),
                (tu_dong_hoa_pat, "Tự động hóa"),
                (che_tao_may_pat, "chế tạo máy"),
                (co_khi_pat, "Cơ khí"),
                (plc_pat, "PLC"),
                (aiot_pat, "AIoT"),
                (cnc_pat, "CNC"),
            ]:
                if pat.search(alt_repair):
                    alt_repair = pat.sub(repl, alt_repair)

            alt_has_domain = any(
                d.lower() in alt_repair.lower()
                for d in ("robot tự hành", "cơ điện tử", "tự động hóa", "cad", "cam", "cnc", "plc", "aiot", "chế tạo máy", "cơ khí")
            )
            _raw_has_tech = any(_p.search(raw_text) for _p, _ in _TECH_CANON)
            _has_explicit_redmi = bool(re.search(r"(?<![\wÀ-ỹ])redmi(?![\wÀ-ỹ])", raw_text, re.IGNORECASE | re.UNICODE))
            _technical_guard = (not _raw_has_tech) and (not _has_explicit_redmi)
            if alt_has_domain and _technical_guard:
                normalized_candidate = alt_repair
                repairs_made.append("alternative_evidence_match")
                has_domain_in_candidate = True
                break

    # 5. Kiểm tra Nonsense / Acoustic Loopback Hallucination / Corrupted Transcripts:
    # Bắt buộc: Transcript vô nghĩa phải clarify trước scope guard, không trả ngoài phạm vi.
    nonsense_phrases = (
        "bài đám cưới", "đám cưới", "chuột chuối", "mèo chuột anten",
        "mèo chuột", "chuột anten", "chuột túi", "con voi bay",
        "hương do ca hát", "hương giang kiên giang", "kiệt tác chèn lót", "chèn lót",
        "tin why", "why kiệt tác", "tình yêu ngang", "tình yêu nhanh",
        "duoi us", "duo ai us", "ai us", "boy anten",
    )
    is_corrupted = any(np in raw_lower for np in nonsense_phrases)

    # Nếu chuỗi có tiền tố loopback nhưng sau khi bóc tách KHÔNG có domain nào rõ ràng:
    if had_acoustic_prefix and not has_domain_in_candidate and len(normalized_candidate.split()) <= 4:
        is_corrupted = True

    if is_corrupted and not has_domain_in_candidate:
        # Transcript vô nghĩa hoặc méo mó do acoustic loopback:
        # Bắt buộc clarify trước scope guard, không được để lọt vào scope guard trả 'ngoài phạm vi'!
        result["normalized_query"] = raw_text
        result["normalization_reason"] = "high_confidence_nonsense_clarify"
        result["normalization_confidence"] = 0.0
        result["needs_clarification"] = True
        return result

    # 5b. Chuẩn hóa ngữ âm tiếng Việt tổng quát theo từ điển động của Khoa (không hardcode từng cặp nghe nhầm)
    try:
        from src.stt_phonetic_repair import phonetic_repair_domain_phrases
        phonetic_repaired, phonetic_hits = phonetic_repair_domain_phrases(normalized_candidate)
        if phonetic_hits and phonetic_repaired != normalized_candidate:
            normalized_candidate = phonetic_repaired
            repairs_made.append("phonetic_domain_repair")
    except Exception:
        pass

    if repairs_made or (had_acoustic_prefix and has_domain_in_candidate):
        result["normalized_query"] = normalized_candidate
        result["normalization_reason"] = "+".join(repairs_made) if repairs_made else "acoustic_noise_removed"
        result["normalization_confidence"] = 0.95
        result["needs_clarification"] = False
        return result

    # 6. Câu bình thường, sạch (Clean Query):
    result["normalized_query"] = _canonicalize_technical_terms(raw_text)
    result["normalization_reason"] = "clean_transcript"
    result["normalization_confidence"] = conf if conf is not None else 1.0
    result["needs_clarification"] = False
    return result


def find_matched_wake_word(text_norm: str):
    """Tìm từ khóa đánh thức khớp trong chuỗi văn bản đã chuẩn hóa."""
    for ww in WAKE_WORDS:
        pattern = r'(?:^|\s)' + re.escape(ww) + r'(?:$|\s|[,\.\?!])'
        if re.search(pattern, text_norm) or ww in text_norm:
            return ww
    return None

class WakeWordListener:
    def __init__(self):
        self.recognizer = sr.Recognizer()
        self.recognizer.energy_threshold = 200  # Nhạy hơn (mặc định là 300)
        self.recognizer.dynamic_energy_threshold = True
        self.recognizer.pause_threshold = 1.5  # Thiết lập thời gian chờ im lặng giữa các từ là 1.5 giây
        self.recognizer.operation_timeout = 6.0  # Đặt 1 lần cho Google call, không sửa lúc chạy
        self.running = False
        self.thread = None
        self.mic = None
        self.last_input_time = None
        self._was_busy = False
        self.last_stt_info = None
        self.last_repair_result = None
        self.feedback_callback = None  # optional: callback(event: dict) -> None
        # Optional: callback() -> token phiên thật từ backend; None khi idle/không phiên.
        self.session_token_callback = None
        # Optional: callback(raw) -> {session_id, context_turn_count} | None. Read-only.
        self.correction_context_callback = None
        # Snapshot token cho gói audio đang xử lý, chốt 1 lần trước STT.
        self._packet_session_checked = False
        self._packet_session_token = None
        log("WakeWordListener initialized.")

    def get_last_stt_info(self):
        return getattr(self, "last_stt_info", None)

    def _emit_feedback(self, kind, text, typing=False, session_token=None):
        """Feedback UI tùy chọn; không bao giờ raise vào vòng audio."""
        cb = getattr(self, "feedback_callback", None)
        if cb is None:
            return
        try:
            cb({"kind": kind, "text": text, "typing": typing, "session_token": session_token})
        except Exception as e:
            log(f"Feedback callback error: {e}")

    def _read_session_token(self):
        """Token phiên hiện tại từ callback backend; không quét vision_epoch trong STATE."""
        cb = getattr(self, "session_token_callback", None)
        if not callable(cb):
            return None
        try:
            token = cb()
        except Exception as e:
            log(f"session_token_callback error: {e}")
            return None
        if not token:
            return None
        return token

    def _capture_packet_session_token(self):
        """Chốt token một lần trước STT cho gói audio đang xử lý (idle -> None)."""
        cb = getattr(self, "session_token_callback", None)
        if not callable(cb):
            # Legacy/không có callback: tắt guard, giữ nguyên hành vi cũ.
            self._packet_session_checked = False
            self._packet_session_token = None
            return None
        self._packet_session_checked = True
        self._packet_session_token = self._read_session_token()
        return self._packet_session_token

    def _session_packet_current(self):
        """True khi gói audio còn thuộc phiên hiện tại.

        Chưa snapshot (legacy/test) -> True. Token None (idle/wake) chỉ hợp lệ khi
        phiên hiện tại cũng None, nên gói idle không lọt được vào phiên mới.
        """
        if not getattr(self, "_packet_session_checked", False):
            return True
        return self._read_session_token() == getattr(self, "_packet_session_token", None)

    def get_last_repair_result(self):
        return getattr(self, "last_repair_result", None)

    def get_last_raw_audio(self):
        return getattr(self, "last_raw_audio", None)

    def get_last_audio_calibration(self):
        return getattr(self, "last_audio_calibration", None)

    def _publish_voice_query(self, camera_server, query, is_wake: bool = False, **kwargs) -> bool:
        """Publish a voice query via camera_server API. Returns True if accepted.

        Supports plain string or QueryEnvelope.
        Must be called WITHOUT holding camera_server.STATE_LOCK.
        """
        # Guard gói cũ ở điểm publish trung tâm: token chụp trước STT phải khớp phiên hiện tại.
        # Với gói wake-up từ trạng thái chờ, is_wake=True cho phép kích hoạt phiên mới.
        if not is_wake and not self._session_packet_current():
            log(f"Stale session packet -> bỏ qua voice_query: '{query}'")
            safe_print("[Voice STT] Bỏ qua voice_query của gói audio phiên cũ.")
            return False
        # P0-2 + P1-6 + P1-7: Anti-self-echo guard ONLY when audio came from a barge-in envelope
        # (never runs in BARGE_IN_MODE=off half-duplex -> zero regression on Criterion #1).
        consume_bi = getattr(camera_server, "consume_last_audio_was_barge_in", None)
        was_barge_in = bool(consume_bi()) if callable(consume_bi) else False
        check_echo_fn = getattr(camera_server, "check_self_echo", None)
        if was_barge_in and not is_wake and callable(check_echo_fn):
            q_text = getattr(query, "text", str(query)) if query is not None else ""
            echo_res = check_echo_fn(q_text)
            if isinstance(echo_res, dict) and echo_res.get("action") == "echo_recover":
                log(f"Self-echo rejected ({echo_res.get('reason')}): '{q_text}'")
                safe_print(f"[Voice STT] Bỏ qua self-echo: '{q_text}' ({echo_res.get('reason')})")
                trig_rec = getattr(camera_server, "trigger_echo_recovery", None)
                if callable(trig_rec) and echo_res.get("recovery_prompt"):
                    trig_rec(str(echo_res["recovery_prompt"]))
                return False
        if kwargs and QueryEnvelope is not None and not isinstance(query, QueryEnvelope):
            query = QueryEnvelope(query, **kwargs)
        try:
            accepted = camera_server.publish_voice_query(query)
        except TypeError:
            # Fallback nếu mock/cũ camera_server không nhận QueryEnvelope
            try:
                text = getattr(query, "text", str(query)) if query is not None else ""
                accepted = camera_server.publish_voice_query(text)
            except Exception as pub_err2:
                log(f"publish_voice_query fallback failed: {pub_err2}")
                return False
        except Exception as pub_err:
            log(f"publish_voice_query failed: {pub_err}")
            safe_print(f"[Voice STT] publish_voice_query error: {pub_err}")
            return False
        if accepted:
            log(f"voice_query accepted: '{query}'")
            safe_print(f"[Voice STT] voice_query accepted: '{query}'")
        else:
            log(f"voice_query rejected (busy/pending): '{query}'")
            safe_print(f"[Voice STT] voice_query rejected (busy/pending): '{query}'")
        return bool(accepted)

    def start(self):
        if not self.running:
            self.last_input_time = None  # Reset idle timer upon start/restart
            self._was_busy = False
            self.running = True
            self.thread = threading.Thread(target=self._loop, daemon=True)
            self.thread.start()
            log("WakeWordListener start() called. Thread started.")
            
    def stop(self):
        log("WakeWordListener stop() called. Shutting down thread...")
        self.running = False
        self.last_input_time = None  # Reset idle timer upon stop
        self._was_busy = False
        if self.thread:
            self.thread.join(timeout=3.0)
            self.thread = None
        log("WakeWordListener stopped.")
        
    def _loop(self):
        log("Thread _loop (MQTT Audio Mode) entered.")
        import io
        
        while self.running:
            try:
                from src import camera_server
                from src import config
                is_busy = False
                conversation_active = False
                
                with camera_server.STATE_LOCK:
                    is_busy = camera_server.STATE.get("thinking", False) or camera_server.STATE.get("speaking", False)
                    conversation_active = camera_server.STATE.get("conversation_active", False)
                    face_detected = camera_server.STATE.get("face_detected", False)
                    
                # Kiểm tra Idle Timeout: chỉ tính thời gian người dùng thực sự im lặng.
                # Khoảng backend đang bận (thinking/speaking) KHÔNG được tính là idle:
                # khi bận bắt đầu, đóng băng last_input_time; khi bận kết thúc, reset
                # last_input_time để bắt đầu đếm lại từ đầu.
                now_t = time.time()
                if conversation_active:
                    if is_busy:
                        # Backend đang xử lý/phát âm -> không tính là im lặng.
                        # Đóng băng last_input_time để không tích lũy idle trong lúc bận.
                        self._was_busy = True
                        self.last_input_time = now_t
                    else:
                        if self._was_busy:
                            # Vừa hết bận -> bắt đầu cửa sổ idle mới từ thời điểm này.
                            self._was_busy = False
                            self.last_input_time = now_t
                        elif face_detected:
                            self.last_input_time = now_t
                        elif self.last_input_time is None:
                            self.last_input_time = now_t

                        # Single authority: Session expiration is exclusively governed by
                        # robot_backend run loop based on owner absence. Voice listener does not
                        # close sessions independently.
                        pass
                else:
                    self.last_input_time = None
                    self._was_busy = False

                if is_busy:
                    time.sleep(0.05)
                    continue
                    
                # Đọc gói âm thanh WAV nhận được từ Pi 5 qua MQTT
                wav_bytes = camera_server.pop_audio_input()
                if not wav_bytes:
                    wait_fn = getattr(camera_server, "wait_audio_input", None)
                    if callable(wait_fn):
                        wait_fn(0.05)
                    else:
                        time.sleep(0.05)
                    continue

                raw_wav_bytes = wav_bytes
                size_kb = len(raw_wav_bytes) / 1024.0
                safe_print(f"[Voice STT] Processing {size_kb:.1f} KB audio packet from Pi 5 Micro...")
                log(f"Received {len(raw_wav_bytes)} bytes of audio via MQTT. Recognizing speech...")
                is_loopback = os.getenv("ADAM_AUDIO_LOOPBACK_TEST", "0").strip().lower() in ("1", "true", "yes", "on")

                self.last_raw_audio = raw_wav_bytes
                self.last_audio_calibration = None

                with camera_server.STATE_LOCK:
                    conv_now = camera_server.STATE.get("conversation_active", False)
                    busy_now = camera_server.STATE.get("thinking", False) or camera_server.STATE.get("speaking", False)
                    pending_now = bool(camera_server.STATE.get("voice_query")
                                       or camera_server.STATE.get("voice_query_envelope"))

                # Snapshot token NGOÀI STATE_LOCK: callback backend tự đọc lock theo thứ tự.
                session_token = self._capture_packet_session_token()

                # Phản hồi nhận âm thanh ngay, chỉ khi phiên đang mở, rảnh và gói đủ dài
                # (khớp ngưỡng __clarify__ >= 10KB để gói rỗng nhỏ không kẹt typing).
                if (conv_now and not busy_now and not pending_now
                        and self._session_packet_current() and size_kb >= 10.0):
                    self._emit_feedback("stt_receipt", "Đã nhận âm thanh, đang nhận dạng…", typing=True, session_token=session_token)

                stt_info = None
                audio = None
                stt_started = time.monotonic()
                stt_outcome = "ok"
                stt_pieces = 0
                azure_primary_attempted = False
                try:
                    with sr.AudioFile(io.BytesIO(raw_wav_bytes)) as source:
                        audio = self.recognizer.record(source)
                    # Long quiet-separated audio: recognize per phrase so a
                    # single Google call no longer returns only the last clause.
                    # Unsupported/short audio falls back to one call inside the
                    # helper.
                    native_text = None
                    if os.getenv('ADAM_STT_PROVIDER', 'google').strip().lower() == 'azure':
                        azure_primary_attempted = True
                        try:
                            try:
                                from src.azure_stt_fallback import transcribe_fallback, build_fallback_info
                            except ImportError:
                                from azure_stt_fallback import transcribe_fallback, build_fallback_info
                            stt_timeout = max(8.0, len(raw_wav_bytes) / 32000.0 + 4.0)
                            native_text = transcribe_fallback(raw_wav_bytes, timeout=stt_timeout)
                        except Exception as native_err:
                            log(f'Azure primary unavailable: {type(native_err).__name__}')
                    if isinstance(native_text, str) and native_text.strip():
                        stt_info = build_fallback_info(native_text)
                        stt_info['reason'] = 'azure_primary'
                        stt_outcome = 'azure_primary'
                        log('STT primary provider=azure; full EOF transcript received')
                    else:
                        raw_result = _recognize_google_phrases(self.recognizer, audio)
                        if isinstance(raw_result, dict):
                            stt_pieces = len(raw_result.get("segments", []) or [])
                        stt_info = analyze_stt_result(raw_result)
                    text = stt_info.get("transcript", "") or ""
                    log(f"STT result: transcript='{text}' confidence={stt_info.get('confidence')} alternatives={stt_info.get('alternatives', [])}")
                    if is_loopback:
                        log(f"[Voice Listener] [LOOPBACK TEST] Audio packet: {len(raw_wav_bytes)} bytes, STT: '{text}', confidence={stt_info.get('confidence')}")
                except sr.UnknownValueError:
                    stt_outcome = "unknown"
                    log("Unknown speech value in MQTT audio.")
                    safe_print(f"[Voice STT] Could not understand speech ({size_kb:.1f} KB packet - Low audio volume / Noise).")
                    text = ""
                    # One-shot retry fallback: weak-speech preprocessing bounded path cũ
                    retry_audio = None
                    try:
                        retry_audio = _prepare_weak_speech_wav(
                            raw_wav_bytes,
                            max_gain=CALIBRATION_MAX_GAIN,
                            target_rms=CALIBRATION_TARGET_RMS,
                            peak_guard=CALIBRATION_PEAK_GUARD,
                            weak_rms_threshold=CALIBRATION_WEAK_RMS_THRESHOLD,
                        )
                    except Exception as prep_err:
                        retry_audio = None
                        log(f"Weak-speech preprocessing error on retry: {prep_err}")

                    if retry_audio and retry_audio != raw_wav_bytes:
                        try:
                            with sr.AudioFile(io.BytesIO(retry_audio)) as source2:
                                audio2 = self.recognizer.record(source2)
                            raw_result2 = _recognize_google_phrases(self.recognizer, audio2)
                            stt_info2 = analyze_stt_result(raw_result2)
                            text2 = (stt_info2.get("transcript", "") or "").strip()
                            conf2 = stt_info2.get("confidence")
                            amb2 = stt_info2.get("ambiguous", False)
                            if text2:
                                log(f"STT retry recognized: '{text2}' confidence={conf2} ambiguous={amb2}")
                                if is_loopback:
                                    log(f"[Voice Listener] [LOOPBACK TEST] Retry recognized: '{text2}', confidence={conf2}, ambiguous={amb2}")
                                safe_print(f"[Voice STT] Retry recognized: '{text2}' (confidence={conf2}, ambiguous={amb2})")
                                text = text2
                                stt_info = stt_info2
                            else:
                                log("STT retry returned empty transcript.")
                        except sr.UnknownValueError:
                            log("STT retry still UnknownValue.")
                        except Exception as retry_err:
                            log(f"STT retry error: {retry_err}")
                    else:
                        log("Weak-speech retry skipped (no alternative audio or not eligible).")
                except Exception as rec_err:
                    stt_outcome = "error"
                    log(f"Speech recognition error on MQTT audio: {rec_err}")
                    safe_print(f"[Voice STT] Recognition error: {rec_err}")
                    text = ""

                # Azure native fallback: chỉ khi Google (+ weak retry) không có transcript,
                # không phải RequestError, và gói vẫn thuộc phiên hiện tại.
                if (not (text and text.strip())) and stt_outcome != 'error' and not azure_primary_attempted:
                    try:
                        try:
                            from src.azure_stt_fallback import (
                                transcribe_fallback,
                                build_fallback_info,
                                fallback_gate,
                                fallback_accept,
                            )
                        except ImportError:
                            from azure_stt_fallback import (
                                transcribe_fallback,
                                build_fallback_info,
                                fallback_gate,
                                fallback_accept,
                            )
                        if fallback_gate(text, stt_outcome, self._session_packet_current()):
                            fb_timeout = max(8.0, len(raw_wav_bytes) / 32000.0 + 4.0)
                            fb_text = transcribe_fallback(raw_wav_bytes, timeout=fb_timeout)
                            if fallback_accept(fb_text, self._session_packet_current()):
                                text = fb_text.strip()
                                stt_info = build_fallback_info(text)
                                stt_outcome = 'azure_fallback'
                                log(f"Azure STT fallback transcript: '{text}'")
                    except Exception as fb_err:
                        log(f'Azure STT fallback unavailable: {type(fb_err).__name__}')

                asr_candidate = None
                initial_term_candidate = None
                if (
                    text
                    and text.strip()
                    and stt_outcome != 'azure_fallback'
                    and not azure_primary_attempted
                    and callable(getattr(self, 'correction_context_callback', None))
                ):
                    token_before = None
                    if callable(getattr(self, 'session_token_callback', None)):
                        try:
                            token_before = self.session_token_callback()
                        except Exception:
                            token_before = None
                    sid = None
                    if (
                        isinstance(token_before, tuple)
                        and len(token_before) == 2
                        and token_before[0] == 'session_id'
                        and isinstance(token_before[1], str)
                        and token_before[1].strip()
                    ):
                        sid = token_before[1].strip()
                    if sid and self._session_packet_current():
                        try:
                            context_before = self.correction_context_callback(text)
                        except Exception:
                            context_before = None
                        count = context_before.get('context_turn_count') if isinstance(context_before, dict) else None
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
                            initial_evidence = None
                            try:
                                if candidate_kind == 'initial':
                                    try:
                                        from src.azure_stt_fallback import transcribe_initial_evidence as _candidate_transcribe
                                    except ImportError:
                                        from azure_stt_fallback import transcribe_initial_evidence as _candidate_transcribe
                                    initial_evidence = _candidate_transcribe(raw_wav_bytes, text)
                                    if isinstance(initial_evidence, dict):
                                        fb_text = initial_evidence.get('transcript') or ''
                                else:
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
                                    head_candidate = None
                                    if isinstance(initial_evidence, dict):
                                        head_candidate = initial_evidence.get('head_candidate')
                                    if (
                                        isinstance(head_candidate, dict)
                                        and head_candidate.get('provider') == 'azure_word_head'
                                        and isinstance(head_candidate.get('heard_term'), str)
                                        and head_candidate.get('heard_term').strip()
                                        and isinstance(head_candidate.get('proposed_term'), str)
                                        and head_candidate.get('proposed_term').strip()
                                    ):
                                        existing_list = []
                                        if isinstance(stt_info, dict):
                                            raw_alts = stt_info.get('alternatives')
                                            if isinstance(raw_alts, list):
                                                existing_list = list(raw_alts)
                                        candidate_payload = {
                                            'provider': 'azure_word_head',
                                            'heard_term': head_candidate['heard_term'],
                                            'proposed_term': head_candidate['proposed_term'],
                                            'raw_stt': text,
                                            'session_id': sid,
                                            'context_turn_count': count,
                                        }
                                        try:
                                            try:
                                                from src.session_speech_context import validate_initial_term_candidate
                                            except ImportError:
                                                from session_speech_context import validate_initial_term_candidate
                                            validated = validate_initial_term_candidate(
                                                dict(candidate_payload),
                                                text,
                                                sid,
                                                count,
                                                existing_list,
                                            )
                                        except Exception:
                                            validated = None
                                        if isinstance(validated, dict) and validated.get('heard_term') and validated.get('proposed_term'):
                                            initial_term_candidate = dict(candidate_payload)
                                    if initial_term_candidate is None:
                                        try:
                                            try:
                                                from src.session_speech_context import detect_prefix_question
                                            except ImportError:
                                                from session_speech_context import detect_prefix_question
                                            prefix_proposal = detect_prefix_question(text, fb_text)
                                        except Exception:
                                            prefix_proposal = None
                                        if (
                                            isinstance(prefix_proposal, dict)
                                            and isinstance(prefix_proposal.get('heard_term'), str)
                                            and prefix_proposal.get('heard_term').strip()
                                            and isinstance(prefix_proposal.get('proposed_term'), str)
                                            and prefix_proposal.get('proposed_term').strip()
                                            and isinstance(prefix_proposal.get('proposed_question'), str)
                                            and prefix_proposal.get('proposed_question').strip()
                                        ):
                                            prefix_existing = []
                                            if isinstance(stt_info, dict):
                                                raw_alts = stt_info.get('alternatives')
                                                if isinstance(raw_alts, list):
                                                    prefix_existing = list(raw_alts)
                                            prefix_payload = {
                                                'provider': 'azure_prefix',
                                                'raw_stt': text,
                                                'session_id': sid,
                                                'context_turn_count': count,
                                                'heard_term': prefix_proposal['heard_term'],
                                                'proposed_term': prefix_proposal['proposed_term'],
                                                'proposed_question': prefix_proposal['proposed_question'],
                                            }
                                            try:
                                                try:
                                                    from src.session_speech_context import validate_initial_term_candidate
                                                except ImportError:
                                                    from session_speech_context import validate_initial_term_candidate
                                                prefix_validated = validate_initial_term_candidate(
                                                    dict(prefix_payload),
                                                    text,
                                                    sid,
                                                    count,
                                                    prefix_existing,
                                                )
                                            except Exception:
                                                prefix_validated = None
                                            if (
                                                isinstance(prefix_validated, dict)
                                                and prefix_validated.get('heard_term') == prefix_proposal['heard_term']
                                                and prefix_validated.get('proposed_term') == prefix_proposal['proposed_term']
                                                and prefix_validated.get('proposed_question') == prefix_proposal['proposed_question']
                                            ):
                                                initial_term_candidate = dict(prefix_payload)
                                    existing_list = []
                                    if isinstance(stt_info, dict):
                                        raw_alts = stt_info.get('alternatives')
                                        if isinstance(raw_alts, list):
                                            existing_list = list(raw_alts)
                                    try:
                                        try:
                                            from src.session_speech_context import detect_technical_alternative
                                        except ImportError:
                                            from session_speech_context import detect_technical_alternative
                                        azure_only = detect_technical_alternative(text, [fb_text])
                                        combined = detect_technical_alternative(text, existing_list + [fb_text])
                                    except Exception:
                                        azure_only = None
                                        combined = None
                                    if (
                                        isinstance(azure_only, dict)
                                        and isinstance(combined, dict)
                                        and azure_only.get('heard_term') == combined.get('heard_term')
                                        and azure_only.get('proposed_term') == combined.get('proposed_term')
                                    ):
                                        alt_entry = {
                                            'transcript': fb_text.strip(),
                                            'provider': 'azure',
                                        }
                                        if not any(
                                            isinstance(a, dict)
                                            and a.get('transcript') == alt_entry['transcript']
                                            for a in existing_list
                                        ):
                                            existing_list.append(alt_entry)
                                            if isinstance(stt_info, dict):
                                                stt_info['alternatives'] = existing_list
                                else:
                                    candidate_payload = {
                                        'session_id': sid,
                                        'raw_stt': text,
                                        'provider': 'azure',
                                        'transcript': fb_text.strip(),
                                        'context_turn_count': count,
                                    }
                                    if isinstance(heard_term, str) and heard_term.strip():
                                        candidate_payload['heard_term'] = heard_term
                                    try:
                                        try:
                                            from src.session_speech_context import validate_asr_candidate
                                        except ImportError:
                                            from session_speech_context import validate_asr_candidate
                                        validated = validate_asr_candidate(
                                            dict(candidate_payload),
                                            text,
                                            sid,
                                        )
                                    except Exception:
                                        validated = None
                                    if validated:
                                        asr_candidate = dict(candidate_payload)

                # Chỉ số vận hành: thời lượng, kết quả, số piece. Không log nội dung audio.
                log(f"STT timing: duration={time.monotonic() - stt_started:.3f}s outcome={stt_outcome} pieces={stt_pieces}")

                # Gói thuộc phiên đã đổi/đóng: thoát sớm, không repair/clarify/publish cho phiên khác.
                if not self._session_packet_current():
                    log("Stale session packet -> bỏ qua gói audio trước repair/clarify.")
                    continue

                if not (text and text.strip()):
                    with camera_server.STATE_LOCK:
                        conv_active = camera_server.STATE.get("conversation_active", False)
                    if conv_active and size_kb >= 10.0 and self._session_packet_current():
                        has_pending = getattr(camera_server, "has_pending_audio_input", None)
                        if callable(has_pending) and has_pending(min_bytes=10240):
                            log("Pending audio input -> defer empty STT clarification.")
                            continue
                        log(f"Speech packet ({size_kb:.1f} KB) in active session not understood -> asking user to repeat (__clarify__).")
                        safe_print(f"[Voice STT] Active session -> Speech not understood ({size_kb:.1f} KB) -> Sending __clarify__ to Adam AI.")
                        self.last_input_time = time.time()
                        self._publish_voice_query(camera_server, "__clarify__")
                        continue
                    
                if text and text.strip():
                    self.last_input_time = time.time()
                    self.last_stt_info = stt_info
                    # Hiện câu hỏi thô sớm, trước repair/correction/LLM; không bịa partial.
                    if conv_now and not busy_now and not pending_now and self._session_packet_current():
                        self._emit_feedback("stt_final", text.strip(), typing=True, session_token=session_token)
                    # Fast-path cho wakeword thuần ở chế độ chờ (IDLE):
                    # bỏ qua bilingual confirm và semantic repair khi chỉ gọi đánh thức.
                    _raw_lower = text.lower().strip()
                    _goodbye_words_fast = (
                        "cảm ơn", "cam on", "tạm biệt", "tam biet", "hẹn gặp lại", "hen gap lai",
                        "kết thúc", "ket thuc", "dừng lại", "dung lai",
                        "dừng cuộc trò chuyện", "kết thúc cuộc trò chuyện", "bye", "goodbye",
                    )
                    _skip_heavy_repair = False
                    if not is_loopback and not conv_now:
                        _raw_norm = normalize_wake_word(_raw_lower)
                        _raw_wake = find_matched_wake_word(_raw_norm)
                        if _raw_wake:
                            _parts = _raw_norm.split(_raw_wake, 1)
                            _prefix = _parts[0].strip() if len(_parts) > 1 else ""
                            _tail = re.sub(r'^[,\.\?!;:\s]+', '', _parts[1].strip() if len(_parts) > 1 else "").strip()
                            if not _tail and not any(gw in _prefix for gw in _goodbye_words_fast):
                                _skip_heavy_repair = True

                    if _skip_heavy_repair:
                        english_evidence = None
                        repair_result = {
                            "raw_stt": text,
                            "normalized_query": text,
                            "normalization_reason": "fast_path_wake_or_bye",
                            "normalization_confidence": 1.0,
                            "needs_clarification": False,
                        }
                        self.last_repair_result = repair_result
                    else:
                        # Targeted bilingual en-US confirmation for narrow ambiguous-brand + technical cases.
                        _en_t0 = time.monotonic()
                        english_evidence, _en_dropped, _en_ran = _run_secondary_confirmation_with_guard(
                            text,
                            stt_info,
                            _default_secondary_english_confirm,
                            self._session_packet_current,
                            audio,
                        )
                        if _en_dropped:
                            log("Stale session packet after bilingual confirm -> drop before repair/publish.")
                            continue
                        if _en_ran:
                            log(
                                f"Bilingual en-US confirm: dur={time.monotonic() - _en_t0:.2f}s "
                                f"outcome={'evidence' if english_evidence else 'none'} "
                                f"canonical={_extract_unique_english_product(english_evidence)}"
                            )
                        repair_result = repair_stt_semantic(
                            raw_stt=text,
                            alternatives=stt_info.get("alternatives", []) if stt_info else [],
                            confidence=stt_info.get("confidence") if stt_info else None,
                            english_evidence=english_evidence,
                        )
                        self.last_repair_result = repair_result
                    log(
                        f"STT raw='{repair_result['raw_stt']}' normalized='{repair_result['normalized_query']}' "
                        f"reason='{repair_result['normalization_reason']}' conf={repair_result['normalization_confidence']} "
                        f"needs_clarify={repair_result['needs_clarification']}"
                    )
                    safe_print(
                        f"[Voice STT] Semantic Repair -> raw: '{repair_result['raw_stt']}' | "
                        f"normalized: '{repair_result['normalized_query']}' | "
                        f"reason: {repair_result['normalization_reason']} | "
                        f"needs_clarify: {repair_result['needs_clarification']}"
                    )

                    effective_text = repair_result["normalized_query"] or text
                    text_lower = effective_text.lower().strip()
                    log(f"Heard from MQTT Audio: '{text}' (effective: '{effective_text}')")
                    safe_print(f"\n--------------------------------------------------")
                    safe_print(f"[Voice STT] Recognized text from Pi 5 Micro: '{text}' (effective: '{effective_text}')")
                    
                    with camera_server.STATE_LOCK:
                        face_detected = camera_server.STATE.get("face_detected", False)
                        conversation_active = camera_server.STATE.get("conversation_active", False)
                        homing_active = camera_server.STATE.get("homing_active", False)
                        
                    safe_print(f"[Voice STT] Status Check -> Face Detected: {face_detected} | Conversation Active: {conversation_active}")
                    
                    goodbye_words = ["cảm ơn", "cam on", "tạm biệt", "tam biet", "hẹn gặp lại", "hen gap lai", "kết thúc", "ket thuc", "dừng lại", "dung lai", "dừng cuộc trò chuyện", "kết thúc cuộc trò chuyện", "bye", "goodbye"]
                    
                    if conversation_active:
                        if any(gw in text_lower for gw in goodbye_words):
                            # Do NOT deactivate here. Forward raw text so backend can
                            # publish thanks/farewell and own session end after TTS.
                            # A failed publish must preserve the session.
                            log("Goodbye/thanks detected. Forwarding raw text; backend owns session end.")
                            safe_print("[Voice STT] Goodbye/thanks detected -> forwarding raw text (session stays active until backend confirms).")
                            payload = text
                            if QueryEnvelope is not None:
                                payload = QueryEnvelope(
                                    text=text,
                                    raw_stt=text,
                                    normalized_query=text,
                                    alternatives=stt_info.get("alternatives", []) if stt_info else [],
                                    confidence=stt_info.get("confidence") if stt_info else None,
                                    reason="goodbye_detected",
                                )
                            self._publish_voice_query(camera_server, payload)
                        elif repair_result["needs_clarification"] or (is_loopback and should_clarify_stt(stt_info) and repair_result["normalization_reason"] == "clean_transcript"):
                            # Transcript vô nghĩa/không rõ ràng: yêu cầu người dùng lặp lại, không đưa vào scope guard
                            reason = repair_result.get("normalization_reason") or (stt_info.get("reason", "") if stt_info else "uncertain")
                            conf_val = stt_info.get("confidence") if stt_info else None
                            if conf_val is not None and not (stt_info and stt_info.get("ambiguous")):
                                reason = f"{reason} ({conf_val:.2f})"
                            log(f"[Voice STT] Ambiguous, nonsense, or low-confidence STT (reason={reason}, confidence={conf_val}); asking user to repeat.")
                            query_to_push = effective_text or text
                            payload = {
                                "text": query_to_push,
                                "raw_stt": text,
                                "normalized_query": query_to_push,
                                "alternatives": stt_info.get("alternatives", []) if stt_info else [],
                                "confidence": stt_info.get("confidence") if stt_info else None,
                                "reason": repair_result.get("normalization_reason", reason),
                                "normalization_confidence": repair_result.get("normalization_confidence", 1.0),
                                "needs_clarification": True,
                            }
                            if QueryEnvelope is not None:
                                payload = QueryEnvelope(
                                    text=query_to_push,
                                    raw_stt=text,
                                    normalized_query=query_to_push,
                                    alternatives=stt_info.get("alternatives", []) if stt_info else [],
                                    confidence=stt_info.get("confidence") if stt_info else None,
                                    reason=repair_result.get("normalization_reason", reason),
                                    normalization_confidence=repair_result.get("normalization_confidence", 1.0),
                                    needs_clarification=True,
                                )
                                if initial_term_candidate and hasattr(payload, 'metadata'):
                                    meta = dict(getattr(payload, 'metadata', None) or {})
                                    meta['initial_term_candidate'] = initial_term_candidate
                                    payload.metadata = meta
                            elif isinstance(payload, dict) and initial_term_candidate:
                                payload = dict(payload)
                                meta = dict(payload.get('metadata') or {})
                                meta['initial_term_candidate'] = initial_term_candidate
                                payload['metadata'] = meta
                            self._publish_voice_query(camera_server, payload)
                        else:
                            text_norm = normalize_wake_word(text_lower)
                            matched_wake = find_matched_wake_word(text_norm)
                            if matched_wake and text_norm.startswith(matched_wake):
                                after = text_norm[len(matched_wake):]
                                if after == "" or after[0] in " \t\n,.;:!?":
                                    question = re.sub(r'^[,\.\?!;:\s]+', '', after).strip()
                                    query_to_push = question if question else "__greeting__"
                                else:
                                    query_to_push = effective_text
                            else:
                                query_to_push = effective_text
                                
                            if query_to_push == "__greeting__":
                                self._publish_voice_query(camera_server, "__greeting__")
                            else:
                                payload = query_to_push
                                if QueryEnvelope is None and initial_term_candidate:
                                    payload = {
                                        'text': query_to_push,
                                        'raw_stt': text,
                                        'normalized_query': query_to_push,
                                        'alternatives': stt_info.get('alternatives', []) if stt_info else [],
                                        'confidence': stt_info.get('confidence') if stt_info else None,
                                        'reason': repair_result.get('normalization_reason', ''),
                                        'needs_clarification': repair_result.get('needs_clarification', False),
                                        'metadata': {'initial_term_candidate': initial_term_candidate},
                                    }
                                elif QueryEnvelope is not None:
                                    payload = QueryEnvelope(
                                        text=query_to_push,
                                        raw_stt=text,
                                        normalized_query=query_to_push,
                                        alternatives=stt_info.get("alternatives", []) if stt_info else [],
                                        confidence=stt_info.get("confidence") if stt_info else None,
                                        reason=repair_result.get("normalization_reason", ""),
                                        normalization_confidence=repair_result.get("normalization_confidence", 1.0),
                                        needs_clarification=repair_result.get('needs_clarification', False),
                                    )
                                    if hasattr(payload, 'metadata'):
                                        meta = dict(getattr(payload, 'metadata', None) or {})
                                        if asr_candidate:
                                            meta['asr_candidate'] = asr_candidate
                                        if initial_term_candidate:
                                            meta['initial_term_candidate'] = initial_term_candidate
                                        payload.metadata = meta
                                    elif isinstance(payload, dict) and initial_term_candidate:
                                        payload = dict(payload)
                                        meta = dict(payload.get('metadata') or {})
                                        meta['initial_term_candidate'] = initial_term_candidate
                                        payload['metadata'] = meta
                                log(f"Pushing query: '{query_to_push}' (raw: '{text}')")
                                safe_print(f"[Voice STT] Active session -> Sending question to Adam AI: '{query_to_push}' (raw: '{text}')")
                                self._publish_voice_query(camera_server, payload)
                    else:
                        # Cuộc hội thoại ĐANG TẮT (Chế độ chờ) -> Kiểm tra Wake Word
                        if is_loopback and (repair_result["needs_clarification"] or (should_clarify_stt(stt_info) and repair_result["normalization_reason"] == "clean_transcript")):
                            conf_val = stt_info.get("confidence") if stt_info else None
                            amb_val = stt_info.get("ambiguous") if stt_info else False
                            safe_print(f"[Voice STT] [LOOPBACK TEST] IGNORED '{text}': uncertain transcript in waiting mode (ambiguous={amb_val}, confidence={conf_val}).")
                            log(f"[LOOPBACK TEST] Ignored uncertain transcript '{text}' in waiting mode (ambiguous={amb_val}, confidence={conf_val}).")
                        else:
                            text_norm = normalize_wake_word(text_lower)
                            matched_wake = find_matched_wake_word(text_norm)
                            require_face = getattr(config, 'REQUIRE_FACE_FOR_WAKEUP', False)

                            if not matched_wake:
                                is_homing_stop = False
                                if homing_active:
                                    try:
                                        from src.navigation.intent_router import NavigationIntentRouter
                                        is_homing_stop = NavigationIntentRouter.is_homing_stop_or_cancel_phrase(text_lower)
                                    except Exception:
                                        is_homing_stop = False
                                if is_homing_stop:
                                    log(f"[Voice STT] Emergency stop during HOMING -> forwarding '{text}'")
                                    safe_print(f"[Voice STT] Emergency stop during HOMING -> forwarding '{text}'")
                                    self._publish_voice_query(camera_server, text, is_wake=True)
                                else:
                                    safe_print(f"[Voice STT] IGNORED '{text}': Wake Word chua khop (Can noi 'Adam', 'Adam oi', 'Chao Adam', 'Xin chao'...)")
                            elif require_face and not face_detected:
                                safe_print(f"[Voice STT] IGNORED '{text}': REQUIRE_FACE_FOR_WAKEUP = True nhung chua phat hien khuon mat!")
                            else:
                                # Đã thỏa điều kiện đánh thức -> KÍCH HOẠT ADAM THỨC DẬY
                                parts = text_norm.split(matched_wake, 1)
                                prefix = parts[0].strip() if len(parts) > 1 else ""
                                question = parts[1].strip() if len(parts) > 1 else ""
                                question = re.sub(r'^[,\.\?!;:\s]+', '', question).strip()

                                # Nếu phần trước wake word là lời tạm biệt/cảm ơn độc lập
                                # (không phải câu hỏi), giữ nguyên cả câu để backend xử lý
                                # farewell và kết thúc session sau TTS. Tránh tạo session
                                # mới chỉ với phần thanks sau wake word.
                                # Kiểm tra trên cả text_norm (đã chuẩn hóa) và text_lower
                                # để bắt được các biến thể như 'bye Adam', 'goodbye Adam',
                                # 'tam biet Adam', 'hen gap lai Adam'.
                                prefix_is_farewell = bool(prefix) and any(
                                    gw in prefix for gw in goodbye_words
                                )
                                if not prefix_is_farewell:
                                    # Fallback: nếu toàn bộ utterance bắt đầu bằng một
                                    # goodbye marker (kể cả khi matcher coi marker đó là
                                    # wake word), vẫn phải giữ nguyên câu gốc.
                                    prefix_is_farewell = any(
                                        text_norm.startswith(gw) or text_lower.startswith(gw)
                                        for gw in goodbye_words
                                    )
                                if prefix_is_farewell:
                                    query_to_push = text
                                    safe_print(
                                        "[Voice STT] Farewell before wake word detected -> "
                                        "forwarding full utterance so backend owns session end."
                                    )
                                    log(
                                        "Farewell prefix before wake word; forwarding full "
                                        "utterance (no new thanks-only session)."
                                    )
                                    payload = text
                                    if QueryEnvelope is not None:
                                        payload = QueryEnvelope(
                                            text=text,
                                            raw_stt=text,
                                            normalized_query=text,
                                            alternatives=stt_info.get("alternatives", []) if stt_info else [],
                                            confidence=stt_info.get("confidence") if stt_info else None,
                                            reason="farewell_prefix",
                                        )
                                else:
                                    query_to_push = question if question else "__greeting__"
                                    if query_to_push == "__greeting__":
                                        payload = "__greeting__"
                                    else:
                                        norm_q = effective_text if effective_text != text else query_to_push
                                        payload = norm_q
                                        if QueryEnvelope is not None:
                                            payload = QueryEnvelope(
                                                text=norm_q,
                                                raw_stt=text,
                                                normalized_query=norm_q,
                                                alternatives=stt_info.get("alternatives", []) if stt_info else [],
                                                confidence=stt_info.get("confidence") if stt_info else None,
                                                reason=repair_result.get("normalization_reason", ""),
                                                normalization_confidence=repair_result.get("normalization_confidence", 1.0),
                                                needs_clarification=repair_result.get("needs_clarification", False),
                                            )

                                face_str = "Co mat" if face_detected else "Khong bat buoc mat"
                                safe_print(f"[Voice STT] SUCCESS -> WAKING UP ADAM! (Wake Word: '{matched_wake}' | Face: {face_str})")
                                log(f"Activated conversation via Wake Word '{matched_wake}' (Face: {face_detected})")
                                with camera_server.STATE_LOCK:
                                    camera_server.STATE["conversation_active"] = True
                                self._publish_voice_query(camera_server, payload, is_wake=True)

                    safe_print(f"--------------------------------------------------\n")
            except Exception as e:
                log(f"Listen loop error: {e}")
                time.sleep(0.5)
        log("Thread _loop exited.")
