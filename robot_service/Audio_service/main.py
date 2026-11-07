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


def _is_nav_moving_active(now_mono=None) -> bool:
    mono = float(time.monotonic() if now_mono is None else now_mono)
    with _nav_state_lock:
        return mono < _nav_moving_until_mono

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


def pause_microphone(reason):
    """Immediately stop VAD capture and invalidate pending resume timers."""
    global microphone_resume_generation
    with microphone_state_lock:
        microphone_resume_generation += 1
        microphone_enabled.clear()
    print(f"[Audio Service] Microphone muted: {reason}")


def schedule_microphone_resume():
    """Resume capture only after playback is done, queue is drained, and remote is idle."""
    global microphone_resume_generation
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
        nav_topic = getattr(config, "MQTT_NAV_MOVING_TOPIC", "robot/navigation/moving")
        if nav_topic:
            client.subscribe(nav_topic, qos=0)
        print(f"[Audio Service] Subscribed to topic: {config.MQTT_AUDIO_OUTPUT_TOPIC} (QoS 1)")
    else:
        print(f"[Audio Service] MQTT connection failed with code {rc}")

def playback_worker(client=None):
    """Worker luồng riêng phát tuần tự từng packet âm thanh, không chặn MQTT loop."""
    global running, speaker_player, playback_queue, remote_idle, _MQTT_CLIENT, _active_playback
    seq = 0
    while running or not playback_queue.empty():
        try:
            item = playback_queue.get(timeout=0.2)
        except queue.Empty:
            continue

        if isinstance(item, tuple):
            message_id, payload = item
        else:
            message_id, payload = None, item

        cancel_event = threading.Event()
        with dedupe_lock:
            if message_id and dedupe_cache.get(message_id) == 'cancelled':
                cancel_event.set()
            _active_playback = (message_id, cancel_event)
        seq += 1
        msg_tag = f"message_id={message_id}" if message_id else "legacy raw"
        print(f"[Audio Service] [seq={seq}] Starting playback for {len(payload)} bytes ({msg_tag})...")
        pause_microphone(f"speaker playback seq={seq}")
        playback_active.set()
        active_client = client or _MQTT_CLIENT
        try:
            if cancel_event.is_set():
                continue
            if speaker_player is not None:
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
            playback_queue.task_done()
            if playback_queue.empty():
                playback_active.clear()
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
                    else:
                        enqueue_item = (message_id, audio_bytes)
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
        elif msg.topic == getattr(config, "MQTT_NAV_MOVING_TOPIC", "robot/navigation/moving"):
            if getattr(msg, "retain", False) is True:
                return
            moving, lease_s = _parse_nav_moving_payload(msg.payload)
            if moving is not None:
                _update_nav_moving_state(moving, lease_s=lease_s)
    except Exception as e:
        safe_print(f"[Audio Service] Error handling MQTT message: {e}")


def microphone_worker(client):
    global running, mic_recorder
    print("[Audio Service] Microphone worker thread started. Listening on INMP441 (I2S)...")
    
    mic_recorder = I2SMicrophoneRecorder()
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
    
    was_paused = False
    nav_vad_applied = False
    baseline_vad = None

    def _sync_nav_vad_profile():
        nonlocal nav_vad_applied, baseline_vad
        if mic_recorder is None or getattr(mic_recorder, "loopback_test", False):
            return
        tracker = getattr(mic_recorder, "vad_tracker", None)
        if tracker is None:
            return
        active = _is_nav_moving_active()
        if active and not nav_vad_applied:
            baseline_vad = (
                float(tracker.base_threshold),
                float(tracker.margin),
                float(mic_recorder.min_speech_duration),
            )
            tracker.base_threshold = max(
                float(baseline_vad[0]),
                float(getattr(config, "NAV_SILENCE_THRESHOLD", 280)),
            )
            tracker.margin = max(
                float(baseline_vad[1]),
                float(getattr(config, "NAV_VAD_NOISE_MARGIN", 120)),
            )
            tracker.threshold = compute_vad_threshold(
                tracker.noise_floor,
                base_threshold=tracker.base_threshold,
                multiplier=tracker.multiplier,
                margin=tracker.margin,
                ceiling=tracker.ceiling,
            )
            mic_recorder.silence_threshold = tracker.threshold
            mic_recorder.min_speech_duration = max(
                float(baseline_vad[2]),
                float(getattr(config, "NAV_MIN_SPEECH_DURATION", 0.40)),
            )
            nav_vad_applied = True
            safe_print(
                f"[Audio Service] NAV_LISTEN VAD enabled (threshold={int(tracker.threshold)} RMS, "
                f"margin={int(tracker.margin)}, min_speech={mic_recorder.min_speech_duration:.2f}s)."
            )
        elif (not active) and nav_vad_applied and baseline_vad is not None:
            tracker.base_threshold, tracker.margin, mic_recorder.min_speech_duration = baseline_vad
            tracker.threshold = compute_vad_threshold(
                tracker.noise_floor,
                base_threshold=tracker.base_threshold,
                multiplier=tracker.multiplier,
                margin=tracker.margin,
                ceiling=tracker.ceiling,
            )
            mic_recorder.silence_threshold = tracker.threshold
            nav_vad_applied = False
            safe_print(
                f"[Audio Service] NAV_LISTEN VAD restored to stationary profile "
                f"(threshold={int(tracker.threshold)} RMS)."
            )

    def _mic_stop_checker() -> bool:
        _sync_nav_vad_profile()
        return bool(running and microphone_enabled.is_set())

    while running:
        try:
            if not microphone_enabled.is_set():
                was_paused = True
                microphone_enabled.wait(timeout=0.1)
                continue

            if was_paused:
                mic_recorder.reset_capture_buffer()
                was_paused = False

            _sync_nav_vad_profile()
            wav_bytes = mic_recorder.record_phrase(
                stop_checker=_mic_stop_checker
            )
            if wav_bytes and running and microphone_enabled.is_set():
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
