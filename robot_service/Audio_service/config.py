import os

# MQTT broker
MQTT_BROKER = "localhost"
MQTT_PORT = 1883

# MQTT audio topics
MQTT_AUDIO_INPUT_TOPIC = "robot/audio/input"
MQTT_AUDIO_OUTPUT_TOPIC = "robot/audio/output"
MQTT_AUDIO_STATUS_TOPIC = "robot/audio/status"
MQTT_AUDIO_ACK_TOPIC = "robot/audio/ack"
MQTT_AUDIO_CONTROL_TOPIC = "robot/audio/control"
MQTT_AUDIO_CONTROL_STATE_TOPIC = "robot/audio/control/state"
MQTT_AUDIO_BARGE_IN_TOPIC = os.getenv("MQTT_AUDIO_BARGE_IN_TOPIC", "robot/audio/barge_in")
MQTT_AUDIO_VAD_TOPIC = os.getenv("MQTT_AUDIO_VAD_TOPIC", "robot/audio/vad")
MQTT_AUDIO_MOTOR_BUSY_TOPIC = os.getenv("MQTT_AUDIO_MOTOR_BUSY_TOPIC", "robot/audio/motor_busy")
ALSA_VOLUME_CONTROL = os.getenv("ADAM_ALSA_VOLUME_CONTROL", "Master")
MQTT_NAV_MOVING_TOPIC = os.getenv("ADAM_AUDIO_NAV_MOVING_TOPIC", "robot/navigation/moving")
ACK_CACHE_SIZE = 500

# ALSA devices
# Use symbolic card ID (sndrpigooglevoi) instead of numeric index so the
# device stays valid across reboots even if card enumeration order changes.
ALSA_INPUT_DEVICE = "boosted_mic"
ALSA_OUTPUT_DEVICE = "plughw:CARD=sndrpigooglevoi,DEV=0"

# PyAudio capture stream. ALSA converts the physical 48 kHz stereo stream to
# 16 kHz mono before delivering samples to Python.
HW_SAMPLE_RATE = 16000
HW_CHANNELS = 1
HW_FORMAT = "S16_LE"

# WAV/STT format
SAMPLE_RATE = 16000
CHANNELS = 1
CHUNK_SIZE = 512
FORMAT_SAMPLE_WIDTH = 2

# Input processing
POP_TRIM_DURATION = 0.10
# SoX noise reduction is opt-in. It is disabled by default so SoX cannot
# zero out low-level live speech. Set ADAM_AUDIO_NOISE_REDUCTION=1 in the
# service environment to explicitly enable it for Pi A/B testing.
ENABLE_NOISE_REDUCTION = os.getenv("ADAM_AUDIO_NOISE_REDUCTION", "0").strip().lower() in ("1", "true", "yes", "on")
# Obsolete: legacy profile was generated from 48 kHz stereo audio and makes
# SoX segfault on 16 kHz mono WAV. Kept only for reference; the recorder now
# builds a per-instance dynamic profile instead. Do not delete the file.
NOISE_PROF_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "noise.prof")
SOX_NOISE_FACTOR = 0.20
MIC_GAIN = 2.5

# Voice activity detection
SILENCE_THRESHOLD = 130
VAD_NOISE_MULTIPLIER = 1.65
VAD_NOISE_MARGIN = 40
VAD_THRESHOLD_CEILING = 1200
VAD_SPEECH_START_CHUNKS = 3
VAD_MIN_SPEECH_VARIATION = 0.05
VAD_MIN_SPEECH_SPREAD = 10.0
VAD_ADAPT_ALPHA_UP = 0.02
VAD_ADAPT_ALPHA_DOWN = 0.05
VAD_CALIBRATION_CHUNKS = 30
VAD_CALIBRATION_SETTLE_CHUNKS = 15
PRE_ROLL_DURATION = 0.5
SILENCE_DURATION = 2.2
IDLE_SILENCE_DURATION = float(os.getenv("ADAM_AUDIO_IDLE_SILENCE_S", "1.0"))
TRAILING_SILENCE_KEEP_S = float(os.getenv("ADAM_AUDIO_TRAILING_SILENCE_KEEP_S", "0.30"))
MIN_SPEECH_DURATION = 0.20
# ponytail: hard 30s ceiling accommodates long speech + tail; upgrade to utterance-aware packetization later.
MAX_SPEECH_DURATION = 30.0

