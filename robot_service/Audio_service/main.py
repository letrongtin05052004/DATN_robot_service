import time
import json
import math
import queue
import threading
import base64
import re
import sys
from collections import OrderedDict
import paho.mqtt.client as mqtt
import config
from audio_hardware import I2SMicrophoneRecorder, I2SSpeakerPlayer, compute_vad_threshold
from noise_tier import (
    NoiseTier,
    NoiseTierEstimator,
    VadProfile,
    VadProfileComposer,
)
from barge_in import (
    BargeInAction,
    BargeInConfig,
    BargeInStateMachine,
    VALID_BARGE_IN_MODES,
    build_audio_input_envelope,
    build_wav_from_pcm,
)

if sys.platform.startswith('win'):
    try:
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        if hasattr(sys.stderr, 'reconfigure'):
            sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

def safe_print(msg: str):
    """In an toan khong bi loi charmap UnicodeEncodeError tren Windows console."""
    try:
        print(msg)
    except Exception:
        try:
            print(str(msg).encode('ascii', errors='ignore').decode('ascii'))
        except Exception:
            pass

running = True
speaker_player = None
_active_playback = (None, None)
mic_recorder = None
microphone_enabled = threading.Event()
microphone_enabled.set()
playback_active = threading.Event()
microphone_state_lock = threading.Lock()
microphone_resume_generation = 0
remote_idle = True

playback_queue = queue.Queue(maxsize=50)

_MQTT_CLIENT = None
dedupe_cache = OrderedDict()
dedupe_lock = threading.Lock()
cancelled_turns = OrderedDict()
_active_turn_id = ""
pausable_player = None
_barge_in_sm = None
_noise_tier_estimator = None
_vad_profile_composer = None
_barge_in_pause_gate = threading.Event()
_barge_in_pause_gate.set()
_barge_in_mode_override = None
_barge_in_fallback_warned = False
_nav_state_lock = threading.Lock()
_nav_moving_until_mono = 0.0


def _parse_nav_moving_payload(raw_payload):
    """Parse plain-text or JSON navigation motion payloads into (moving, lease_s)."""
    if isinstance(raw_payload, (bytes, bytearray)):
        try:
            text = raw_payload.decode("utf-8", errors="strict").strip()
        except UnicodeDecodeError:
            return None, None
    elif isinstance(raw_payload, str):
        text = raw_payload.strip()
    else:
        return None, None

    if not text:
        return None, None
    lowered = text.lower()
    if lowered in {"1", "true", "yes", "moving"}:
        return True, None
    if lowered in {"0", "false", "no", "idle", "stopped"}:
        return False, None
    try:
        data = json.loads(text)
    except Exception:
        return None, None
    if not isinstance(data, dict):
        return None, None

    lease_s = None
    raw_lease = data.get("lease_s")
    if (
        isinstance(raw_lease, (int, float))
        and not isinstance(raw_lease, bool)
        and math.isfinite(float(raw_lease))
        and float(raw_lease) > 0.0
    ):
        lease_s = float(raw_lease)

    if "moving" in data:
        mv = data["moving"]
        if isinstance(mv, bool):
            return mv, lease_s
        if isinstance(mv, (int, float)) and not isinstance(mv, bool) and mv in (0, 1):
            return bool(mv), lease_s
    if "linear_velocity" in data:
        vel = data["linear_velocity"]
        if isinstance(vel, (int, float)) and not isinstance(vel, bool) and math.isfinite(float(vel)):
            return abs(float(vel)) > 0.05, lease_s
    return None, None


def _update_nav_moving_state(moving: bool, lease_s=None, now_mono=None):
    global _nav_moving_until_mono
    mono = float(time.monotonic() if now_mono is None else now_mono)
    default_lease = float(getattr(config, "NAV_LISTEN_LEASE_SECONDS", 3.5))
    eff_lease = float(lease_s) if (lease_s is not None and lease_s > 0.0) else default_lease
    with _nav_state_lock:
        if moving:
            _nav_moving_until_mono = mono + eff_lease
        else:
            _nav_moving_until_mono = 0.0


_motor_busy_flag: bool = False
_motor_busy_until_mono: float = 0.0


def is_motor_busy_active(now_mono=None) -> bool:
    """True while robot wheels are rotating for face-orient (auto-expires after max 6s) plus 300ms tail."""
    global _motor_busy_flag
    mono = float(time.monotonic() if now_mono is None else now_mono)
    with _nav_state_lock:
        if _motor_busy_flag and mono >= _motor_busy_until_mono:
            _motor_busy_flag = False
        return mono < _motor_busy_until_mono


def _is_nav_moving_active(now_mono=None) -> bool:
    mono = float(time.monotonic() if now_mono is None else now_mono)
    with _nav_state_lock:
        return (mono < _nav_moving_until_mono) or (mono < _motor_busy_until_mono)

def send_ack(client, message_id: str, status: str, error: str = "", duration_ms=None):
    """Gửi ACK ứng dụng (queued / playing / played / failed) về backend qua MQTT QoS 1 không chặn loop."""
    if not message_id or client is None:
        return
    try:
        ack_topic = getattr(config, "MQTT_AUDIO_ACK_TOPIC", "robot/audio/ack")
        payload_dict = {
            "message_id": message_id,
            "status": status,
            "timestamp": time.time(),
            "error": error,
        }
        if duration_ms is not None:
            payload_dict["duration_ms"] = int(duration_ms)
        ack_payload = json.dumps(payload_dict)
        client.publish(ack_topic, ack_payload, qos=1)
        safe_print(f"[Audio Service] Sent ACK status={status} message_id={message_id}")
    except Exception as exc:
        safe_print(f"[Audio Service] Lỗi gửi ACK ({status}) cho message_id '{message_id}': {exc}")


def get_barge_in_mode() -> str:
    """Return active barge-in mode ('off' | 'free_vad' | 'keyword')."""
    raw = _barge_in_mode_override if _barge_in_mode_override is not None else getattr(config, "BARGE_IN_MODE", "off")
    mode = str(raw or "off").strip().lower()
    return mode if mode in VALID_BARGE_IN_MODES else "off"


def is_barge_in_full_duplex() -> bool:
    """True ONLY when mode is full-duplex AND both state machine + pausable player are wired.

    Safety invariant: NEVER leave mic open during playback without active SM + pausable player.
    """
    global _barge_in_fallback_warned
    mode = get_barge_in_mode()
    if mode not in ("free_vad", "keyword"):
        return False
    if _barge_in_sm is None or pausable_player is None:
        if not _barge_in_fallback_warned:
            _barge_in_fallback_warned = True
            safe_print(
                f"[Audio Service] WARN: BARGE_IN_MODE={mode} requested without initialized "
                f"state machine / pausable player -> hard fallback to half-duplex 'off'."
            )
        return False
    return True


def init_barge_in_runtime(sm=None, player=None) -> bool:
    """Wire BargeInStateMachine and PausablePlayback for full-duplex operation."""
    global _barge_in_sm, pausable_player, _barge_in_fallback_warned
    _barge_in_sm = sm
    pausable_player = player
    _barge_in_pause_gate.set()
    _barge_in_fallback_warned = False
    return is_barge_in_full_duplex()