# Navigation motion-aware VAD profile (elevated threshold/margin against motor & wheel noise).
NAV_LISTEN_LEASE_SECONDS = float(os.getenv("ADAM_AUDIO_NAV_LEASE_SECONDS", "3.5"))
NAV_SILENCE_THRESHOLD = int(os.getenv("ADAM_AUDIO_NAV_SILENCE_THRESHOLD", "280"))
NAV_VAD_NOISE_MARGIN = int(os.getenv("ADAM_AUDIO_NAV_VAD_MARGIN", "120"))
NAV_MIN_SPEECH_DURATION = float(os.getenv("ADAM_AUDIO_NAV_MIN_SPEECH_DURATION", "0.40"))

# Adaptive Environment Noise Tier ("0" | "shadow" | "1"; default "1" enables online tiering)
ENV_NOISE_TIER_MODE = os.getenv("ADAM_AUDIO_NOISE_TIER_MODE", "1").strip().lower()
NOISE_TIER_WINDOW_S = float(os.getenv("ADAM_AUDIO_NOISE_TIER_WINDOW_S", "6.0"))
NOISE_TIER_NORMAL_UP_RMS = float(os.getenv("ADAM_AUDIO_NOISE_TIER_NORMAL_UP_RMS", "220.0"))
NOISE_TIER_NORMAL_DOWN_RMS = float(os.getenv("ADAM_AUDIO_NOISE_TIER_NORMAL_DOWN_RMS", "170.0"))
NOISE_TIER_LOUD_UP_RMS = float(os.getenv("ADAM_AUDIO_NOISE_TIER_LOUD_UP_RMS", "550.0"))
NOISE_TIER_LOUD_DOWN_RMS = float(os.getenv("ADAM_AUDIO_NOISE_TIER_LOUD_DOWN_RMS", "420.0"))
NOISE_TIER_ATTACK_S = float(os.getenv("ADAM_AUDIO_NOISE_TIER_ATTACK_S", "2.0"))
NOISE_TIER_RELEASE_S = float(os.getenv("ADAM_AUDIO_NOISE_TIER_RELEASE_S", "2.0"))
NOISE_TIER_MIN_SWITCH_S = float(os.getenv("ADAM_AUDIO_NOISE_TIER_MIN_SWITCH_S", "2.0"))
NOISE_TIER_RELOCATION_DWELL_S = float(os.getenv("ADAM_AUDIO_NOISE_TIER_RELOC_DWELL_S", "0.8"))
NOISE_TIER_POST_TTS_COOLDOWN_S = float(os.getenv("ADAM_AUDIO_NOISE_TIER_POST_TTS_S", "1.0"))
NOISE_TIER_POST_RESET_COOLDOWN_S = float(os.getenv("ADAM_AUDIO_NOISE_TIER_POST_RESET_S", "0.2"))

# State-aware self-adapting motion VAD (default OFF to preserve baseline; enable on Pi 5)
ADAPTIVE_MOTION_VAD = os.getenv("ADAM_AUDIO_ADAPTIVE_MOTION_VAD", "0").strip().lower() in ("1", "true", "yes", "on")
MOVING_VAD_HPF_HZ = float(os.getenv("ADAM_AUDIO_MOVING_HPF_HZ", "250.0"))
MOVING_VAD_HYSTERESIS_S = float(os.getenv("ADAM_AUDIO_MOVING_HYSTERESIS_S", "0.5"))
MOVING_SILENCE_DURATION = float(os.getenv("ADAM_AUDIO_MOVING_SILENCE_S", "1.0"))
MOVING_MAX_RECORD_UNCONFIRMED_S = float(os.getenv("ADAM_AUDIO_MOVING_MAX_UNCONFIRMED_S", "6.0"))
MOVING_MAX_RECORD_SPEECH_S = float(os.getenv("ADAM_AUDIO_MOVING_MAX_SPEECH_S", "10.0"))
VAD_STATIONARY_ESCAPE_S = float(os.getenv("ADAM_AUDIO_STATIONARY_ESCAPE_S", "2.5"))
VAD_STATIONARY_WINDOW_CHUNKS = int(os.getenv("ADAM_AUDIO_STATIONARY_WINDOW_CHUNKS", "25"))

# Hybrid Silero v5 ONNX VAD gate ("0" | "shadow" | "1"; default "0" preserves baseline)
SILERO_VAD_MODE = os.getenv("ADAM_AUDIO_SILERO_VAD", "0").strip().lower()
SILERO_VAD_MODEL_PATH = os.getenv(
    "ADAM_AUDIO_SILERO_MODEL_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "silero_vad.onnx"),
)
SILERO_VAD_IDLE_THRESHOLD = float(os.getenv("ADAM_AUDIO_SILERO_IDLE_THRESHOLD", "0.50"))
SILERO_VAD_MOVING_THRESHOLD = float(os.getenv("ADAM_AUDIO_SILERO_MOVING_THRESHOLD", "0.38"))
SILERO_VAD_CONTINUE_PROB = float(os.getenv("ADAM_AUDIO_SILERO_CONTINUE_PROB", "0.30"))
SILERO_VAD_PRE_STT_PROB = float(os.getenv("ADAM_AUDIO_SILERO_PRE_STT_PROB", "0.45"))
SILERO_VAD_PRE_STT_MIN_SPEECH_S = float(os.getenv("ADAM_AUDIO_SILERO_PRE_STT_MIN_S", "0.25"))

# Explicit acoustic loopback test mode (Pi speaker-to-mic at volume 0.7).
# Opt-in via environment variable; defaults to False (production default unchanged).
ENABLE_LOOPBACK_TEST = os.getenv("ADAM_AUDIO_LOOPBACK_TEST", "0").strip().lower() in ("1", "true", "yes", "on")

# Bounded admission parameters for explicit loopback test mode ONLY.
# In production (ENABLE_LOOPBACK_TEST=False), standard constants above remain in effect.
LOOPBACK_SILENCE_THRESHOLD = 40
LOOPBACK_VAD_NOISE_MULTIPLIER = 1.2
LOOPBACK_VAD_NOISE_MARGIN = 10.0
LOOPBACK_SPEECH_START_CHUNKS = 3
LOOPBACK_MIN_SPEECH_VARIATION = 0.05
LOOPBACK_MIN_SPEECH_SPREAD = 10.0

# Speaker output (software gain; Dashboard 0-100% maps linearly to 0.0..SPEAKER_VOLUME_MAX_BOOST)
# TTS audio sits ~6-10 dB quieter than mastered YouTube music, so allow up to 3.0x with ffmpeg alimiter.
SPEAKER_VOLUME_MAX_BOOST = 3.0
SPEAKER_VOLUME_BOOST = 1.5

# Keep the microphone muted briefly after the final ALSA playback completes so
# that speaker reverberation cannot immediately trigger VAD/STT.
MIC_RESUME_COOLDOWN = 0.10

# Speaker playback retry and timeout
ALSA_PLAYBACK_RETRIES = 2
ALSA_PLAYBACK_RETRY_DELAY = 0.2
ALSA_PLAYBACK_TIMEOUT = 120
FFMPEG_TIMEOUT = 60
DECODED_AUDIO_CACHE_MAX_ITEMS = int(os.getenv("ADAM_AUDIO_DECODE_CACHE_MAX", "16"))
DECODED_AUDIO_CACHE_MAX_BYTES = int(os.getenv("ADAM_AUDIO_DECODE_CACHE_MAX_BYTES", str(512 * 1024)))
PLAYBACK_RETRY_WAIT_TIMEOUT = float(os.getenv("PLAYBACK_RETRY_WAIT_TIMEOUT", "1.8"))
MAX_IN_PLACE_RETRIES = int(os.getenv("MAX_IN_PLACE_RETRIES", "2"))

# Full-duplex Voice Barge-in (ChatGPT Voice Mode) — default 'off' until Pi 5 AEC3 is calibrated.
BARGE_IN_MODE = os.getenv("ADAM_BARGE_IN_MODE", "off").strip().lower()  # off | free_vad | keyword
AEC_OUTPUT_DEVICE = os.getenv("ADAM_AEC_OUTPUT_DEVICE", "").strip()
AEC_INPUT_DEVICE = os.getenv("ADAM_AEC_INPUT_DEVICE", "").strip()
BARGE_IN_PRE_ROLL_MS = int(os.getenv("ADAM_BARGE_IN_PRE_ROLL_MS", "640"))
BARGE_IN_TRIGGER_CHUNKS = int(os.getenv("ADAM_BARGE_IN_TRIGGER_CHUNKS", "4"))
BARGE_IN_BLANKING_S = float(os.getenv("ADAM_BARGE_IN_BLANKING_S", "0.15"))
BARGE_IN_CONFIRM_WINDOW_S = float(os.getenv("ADAM_BARGE_IN_CONFIRM_WINDOW_S", "0.45"))
BARGE_IN_CONFIRM_SPEECH_CHUNKS = int(os.getenv("ADAM_BARGE_IN_CONFIRM_SPEECH_CHUNKS", "5"))
BARGE_IN_RESUME_SILENCE_CHUNKS = int(os.getenv("ADAM_BARGE_IN_RESUME_SILENCE_CHUNKS", "8"))