def setup_barge_in_from_config(sink_factory=None) -> bool:
    """Initialize BargeInStateMachine + PausablePlayback from config when BARGE_IN_MODE != 'off'."""
    mode = get_barge_in_mode()
    if mode == "off":
        init_barge_in_runtime(sm=None, player=None)
        return False
    from pcm_playback import PausablePlayback, PyAudioPcmSink

    aec_out = str(getattr(config, "AEC_OUTPUT_DEVICE", "") or "").strip()
    if sink_factory is None:
        sink_factory = lambda: PyAudioPcmSink(
            sample_rate=48000,
            channels=2,
            sample_width=2,
            frames_per_buffer=1024,
            device_name=aec_out,
        )
    cfg = BargeInConfig(
        mode=mode,
        chunk_duration_s=float(getattr(config, "CHUNK_SIZE", 512)) / float(getattr(config, "SAMPLE_RATE", 16000)),
        pre_roll_ms=int(getattr(config, "BARGE_IN_PRE_ROLL_MS", 640)),
        trigger_chunks=int(getattr(config, "BARGE_IN_TRIGGER_CHUNKS", 4)),
        blanking_s=float(getattr(config, "BARGE_IN_BLANKING_S", 0.15)),
        confirm_window_s=float(getattr(config, "BARGE_IN_CONFIRM_WINDOW_S", 0.45)),
        confirm_speech_chunks=int(getattr(config, "BARGE_IN_CONFIRM_SPEECH_CHUNKS", 5)),
        resume_silence_chunks=int(getattr(config, "BARGE_IN_RESUME_SILENCE_CHUNKS", 8)),
    )
    sm = BargeInStateMachine(cfg)
    player = PausablePlayback(sink_factory, sample_rate=48000, channels=2, sample_width=2, chunk_frames=1024)
    return init_barge_in_runtime(sm=sm, player=player)


def execute_barge_in_actions(actions: list[dict], client=None, capture_tail_fn=None) -> list[str]:
    """Execute ordered actions returned by BargeInStateMachine.feed()."""
    executed: list[str] = []
    active_client = client or _MQTT_CLIENT
    for act in actions or ():
        name = act.get("action")
        tid = str(act.get("turn_id", "") or "")
        mid = str(act.get("message_id", "") or "")
        if name == BargeInAction.PAUSE_PLAYBACK.value:
            _barge_in_pause_gate.clear()
            if pausable_player is not None:
                pausable_player.pause()
            executed.append(name)
        elif name == BargeInAction.RESUME_PLAYBACK.value:
            if pausable_player is not None:
                pausable_player.resume()
            _barge_in_pause_gate.set()
            executed.append(name)
        elif name == BargeInAction.STOP_AND_CANCEL_TURN.value:
            cancel_turn_locally(turn_id=tid, message_id=mid, client=active_client)
            _barge_in_pause_gate.set()
            executed.append(name)
        elif name == BargeInAction.PUBLISH_BARGE_IN.value:
            publish_barge_in_event(
                active_client,
                turn_id=tid,
                message_id=mid,
                mode=str(act.get("mode", "") or get_barge_in_mode()),
            )
            executed.append(name)
        elif name == BargeInAction.START_CAPTURE.value:
            pre_roll_pcm = bytes(act.get("pre_roll_pcm") or b"")
            tail_pcm = bytes(capture_tail_fn()) if callable(capture_tail_fn) else b""
            full_pcm = pre_roll_pcm + tail_pcm
            if full_pcm:
                wav_bytes = build_wav_from_pcm(
                    full_pcm,
                    sample_rate=getattr(config, "SAMPLE_RATE", 16000),
                    channels=getattr(config, "CHANNELS", 1),
                    sample_width=getattr(config, "FORMAT_SAMPLE_WIDTH", 2),
                )
                publish_audio_input(
                    active_client,
                    wav_bytes,
                    turn_id=tid,
                    barge_in_meta={
                        "message_id": mid,
                        "turn_id": tid,
                        "ts_ms": int(time.time() * 1000),
                    },
                )
            if _barge_in_sm is not None:
                _barge_in_sm.on_capture_complete()
            executed.append(name)
    return executed


def mark_turn_cancelled(turn_id: str) -> None:
    """Record a cancelled turn_id in bounded OrderedDict under dedupe_lock."""
    tid = str(turn_id or "").strip()
    if not tid:
        return
    with dedupe_lock:
        cancelled_turns[tid] = time.monotonic()
        cancelled_turns.move_to_end(tid)
        max_cache = getattr(config, "ACK_CACHE_SIZE", 500)
        while len(cancelled_turns) > max_cache:
            cancelled_turns.popitem(last=False)


def is_turn_cancelled(turn_id: str) -> bool:
    tid = str(turn_id or "").strip()
    if not tid:
        return False
    with dedupe_lock:
        return tid in cancelled_turns


def publish_vad_state(client, active: bool, *, now_mono=None) -> bool:
    """Publish real-time VAD speech start/end signal to Laptop (`robot/audio/vad`).

    Suppresses `active=True` while `is_motor_busy_active()` so wheel noise never self-cancels rotation.
    """
    if active and is_motor_busy_active(now_mono=now_mono):
        return False
    topic = getattr(config, "MQTT_AUDIO_VAD_TOPIC", "robot/audio/vad")
    if client is None or not topic:
        return False
    try:
        payload = json.dumps(
            {"active": bool(active), "ts_ms": int(time.time() * 1000)},
            separators=(",", ":"),
        )
        client.publish(topic, payload, qos=0, retain=False)
        return True
    except Exception:
        return False


def handle_motor_busy_payload(raw_payload, *, now_mono=None) -> bool:
    """Update global Pi motor_busy state (independent of _barge_in_sm) and BargeInStateMachine.

    Auto-expires after max 6.0s if laptop crashes or `busy=False` is dropped.
    """
    global _motor_busy_flag, _motor_busy_until_mono
    try:
        if isinstance(raw_payload, (bytes, bytearray)):
            data = json.loads(raw_payload.decode("utf-8"))
        elif isinstance(raw_payload, str):
            data = json.loads(raw_payload)
        elif isinstance(raw_payload, dict):
            data = raw_payload
        else:
            return False
    except Exception:
        return False
    if not isinstance(data, dict):
        return False
    busy = bool(data.get("busy", False))
    try:
        tail_s = max(0.0, min(2.0, float(data.get("tail_s", 0.30))))
    except (TypeError, ValueError):
        tail_s = 0.30
    try:
        max_hold_s = max(0.1, min(6.0, float(data.get("max_hold_s", 6.0))))
    except (TypeError, ValueError):
        max_hold_s = 6.0

    mono = float(time.monotonic() if now_mono is None else now_mono)
    with _nav_state_lock:
        if busy:
            _motor_busy_flag = True
            _motor_busy_until_mono = max(_motor_busy_until_mono, mono + max_hold_s)
        else:
            if _motor_busy_flag:
                _motor_busy_until_mono = mono + tail_s
            else:
                _motor_busy_until_mono = min(_motor_busy_until_mono, mono + tail_s)
            _motor_busy_flag = False

    sm = _barge_in_sm
    if sm is not None and hasattr(sm, "set_motor_busy"):
        sm.set_motor_busy(busy, tail_s=tail_s, max_hold_s=max_hold_s)
    return True


def should_discard_motor_busy_phrase(started_during_busy: bool, now_mono=None) -> bool:
    """Discard half-duplex phrases triggered during motor rotation + 300ms tail."""
    return bool(started_during_busy or is_motor_busy_active(now_mono=now_mono))


def publish_barge_in_event(client, *, turn_id: str = "", message_id: str = "", mode: str = "") -> None:
    """Publish non-retained QoS 1 voice barge-in notification to laptop AI ADAM."""
    if client is None:
        return
    topic = getattr(config, "MQTT_AUDIO_BARGE_IN_TOPIC", "robot/audio/barge_in")
    payload = json.dumps({
        "event": "confirmed",
        "turn_id": str(turn_id or ""),
        "message_id": str(message_id or ""),
        "mode": str(mode or get_barge_in_mode()),
        "ts_ms": int(time.time() * 1000),
    }, ensure_ascii=False)
    try:
        client.publish(topic, payload, qos=1, retain=False)
        safe_print(f"[Audio Service] Published barge_in (turn_id={turn_id}, message_id={message_id}).")
    except Exception as exc:
        safe_print(f"[Audio Service] Failed to publish barge_in: {exc}")


def publish_audio_input(client, wav_bytes: bytes, *, turn_id: str = "", barge_in_meta: dict | None = None):
    """Publish captured WAV to robot/audio/input (QoS 1). Wraps JSON envelope when barge-in metadata present."""
    if client is None or not wav_bytes:
        return None
    if barge_in_meta or turn_id:
        out_payload = build_audio_input_envelope(
            wav_bytes,
            turn_id=turn_id or None,
            barge_in_meta=barge_in_meta,
        )
    else:
        out_payload = wav_bytes
    return client.publish(config.MQTT_AUDIO_INPUT_TOPIC, out_payload, qos=1)


def cancel_turn_locally(turn_id: str = "", message_id: str = "", client=None) -> list[str]:
    """Immediately stop active playback and cancel all queued/in-flight segments of `turn_id`."""
    tid = str(turn_id or "").strip()
    mid = str(message_id or "").strip()
    if tid:
        mark_turn_cancelled(tid)
    acks_to_send: list[str] = []
    with dedupe_lock:
        active_mid, active_ev = _active_playback
        if active_ev is not None and (not mid or active_mid == mid or (tid and _active_turn_id == tid)):
            if active_mid:
                dedupe_cache[active_mid] = "cancelling"
            active_ev.set()
        if mid and mid != active_mid and dedupe_cache.get(mid) not in {"played", "failed", "cancelled"}:
            dedupe_cache[mid] = "cancelled"
            acks_to_send.append(mid)
    if pausable_player is not None:
        try:
            pausable_player.stop()
        except Exception:
            pass
    active_client = client or _MQTT_CLIENT
    for cid in acks_to_send:
        send_ack(active_client, cid, "cancelled")
    return acks_to_send


def pause_microphone(reason):
    """Immediately stop VAD capture and invalidate pending resume timers (half-duplex only)."""
    global microphone_resume_generation
    if is_barge_in_full_duplex():
        return
    with microphone_state_lock:
        microphone_resume_generation += 1
        microphone_enabled.clear()
    print(f"[Audio Service] Microphone muted: {reason}")


def schedule_microphone_resume():
    """Resume capture only after playback is done, queue is drained, and remote is idle."""
    global microphone_resume_generation
    if is_barge_in_full_duplex():
        with microphone_state_lock:
            microphone_enabled.set()
        return
    with microphone_state_lock:
        microphone_resume_generation += 1
        generation = microphone_resume_generation

    cooldown = getattr(config, 'MIC_RESUME_COOLDOWN', 1.0)

    def resume_after_cooldown():
        time.sleep(cooldown)
        with microphone_state_lock:
            if generation != microphone_resume_generation:
                return
            if playback_active.is_set() or not playback_queue.empty() or not remote_idle:
                return
            microphone_enabled.set()
        print(f"[Audio Service] Microphone resumed after {cooldown:.1f}s echo cooldown.")

    threading.Thread(target=resume_after_cooldown, daemon=True).start()

def on_connect(client, userdata, flags, rc, properties=None):
    global _MQTT_CLIENT
    _MQTT_CLIENT = client
    if rc == 0:
        print(f"[Audio Service] Connected successfully to Mosquitto Broker at {config.MQTT_BROKER}")
        client.subscribe(config.MQTT_AUDIO_OUTPUT_TOPIC, qos=1)
        client.subscribe(config.MQTT_AUDIO_STATUS_TOPIC, qos=1)
        ctrl_topic = getattr(config, "MQTT_AUDIO_CONTROL_TOPIC", "robot/audio/control")
        if ctrl_topic:
            client.subscribe(ctrl_topic, qos=1)
        nav_topic = getattr(config, "MQTT_NAV_MOVING_TOPIC", "robot/navigation/moving")
        if nav_topic:
            client.subscribe(nav_topic, qos=0)
        motor_busy_topic = getattr(config, "MQTT_AUDIO_MOTOR_BUSY_TOPIC", "robot/audio/motor_busy")
        if motor_busy_topic:
            client.subscribe(motor_busy_topic, qos=1)
        publish_audio_control_state(client)
        print(f"[Audio Service] Subscribed to topic: {config.MQTT_AUDIO_OUTPUT_TOPIC} (QoS 1)")
    else:
        print(f"[Audio Service] MQTT connection failed with code {rc}")


_AUDIO_CTRL_LOCK = threading.Lock()


def _rms_to_dbfs(rms: float) -> int:
    import math
    val = max(1.0, float(rms))
    return max(-50, min(-25, int(round(20.0 * math.log10(val / 32768.0)))))


def _dbfs_to_rms(dbfs: float) -> float:
    return max(30.0, float(round(32768.0 * (10.0 ** (float(dbfs) / 20.0)))))


def _speaker_max_boost() -> float:
    return max(0.1, float(getattr(config, "SPEAKER_VOLUME_MAX_BOOST", 3.0)))


_USER_VAD_BASE_RMS: float | None = None
_CONVERSATION_ACTIVE: bool | None = None
_LIVE_LEVEL_LOCK = threading.Lock()
_LAST_LEVEL_PUB_MONO = 0.0
_AUDIO_CTRL_STATE = {
    "mic": True,
    "speaker": True,
    "volume": max(
        0,
        min(
            100,
            int(round(float(getattr(config, "SPEAKER_VOLUME_BOOST", 1.5)) / _speaker_max_boost() * 100.0)),
        ),
    ),
    "vad_threshold_dbfs": _rms_to_dbfs(getattr(config, "SILENCE_THRESHOLD", 180)),
    "vad_state": "listening",
    "mic_level": 0.0,
    "spk_level": 0.0,
    "mic_dbfs": None,
    "floor_dbfs": None,
}


def _rms_to_vu(rms: float) -> tuple[float, float | None]:
    """Convert 16-bit PCM RMS to (normalized VU 0..1, dBFS or None)."""
    import math
    val = float(rms or 0.0)
    if val <= 1.0:
        return 0.0, None
    dbfs = round(20.0 * math.log10(val / 32768.0), 1)
    # Map -60 dBFS.. -6 dBFS linearly onto 0.0..1.0 for 24-segment dashboard meter
    vu = max(0.0, min(1.0, (dbfs + 60.0) / 54.0))
    return round(vu, 3), dbfs


def _emit_live_audio_levels(
    *,
    mic_rms: float | None = None,
    floor_rms: float | None = None,
    spk_rms: float | None = None,
    vad_speaking: bool | None = None,
    force: bool = False,
) -> None:
    """Rate-limited (~8 Hz) QoS-0 telemetry publisher for real-time mic & speaker VU meters."""
    global _LAST_LEVEL_PUB_MONO
    now = time.monotonic()
    with _AUDIO_CTRL_LOCK:
        if mic_rms is not None:
            mic_vu, mic_db = _rms_to_vu(mic_rms)
            _AUDIO_CTRL_STATE["mic_level"] = mic_vu if _AUDIO_CTRL_STATE.get("mic", True) else 0.0
            _AUDIO_CTRL_STATE["mic_dbfs"] = mic_db if _AUDIO_CTRL_STATE.get("mic", True) else None
        if floor_rms is not None and floor_rms > 1.0:
            _, fl_db = _rms_to_vu(floor_rms)
            _AUDIO_CTRL_STATE["floor_dbfs"] = fl_db
        if spk_rms is not None:
            spk_vu, _ = _rms_to_vu(spk_rms)
            _AUDIO_CTRL_STATE["spk_level"] = spk_vu if _AUDIO_CTRL_STATE.get("speaker", True) else 0.0
        if vad_speaking is not None and _AUDIO_CTRL_STATE.get("mic", True):
            _AUDIO_CTRL_STATE["vad_state"] = "speaking" if vad_speaking else "listening"
        snap = dict(_AUDIO_CTRL_STATE)

    with _LIVE_LEVEL_LOCK:
        if not force and (now - _LAST_LEVEL_PUB_MONO) < 0.12:
            return
        _LAST_LEVEL_PUB_MONO = now

    c = _MQTT_CLIENT
    if c is None:
        return
    topic = getattr(config, "MQTT_AUDIO_CONTROL_STATE_TOPIC", "robot/audio/control/state")
    try:
        c.publish(topic, json.dumps(snap), qos=0, retain=False)
    except Exception:
        pass


def _init_noise_tier_runtime(recorder):
    """Build NoiseTierEstimator and VadProfileComposer from config + recorder baseline."""
    if recorder is None or getattr(recorder, "loopback_test", False):
        return None, None
    tracker = getattr(recorder, "vad_tracker", None)
    if tracker is None:
        return None, None
    mode = str(getattr(config, "ENV_NOISE_TIER_MODE", "1")).strip().lower()
    _raw_ceil = getattr(tracker, "ceiling", None)
    _baseline_ceiling = float(
        _raw_ceil if _raw_ceil is not None else getattr(config, "VAD_THRESHOLD_CEILING", 1200)
    )
    _silero_gate = getattr(recorder, "silero_gate", None)
    _silero_base = float(
        getattr(_silero_gate, "idle_threshold", getattr(config, "SILERO_VAD_IDLE_THRESHOLD", 0.50))
        if _silero_gate is not None
        else getattr(config, "SILERO_VAD_IDLE_THRESHOLD", 0.50)
    )
    baseline = VadProfile(
        base_threshold=float(getattr(tracker, "base_threshold", getattr(config, "SILENCE_THRESHOLD", 130))),
        multiplier=float(getattr(tracker, "multiplier", getattr(config, "VAD_NOISE_MULTIPLIER", 1.65))),
        margin=float(getattr(tracker, "margin", getattr(config, "VAD_NOISE_MARGIN", 40))),
        ceiling=_baseline_ceiling,
        speech_start_chunks=int(getattr(tracker, "speech_start_chunks", getattr(config, "VAD_SPEECH_START_CHUNKS", 3))),
        min_speech_duration=float(getattr(recorder, "min_speech_duration", getattr(config, "MIN_SPEECH_DURATION", 0.20))),
        silero_idle_threshold=_silero_base,
    )
    estimator = NoiseTierEstimator(
        window_s=float(getattr(config, "NOISE_TIER_WINDOW_S", 6.0)),
        normal_up_rms=float(getattr(config, "NOISE_TIER_NORMAL_UP_RMS", 220.0)),
        normal_down_rms=float(getattr(config, "NOISE_TIER_NORMAL_DOWN_RMS", 170.0)),
        loud_up_rms=float(getattr(config, "NOISE_TIER_LOUD_UP_RMS", 550.0)),
        loud_down_rms=float(getattr(config, "NOISE_TIER_LOUD_DOWN_RMS", 420.0)),
        attack_s=float(getattr(config, "NOISE_TIER_ATTACK_S", 2.0)),
        release_s=float(getattr(config, "NOISE_TIER_RELEASE_S", 2.0)),
        min_switch_s=float(getattr(config, "NOISE_TIER_MIN_SWITCH_S", 2.0)),
        relocation_dwell_s=float(getattr(config, "NOISE_TIER_RELOCATION_DWELL_S", 0.8)),
        post_tts_cooldown_s=float(getattr(config, "NOISE_TIER_POST_TTS_COOLDOWN_S", 1.0)),
        post_reset_cooldown_s=float(getattr(config, "NOISE_TIER_POST_RESET_COOLDOWN_S", 0.2)),
    )
    if not estimator.thresholds_valid and mode != "0":
        safe_print("[Audio Service] Invalid noise tier thresholds; forcing ENV_NOISE_TIER_MODE='0'.")
        mode = "0"
    composer = VadProfileComposer(
        baseline,
        nav_base_threshold=float(getattr(config, "NAV_SILENCE_THRESHOLD", 280)),
        nav_margin=float(getattr(config, "NAV_VAD_NOISE_MARGIN", 120)),
        nav_min_speech_duration=float(getattr(config, "NAV_MIN_SPEECH_DURATION", 0.40)),
        mode=mode,
        adaptive_motion_vad=bool(getattr(config, "ADAPTIVE_MOTION_VAD", False)),
        calib_floor=float(getattr(tracker, "noise_floor", 0.0)),
        compute_threshold_fn=compute_vad_threshold,
    )
    if _USER_VAD_BASE_RMS is not None:
        composer.set_user_base(_USER_VAD_BASE_RMS)
    recorder.on_capture_reset = lambda: estimator.mark_capture_reset()
    return estimator, composer


def _apply_runtime_vad_threshold(rms_thresh: float, *, nav_active: bool = False) -> None:
    """Apply runtime VAD base threshold to mic_recorder (delegates to VadProfileComposer if active)."""
    rec = mic_recorder
    if rec is None:
        return
    tracker = getattr(rec, "vad_tracker", None)
    if tracker is None:
        return
    if _vad_profile_composer is not None:
        _vad_profile_composer.set_user_base(rms_thresh)
        _vad_profile_composer.set_nav_active(nav_active)
        _vad_profile_composer.apply(
            tracker,
            rec,
            phrase_active=bool(getattr(rec, "phrase_active", False)),
        )
        return
    ceiling = float(getattr(tracker, "ceiling", getattr(config, "VAD_THRESHOLD_CEILING", 1200)))
    base = min(float(rms_thresh), ceiling)
    if nav_active and not getattr(config, "ADAPTIVE_MOTION_VAD", False):
        base = max(base, float(getattr(config, "NAV_SILENCE_THRESHOLD", 280)))
    tracker.base_threshold = base
    tracker.threshold = compute_vad_threshold(
        float(getattr(tracker, "noise_floor", 0.0)),
        base_threshold=tracker.base_threshold,
        multiplier=float(getattr(tracker, "multiplier", getattr(config, "VAD_NOISE_MULTIPLIER", 3.0))),
        margin=float(getattr(tracker, "margin", getattr(config, "VAD_NOISE_MARGIN", 80))),
        ceiling=ceiling,
    )
    rec.silence_threshold = tracker.threshold


def _is_mic_publish_enabled() -> bool:
    with _AUDIO_CTRL_LOCK:
        return bool(_AUDIO_CTRL_STATE["mic"])


def _is_speaker_enabled() -> bool:
    with _AUDIO_CTRL_LOCK:
        return bool(_AUDIO_CTRL_STATE["speaker"])


def publish_audio_control_state(client=None, req_id: str = "") -> None:
    active = client or _MQTT_CLIENT
    if active is None:
        return
    topic = getattr(config, "MQTT_AUDIO_CONTROL_STATE_TOPIC", "robot/audio/control/state")
    with _AUDIO_CTRL_LOCK:
        snap = dict(_AUDIO_CTRL_STATE)
        if not snap["mic"]:
            snap["vad_state"] = "muted"
        elif snap["vad_state"] == "muted":
            snap["vad_state"] = "listening"
    snap["req_id"] = str(req_id or "")
    snap["ts"] = int(time.time() * 1000)
    try:
        active.publish(topic, json.dumps(snap), qos=0, retain=True)
    except Exception:
        pass


def _apply_alsa_volume(volume_pct: int) -> None:
    import subprocess
    ctrl = getattr(config, "ALSA_VOLUME_CONTROL", "Master")
    pct = max(0, min(100, int(volume_pct)))
    try:
        subprocess.run(
            ["amixer", "sset", ctrl, f"{pct}%"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=2,
            check=False,
        )
    except Exception:
        pass


def handle_audio_control_command(client, payload_bytes: bytes) -> None:
    """Handle Spec §6.2 robot/audio/control JSON commands (mic, speaker, volume, vad, meter)."""
    try:
        data = json.loads(payload_bytes.decode("utf-8"))
        if not isinstance(data, dict):
            return
    except Exception:
        return
    cmd = str(data.get("cmd", "")).strip().lower()
    val = data.get("value")
    req_id = str(data.get("req_id", ""))
    changed = False
    vol_to_apply: int | None = None
    with _AUDIO_CTRL_LOCK:
        if cmd == "mic":
            _AUDIO_CTRL_STATE["mic"] = bool(val)
            _AUDIO_CTRL_STATE["vad_state"] = "listening" if bool(val) else "muted"
            changed = True
        elif cmd == "speaker":
            _AUDIO_CTRL_STATE["speaker"] = bool(val)
            changed = True
        elif cmd == "volume":
            try:
                v = max(0, min(100, int(round(float(val)))))
                _AUDIO_CTRL_STATE["volume"] = v
                config.SPEAKER_VOLUME_BOOST = round((v / 100.0) * _speaker_max_boost(), 2)
                vol_to_apply = v
                changed = True
            except (TypeError, ValueError):
                return
        elif cmd == "vad":
            global _USER_VAD_BASE_RMS
            try:
                dbfs = max(-50, min(-25, int(round(float(val)))))
                _AUDIO_CTRL_STATE["vad_threshold_dbfs"] = dbfs
                rms_thresh = _dbfs_to_rms(dbfs)
                _USER_VAD_BASE_RMS = rms_thresh
                config.SILENCE_THRESHOLD = int(round(rms_thresh))
                changed = True
            except (TypeError, ValueError):
                return
        elif cmd == "meter":
            changed = True
        elif cmd == "conversation_active":
            global _CONVERSATION_ACTIVE
            _CONVERSATION_ACTIVE = bool(val)
            _AUDIO_CTRL_STATE["conversation_active"] = bool(val)
    if cmd == "vad" and changed and _USER_VAD_BASE_RMS is not None:
        if _vad_profile_composer is not None:
            # MQTT thread only updates setter; mic thread applies when not phrase_active.
            _vad_profile_composer.set_user_base(_USER_VAD_BASE_RMS)
        else:
            _apply_runtime_vad_threshold(_USER_VAD_BASE_RMS, nav_active=_is_nav_moving_active())
    if vol_to_apply is not None:
        threading.Thread(target=_apply_alsa_volume, args=(vol_to_apply,), daemon=True).start()
    if changed:
        publish_audio_control_state(client, req_id=req_id)


def _audio_control_heartbeat_loop():
    """Spec §6.2: publish retained robot/audio/control/state every 5 s so Gateway never marks audio STALE."""
    while running:
        publish_audio_control_state()
        for _ in range(25):
            if not running:
                break
            time.sleep(0.2)

def playback_worker(client=None):
    """Worker luồng riêng phát tuần tự từng packet âm thanh, không chặn MQTT loop."""
    global running, speaker_player, playback_queue, remote_idle, _MQTT_CLIENT, _active_playback, _active_turn_id
    seq = 0
    while running or not playback_queue.empty():
        while running and not _barge_in_pause_gate.is_set():
            _barge_in_pause_gate.wait(timeout=0.05)
        try:
            item = playback_queue.get(timeout=0.2)
        except queue.Empty:
            continue

        if isinstance(item, tuple) and len(item) == 3:
            message_id, payload, turn_id = item
        elif isinstance(item, tuple):
            message_id, payload = item
            turn_id = ""
        else:
            message_id, payload, turn_id = None, item, ""

        cancel_event = threading.Event()
        turn_was_cancelled = False
        with dedupe_lock:
            if turn_id and turn_id in cancelled_turns:
                turn_was_cancelled = True
                cancel_event.set()
                if message_id:
                    dedupe_cache[message_id] = "cancelled"
            elif message_id and dedupe_cache.get(message_id) == 'cancelled':
                cancel_event.set()
            _active_playback = (message_id, cancel_event)
            _active_turn_id = turn_id
        seq += 1
        msg_tag = f"message_id={message_id}" if message_id else "legacy raw"
        print(f"[Audio Service] [seq={seq}] Starting playback for {len(payload)} bytes ({msg_tag})...")
        pause_microphone(f"speaker playback seq={seq}")
        playback_active.set()
        active_client = client or _MQTT_CLIENT
        try:
            if cancel_event.is_set():
                if turn_was_cancelled and message_id:
                    send_ack(active_client, message_id, "cancelled")
                continue
            if not _is_speaker_enabled():
                print(f"[Audio Service] [seq={seq}] Speaker muted -> skipped_muted ({msg_tag}).")
                if message_id:
                    with dedupe_lock:
                        dedupe_cache[message_id] = "skipped_muted"
                    send_ack(active_client, message_id, "skipped_muted")
                continue
            if is_barge_in_full_duplex() and pausable_player is not None and _barge_in_sm is not None:
                from pcm_playback import decode_audio_to_pcm

                # P2: Keep boost_factor=1.0 in full-duplex AEC3 mode to prevent clipping distortion.
                pcm_bytes, dur_ms = decode_audio_to_pcm(
                    payload,
                    sample_rate=pausable_player.sample_rate,
                    channels=pausable_player.channels,
                    boost_factor=1.0,
                    timeout_s=float(getattr(config, "FFMPEG_TIMEOUT", 60)),
                )
                _barge_in_sm.on_playback_start(turn_id=turn_id, message_id=message_id or "")
                def _on_pcm_start(duration_ms):
                    if message_id:
                        with dedupe_lock:
                            if cancel_event.is_set():
                                return
                            dedupe_cache[message_id] = "playing"
                        send_ack(active_client, message_id, "playing", duration_ms=duration_ms)
                try:
                    success = pausable_player.play_pcm(
                        pcm_bytes,
                        cancel_event=cancel_event,
                        on_start=_on_pcm_start,
                    )
                finally:
                    _barge_in_sm.on_playback_end()
                with dedupe_lock:
                    status = 'cancelled' if cancel_event.is_set() else ('played' if success else 'failed')
                    if message_id:
                        dedupe_cache[message_id] = status
                print(f"[Audio Service] [seq={seq}] Playback terminal {status} ({msg_tag}).")
                if message_id:
                    send_ack(active_client, message_id, status,
                             error='playback_failed' if status == 'failed' else '')
            elif speaker_player is not None:
                speaker_player.cancel_event = cancel_event
                def _on_playback_start(duration_ms):
                    if message_id:
                        with dedupe_lock:
                            if cancel_event.is_set():
                                return
                            dedupe_cache[message_id] = "playing"
                        send_ack(active_client, message_id, "playing", duration_ms=duration_ms)
                try:
                    success = speaker_player.play_audio_bytes(payload, on_playback_start=_on_playback_start)
                except TypeError:
                    success = speaker_player.play_audio_bytes(payload)
                with dedupe_lock:
                    status = 'cancelled' if cancel_event.is_set() else ('played' if success else 'failed')
                    if message_id:
                        dedupe_cache[message_id] = status
                print(f"[Audio Service] [seq={seq}] Playback terminal {status} ({msg_tag}).")
                if message_id:
                    send_ack(active_client, message_id, status,
                             error='playback_failed' if status == 'failed' else '')
            else:
                if message_id:
                    with dedupe_lock:
                        dedupe_cache[message_id] = "failed"
                    send_ack(active_client, message_id, "failed", error="speaker_player_none")
        except Exception as play_err:
            print(f"[Audio Service] [seq={seq}] Unexpected error during audio playback ({msg_tag}): {play_err}")
            if message_id:
                with dedupe_lock:
                    dedupe_cache[message_id] = "failed"
                send_ack(active_client, message_id, "failed", error=str(play_err))
        finally:
            with dedupe_lock:
                if _active_playback[1] is cancel_event:
                    _active_playback = (None, None)
                    _active_turn_id = ""
            playback_queue.task_done()
            if playback_queue.empty():
                playback_active.clear()
                if _noise_tier_estimator is not None:
                    try:
                        _noise_tier_estimator.mark_playback_ended()
                    except Exception:
                        pass
                with microphone_state_lock:
                    should_resume = remote_idle
                if should_resume:
                    schedule_microphone_resume()

def on_message(client, userdata, msg):
    global speaker_player, playback_queue, remote_idle, _MQTT_CLIENT
    if _MQTT_CLIENT is None:
        _MQTT_CLIENT = client
    try:
        if msg.topic == config.MQTT_AUDIO_OUTPUT_TOPIC:
            # Ignore retained packets so a service restart does not replay the
            # last audio command. Use identity check so MagicMock/truthy
            # sentinels in tests are not treated as retained.
            if msg.retain is True:
                logger.info(
                    "Ignoring retained audio output packet on %s (no queue, no playback)",
                    msg.topic,
                )
                return
            message_id = None
            audio_bytes = None
            raw_payload = msg.payload if isinstance(msg.payload, (bytes, bytearray)) else b""
            raw_stripped = raw_payload.strip()

            # 1. Phân biệt protocol packet (bắt đầu bằng '{')
            if raw_stripped.startswith(b"{"):
                extracted_msg_id = None
                try:
                    m = re.search(r'"message_id"\s*:\s*"([^"]+)"', raw_stripped.decode("utf-8", errors="ignore"))
                    if m:
                        extracted_msg_id = m.group(1).strip()
                except Exception:
                    pass

                try:
                    data = json.loads(raw_stripped.decode("utf-8"))
                except Exception as json_err:
                    safe_print(f"[Audio Service] Lỗi cú pháp JSON trong audio payload: {json_err}")
                    if extracted_msg_id:
                        send_ack(client, extracted_msg_id, "failed", error="invalid_json")
                    return

                if not isinstance(data, dict):
                    safe_print(f"[Audio Service] Payload JSON không phải là dict.")
                    return

                message_id = str(data.get("message_id", "")).strip()
                turn_id = str(data.get("turn_id", "")).strip()
                if not message_id:
                    safe_print(f"[Audio Service] Packet JSON thiếu message_id hợp lệ.")
                    return

                fmt = str(data.get("format", "mp3")).strip().lower()
                if fmt not in {"mp3", "wav"}:
                    safe_print(f"[Audio Service] Format '{fmt}' không được hỗ trợ cho message_id '{message_id}'.")
                    send_ack(client, message_id, "failed", error="unsupported_format")
                    return

                b64_str = data.get("audio_b64")
                if not b64_str:
                    safe_print(f"[Audio Service] Audio b64 rỗng cho message_id '{message_id}'.")
                    send_ack(client, message_id, "failed", error="empty_audio")
                    return

                try:
                    audio_bytes = base64.b64decode(b64_str, validate=True)
                except Exception as b64_err:
                    safe_print(f"[Audio Service] Lỗi giải mã base64 cho message_id '{message_id}': {b64_err}")
                    send_ack(client, message_id, "failed", error="invalid_base64")
                    return

                if not audio_bytes or len(audio_bytes) == 0:
                    safe_print(f"[Audio Service] Audio giải mã rỗng (0 bytes) cho message_id '{message_id}'.")
                    send_ack(client, message_id, "failed", error="empty_audio")
                    return

            else:
                # 2. Tương thích ngược: legacy raw audio payload (WAV/MP3)
                if len(raw_payload) < 12:
                    safe_print(f"[Audio Service] Bỏ qua legacy payload quá ngắn ({len(raw_payload)} bytes).")
                    return
                # Kiểm tra magic bytes MP3 (ID3 hoặc MPEG frame sync) hoặc WAV (RIFF)
                is_mp3 = raw_payload.startswith(b"ID3") or (
                    len(raw_payload) > 1 and raw_payload[0] == 0xFF and (raw_payload[1] & 0xE0) == 0xE0
                )
                is_wav = raw_payload.startswith(b"RIFF")
                if not (is_mp3 or is_wav):
                    safe_print(f"[Audio Service] Bỏ qua payload không xác định (không phải JSON, MP3 hay WAV).")
                    return
                audio_bytes = raw_payload
                message_id = None
                turn_id = ""

            size_b = len(audio_bytes)
            msg_tag = f"message_id={message_id}" if message_id else "legacy raw"
            safe_print(f"[Audio Service] Received {size_b} bytes audio for speaker output ({msg_tag}).")

            # 3. Deduplication + enqueue atomic cho message_id
            #    Mọi trạng thái đã cache (queued/playing/played/failed) đều là terminal cho
            #    lần publish hiện tại: chỉ re-ACK đúng status đã cache, không enqueue lại.
            #    Check + put_nowait + cache update nằm trong cùng dedupe_lock để chống
            #    race giữa các MQTT callback đồng thời (retained/redelivery/reconnect).
            if message_id:
                ack_status = None
                with dedupe_lock:
                    cached_status = dedupe_cache.get(message_id)
                    if cached_status == 'cancelling':
                        return  # Worker acknowledges only after native playback has stopped.
                    if cached_status in {"queued", "playing", "played", "failed", "cancelled"}:
                        ack_status = cached_status
                    elif turn_id and turn_id in cancelled_turns:
                        dedupe_cache[message_id] = "cancelled"
                        max_cache = getattr(config, 'ACK_CACHE_SIZE', 500)
                        if len(dedupe_cache) > max_cache:
                            dedupe_cache.popitem(last=False)
                        ack_status = "cancelled"
                        safe_print(f"[Audio Service] Dropped late packet for cancelled turn_id='{turn_id}' ({msg_tag}).")
                    else:
                        enqueue_item = (message_id, audio_bytes, turn_id) if turn_id else (message_id, audio_bytes)
                        try:
                            playback_queue.put_nowait(enqueue_item)
                        except queue.Full:
                            dedupe_cache[message_id] = "failed"
                            max_cache = getattr(config, 'ACK_CACHE_SIZE', 500)
                            if len(dedupe_cache) > max_cache:
                                dedupe_cache.popitem(last=False)
                            ack_status = "failed"
                            safe_print(f"[Audio Service] Cảnh báo: Playback queue đầy! Bỏ qua packet để bảo vệ bộ nhớ.")
                        else:
                            dedupe_cache[message_id] = "queued"
                            max_cache = getattr(config, 'ACK_CACHE_SIZE', 500)
                            if len(dedupe_cache) > max_cache:
                                dedupe_cache.popitem(last=False)
                            ack_status = "queued"
                            safe_print(f"[Audio Service] Enqueued {size_b} bytes ({msg_tag}) to playback queue (queue size: {playback_queue.qsize()}).")

                # Re-ACK ngoài lock để không giữ lock khi publish MQTT
                if ack_status == "queued":
                    send_ack(client, message_id, "queued")
                elif ack_status == "failed":
                    send_ack(client, message_id, "failed", error="queue_full")
                else:
                    safe_print(f"[Audio Service] Duplicate message_id '{message_id}' (status={ack_status}) detected. Re-sending ACK.")
                    send_ack(client, message_id, ack_status)
            else:
                # Legacy raw payload: không có message_id, không dedupe, enqueue trực tiếp
                try:
                    playback_queue.put_nowait(audio_bytes)
                    safe_print(f"[Audio Service] Enqueued {size_b} bytes ({msg_tag}) to playback queue (queue size: {playback_queue.qsize()}).")
                except queue.Full:
                    safe_print(f"[Audio Service] Cảnh báo: Playback queue đầy! Bỏ qua packet để bảo vệ bộ nhớ.")

        elif msg.topic == config.MQTT_AUDIO_STATUS_TOPIC:
            payload = json.loads(msg.payload.decode("utf-8"))
            safe_print(f"[Audio Service] Status update: {payload}")
            status = str(payload.get("status", "")).strip().lower()
            if status == 'cancel':
                if msg.retain is True:
                    return
                cancel_turn_id = str(payload.get("turn_id", "")).strip()
                if cancel_turn_id:
                    mark_turn_cancelled(cancel_turn_id)
                ids = payload.get('message_ids')
                if (not isinstance(ids, list) or not 1 <= len(ids) <= 500
                        or any(not isinstance(mid, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', mid) for mid in ids)):
                    return
                acknowledgements = []
                with dedupe_lock:
                    for mid in set(ids):
                        cached = dedupe_cache.get(mid)
                        if cached in {'played', 'failed', 'cancelled'}:
                            acknowledgements.append((mid, cached))
                        elif _active_playback[0] == mid:
                            dedupe_cache[mid] = 'cancelling'
                            _active_playback[1].set()
                        else:
                            dedupe_cache[mid] = 'cancelled'
                            acknowledgements.append((mid, 'cancelled'))
                    # ponytail: same bounded 500-ID replay window as audio dedupe;
                    # persist tombstones if delivery can outlive this window.
                    while len(dedupe_cache) > getattr(config, 'ACK_CACHE_SIZE', 500):
                        oldest = next(mid for mid in dedupe_cache if mid != _active_playback[0])
                        del dedupe_cache[oldest]
                for mid, terminal in acknowledgements:
                    send_ack(client, mid, terminal)
                return
            if status in {"thinking", "speaking", "busy", "muted"}:
                with microphone_state_lock:
                    remote_idle = False
                pause_microphone(f"remote status={status}")
            elif status == "idle":
                with microphone_state_lock:
                    remote_idle = True
                if not playback_active.is_set() and playback_queue.empty():
                    schedule_microphone_resume()
        elif msg.topic == getattr(config, "MQTT_AUDIO_CONTROL_TOPIC", "robot/audio/control"):
            handle_audio_control_command(client, msg.payload)
        elif msg.topic == getattr(config, "MQTT_AUDIO_MOTOR_BUSY_TOPIC", "robot/audio/motor_busy"):
            handle_motor_busy_payload(msg.payload)
        elif msg.topic == getattr(config, "MQTT_NAV_MOVING_TOPIC", "robot/navigation/moving"):
            if getattr(msg, "retain", False) is True:
                return
            moving, lease_s = _parse_nav_moving_payload(msg.payload)
            if moving is not None:
                _update_nav_moving_state(moving, lease_s=lease_s)
    except Exception as e:
        safe_print(f"[Audio Service] Error handling MQTT message: {e}")


def should_continue_record_phrase() -> bool:
    """Stop checker for record_phrase: in full-duplex mode, yield immediately when playback starts."""
    if not running or not microphone_enabled.is_set():
        return False
    if is_barge_in_full_duplex() and playback_active.is_set():
        return False
    return True


def microphone_worker(client):
    global running, mic_recorder
    print("[Audio Service] Microphone worker thread started. Listening on INMP441 (I2S)...")
    
    mic_recorder = I2SMicrophoneRecorder()
    mic_recorder._motion_state_provider = _is_nav_moving_active
    mic_recorder._conversation_active_provider = lambda: _CONVERSATION_ACTIVE
    mic_recorder.on_level_sample = lambda rms, floor, speaking: _emit_live_audio_levels(
        mic_rms=rms, floor_rms=floor, vad_speaking=speaking
    )
    while running and not mic_recorder.open_stream():
        print("[Audio Service] Microphone initialization failed; retrying in 3 seconds...")
        time.sleep(3.0)

    if not running:
        mic_recorder.close()
        return

    mic_recorder.calibrate_noise()
    
    base_thr = getattr(config, 'SILENCE_THRESHOLD', 180)
    try:
        thr_val = float(mic_recorder.silence_threshold)
        thresh_type = "base" if thr_val <= float(base_thr) else "adaptive"
        thr_str = str(int(thr_val))
    except (TypeError, ValueError):
        thresh_type = "base"
        thr_str = str(mic_recorder.silence_threshold)
    try:
        nf_str = str(int(float(mic_recorder.noise_floor)))
    except (TypeError, ValueError):
        nf_str = str(mic_recorder.noise_floor)
    print(f"[Audio Service] INMP441 ready. VAD threshold: {thr_str} RMS ({thresh_type}, ambient floor: {nf_str} RMS).")
    print("[Audio Service] Waiting for speech...")
    
    global _noise_tier_estimator, _vad_profile_composer
    _noise_tier_estimator, _vad_profile_composer = _init_noise_tier_runtime(mic_recorder)

    was_paused = False
    prev_nav_active = False

    def _on_idle_rms_sample(rms_val: float, is_bad_chunk: bool) -> None:
        if _noise_tier_estimator is None or _vad_profile_composer is None:
            return
        if _vad_profile_composer.mode == "0":
            return
        new_tier, changed = _noise_tier_estimator.observe(
            rms_val,
            phrase_active=bool(getattr(mic_recorder, "phrase_active", False)),
            playback_active=playback_active.is_set(),
            nav_moving=_is_nav_moving_active(),
            motor_busy=is_motor_busy_active(),
            saturated=bool(is_bad_chunk),
            loopback=bool(getattr(mic_recorder, "loopback_test", False)),
        )
        if not changed:
            return
        _vad_profile_composer.set_tier(new_tier)
        with _AUDIO_CTRL_LOCK:
            _AUDIO_CTRL_STATE["noise_tier"] = new_tier.value
            _AUDIO_CTRL_STATE["noise_p20_dbfs"] = _rms_to_dbfs(_noise_tier_estimator.last_p20)
        if _vad_profile_composer.mode == "1":
            tracker = getattr(mic_recorder, "vad_tracker", None)
            _vad_profile_composer.apply(
                tracker,
                mic_recorder,
                phrase_active=bool(getattr(mic_recorder, "phrase_active", False)),
                ambient_p50=_noise_tier_estimator.last_p50,
            )
            safe_print(
                f"[Audio Service] Environment noise tier -> {new_tier.value.upper()} "
                f"(p20={int(_noise_tier_estimator.last_p20)}, "
                f"threshold={int(getattr(mic_recorder, 'silence_threshold', 0))} RMS, "
                f"ceiling={int(getattr(tracker, 'ceiling', 0)) if tracker else 0})."
            )
        else:
            safe_print(
                f"[Audio Service] [NOISE TIER SHADOW] Would switch -> {new_tier.value.upper()} "
                f"(p20={int(_noise_tier_estimator.last_p20)})."
            )

    if mic_recorder is not None:
        mic_recorder.on_idle_rms_sample = _on_idle_rms_sample

    def _sync_nav_vad_profile():
        nonlocal prev_nav_active
        if mic_recorder is None or getattr(mic_recorder, "loopback_test", False):
            return
        active = _is_nav_moving_active()
        if prev_nav_active and not active and _noise_tier_estimator is not None:
            _noise_tier_estimator.on_nav_stopped()
        prev_nav_active = active

        if getattr(config, "ADAPTIVE_MOTION_VAD", False):
            tracker = getattr(mic_recorder, "vad_tracker", None)
            if tracker is not None:
                # Apply pending Dashboard / NoiseTier updates BEFORE motion state sync (P1-2 fix).
                if _vad_profile_composer is not None:
                    _vad_profile_composer.set_nav_active(active)
                    _vad_profile_composer.apply(
                        tracker,
                        mic_recorder,
                        phrase_active=bool(getattr(mic_recorder, "phrase_active", False)),
                    )
                tracker.set_motion_state(active)
                mic_recorder.noise_floor = tracker.noise_floor
                mic_recorder.silence_threshold = tracker.threshold
            return

        tracker = getattr(mic_recorder, "vad_tracker", None)
        if tracker is None or _vad_profile_composer is None:
            return
        prev_composed_nav = _vad_profile_composer.nav_active
        _vad_profile_composer.set_nav_active(active)
        applied = _vad_profile_composer.apply(
            tracker,
            mic_recorder,
            phrase_active=bool(getattr(mic_recorder, "phrase_active", False)),
        )
        if applied and active != prev_composed_nav:
            if active:
                safe_print(
                    f"[Audio Service] NAV_LISTEN VAD enabled (threshold={int(tracker.threshold)} RMS, "
                    f"margin={int(tracker.margin)}, min_speech={mic_recorder.min_speech_duration:.2f}s)."
                )
            else:
                safe_print(
                    f"[Audio Service] NAV_LISTEN VAD restored to stationary profile "
                    f"(threshold={int(tracker.threshold)} RMS, tier={_vad_profile_composer.tier.value})."
                )

    def _mic_stop_checker() -> bool:
        _sync_nav_vad_profile()
        return should_continue_record_phrase()

    while running:
        try:
            if not microphone_enabled.is_set():
                if not was_paused:
                    _emit_live_audio_levels(mic_rms=0.0, force=True)
                was_paused = True
                microphone_enabled.wait(timeout=0.1)
                continue

            if was_paused:
                mic_recorder.reset_capture_buffer()
                was_paused = False

            _sync_nav_vad_profile()
            if is_barge_in_full_duplex() and playback_active.is_set() and _barge_in_sm is not None:
                # Single mic read loop during playback: feed post-AEC chunks to BargeInStateMachine
                # (never run record_phrase concurrently while speaker is active).
                raw_chunk = mic_recorder.read_chunk() if hasattr(mic_recorder, "read_chunk") else b""
                if raw_chunk:
                    ref_on = bool(pausable_player is not None and pausable_player.ref_active)
                    base_th = float(getattr(mic_recorder, "silence_threshold", 200.0))
                    eff_th = _barge_in_sm.effective_vad_threshold(
                        base_th, ref_active=ref_on, nav_moving=_is_nav_moving_active()
                    )
                    rms_val = mic_recorder.compute_rms(raw_chunk) if hasattr(mic_recorder, "compute_rms") else 0.0
                    acts = _barge_in_sm.feed(raw_chunk, is_speech=(rms_val >= eff_th), ref_active=ref_on)
                    if acts:
                        execute_barge_in_actions(
                            acts,
                            client=client,
                            capture_tail_fn=lambda: mic_recorder.capture_utterance_tail(
                                stop_checker=_mic_stop_checker
                            ),
                        )
                else:
                    time.sleep(0.01)
                continue

            phrase_started_during_motor_busy = False

            def _on_vad_change(active: bool) -> None:
                nonlocal phrase_started_during_motor_busy
                if active and is_motor_busy_active():
                    phrase_started_during_motor_busy = True
                    return
                publish_vad_state(client, active)

            try:
                try:
                    wav_bytes = mic_recorder.record_phrase(
                        stop_checker=_mic_stop_checker,
                        on_vad_change=_on_vad_change,
                    )
                except TypeError:
                    wav_bytes = mic_recorder.record_phrase(stop_checker=_mic_stop_checker)
            finally:
                publish_vad_state(client, False)
            if is_barge_in_full_duplex() and playback_active.is_set():
                # P0: Discard any partial phrase aborted by playback starting; next iteration
                # hands the mic stream directly to BargeInStateMachine (never publish raw WAV).
                continue
            if wav_bytes and should_discard_motor_busy_phrase(phrase_started_during_motor_busy):
                print("[Audio Service] Discarded phrase captured during motor_busy window.")
                continue
            if wav_bytes and running and microphone_enabled.is_set() and _is_mic_publish_enabled():
                size_kb = len(wav_bytes) / 1024.0
                prefix = "[LOOPBACK TEST] " if getattr(config, 'ENABLE_LOOPBACK_TEST', False) else ""
                print(f"[Audio Service] {prefix}Phrase captured ({size_kb:.1f} KB). Publishing to MQTT {config.MQTT_AUDIO_INPUT_TOPIC}...")
                info = client.publish(config.MQTT_AUDIO_INPUT_TOPIC, wav_bytes, qos=1)
                info.wait_for_publish(timeout=3.0)
                print(f"[Audio Service] {prefix}Successfully published audio packet ({size_kb:.1f} KB) to MQTT AI Server.")
            elif wav_bytes:
                print("[Audio Service] Discarded phrase captured while microphone was being muted.")
        except Exception as err:
            print(f"[Audio Service] Mic worker error: {err}")
            time.sleep(1.0)
            
    mic_recorder.close()

def _acquire_singleton_lock():
    """Acquire a nonblocking exclusive lock on a file beside main.py.

    Returns the open file handle on success, or None if another process
    already holds the lock. Imported lazily so Windows test imports stay safe.
    """
    try:
        import fcntl
    except ImportError:
        return None
    import os
    lock_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".audio_service.lock")
    try:
        lock_file = open(lock_path, "a+")
    except Exception as e:
        print(f"[Audio Service] Cannot open lock file {lock_path}: {e}")
        return None
    try:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print(f"[Audio Service] Another Audio_service instance already holds {lock_path}; exiting.")
        try:
            lock_file.close()
        except Exception:
            pass
        return None
    return lock_file


def main():
    global running, speaker_player
    print("=" * 68)
    print("  AUDIO SERVICE - RASPBERRY PI 5 (INMP441 & MAX98357A I2S)")
    print("  ALSA: sndrpigooglevoi channel 0 -> 16 kHz mono -> Mic Boost 10 dB")
    if getattr(config, 'ENABLE_LOOPBACK_TEST', False):
        print("  *** EXPLICIT ACOUSTIC LOOPBACK TEST MODE (ADAM_AUDIO_LOOPBACK_TEST=1) ***")
    print("=" * 68)

    lock_file = _acquire_singleton_lock()
    if lock_file is None:
        return

    speaker_player = I2SSpeakerPlayer()
    speaker_player.on_playback_level = lambda rms: _emit_live_audio_levels(
        spk_rms=rms, force=(rms <= 1.0)
    )
    setup_barge_in_from_config()

    # Initialize the MQTT client.
    try:
        from paho.mqtt.enums import CallbackAPIVersion
        client = mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2)
    except Exception:
        client = mqtt.Client()

    client.on_connect = on_connect
    client.on_message = on_message

    try:
        client.connect(config.MQTT_BROKER, config.MQTT_PORT, 60)
    except Exception as e:
        print(f"[Audio Service] Critical error: Cannot connect to Mosquitto Broker: {e}")
        try:
            lock_file.close()
        except Exception:
            pass
        return

    # Start network loop BEFORE starting worker threads so MQTT can receive messages
    client.loop_start()

    # Start the playback worker thread.
    playback_thread = threading.Thread(target=playback_worker, args=(client,), daemon=True)
    playback_thread.start()

    # Start the microphone capture worker.
    mic_thread = threading.Thread(target=microphone_worker, args=(client,), daemon=True)
    mic_thread.start()

    # Spec §6.2: 5s retained heartbeat on robot/audio/control/state
    hb_thread = threading.Thread(target=_audio_control_heartbeat_loop, name="audio-ctrl-hb", daemon=True)
    hb_thread.start()

    print("[Audio Service] Audio Service is up and running. Press Ctrl+C to exit.")
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\n[Audio Service] Stopping Audio Service...")
    finally:
        running = False
        try:
            client.loop_stop()
        except Exception:
            pass
        try:
            client.disconnect()
        except Exception:
            pass
        if playback_thread.is_alive():
            playback_thread.join(timeout=3.0)
        if speaker_player:
            speaker_player.close()
        try:
            lock_file.close()
        except Exception:
            pass
        print("[Audio Service] Stopped successfully.")

if __name__ == "__main__":
    main()
