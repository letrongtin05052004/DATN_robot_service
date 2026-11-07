# Audio Service for Raspberry Pi 5

This service captures an INMP441 microphone from ALSA card 2 and publishes
16 kHz mono WAV packets for speech recognition over MQTT. It also plays audio
received over MQTT through a MAX98357A amplifier.

## Audio pipeline

```text
INMP441 card 2, device 0 (48 kHz, stereo, S32_LE)
  -> dsnoop (period 256, buffer 4096)
  -> route (physical channel 0 only)
  -> softvol (10 dB initial gain)
  -> ALSA plug conversion (16 kHz, mono, S16_LE)
  -> PyAudio / VAD / WAV
  -> MQTT robot/audio/input
```

Physical channel 1 is never mixed into the capture stream. Python does not use
sample-skipping decimation and does not subtract a separate DC mean from every
chunk.

## Install dependencies

```bash
sudo apt update
sudo apt install -y python3-pyaudio python3-numpy python3-paho-mqtt \
  alsa-utils sox libsox-fmt-all ffmpeg
```

## Install ALSA configuration and systemd services

Run from the project directory:

```bash
sudo python3 setup_alsa.py
```

The installer writes:

- `~/.asoundrc` for the user that invoked `sudo`.
- `/etc/asound.conf`.
- `/etc/systemd/system/alsa-mic-init.service`.
- `/etc/systemd/system/audio-service.service`.

It then enables and starts both services (`alsa-mic-init.service` first, then `audio-service.service`) and sets `Mic Boost` to 10 dB.

Verify the installation:

```bash
arecord -L | grep -A2 boosted_mic
amixer -c 2 sget 'Mic Boost'
sudo systemctl status alsa-mic-init.service
sudo systemctl status audio-service.service
```

## Service lifecycle and logs

To inspect service status:

```bash
sudo systemctl status audio-service.service
```

To view live service logs:

```bash
journalctl -u audio-service.service -f
```

To view logs for the current boot:

```bash
journalctl -u audio-service.service -b --no-pager
```

To restart or stop the service:

```bash
sudo systemctl restart audio-service.service
sudo systemctl stop audio-service.service
```

## Capture test

```bash
python3 test_mic_record.py
```

The test records ten seconds to `test_record.wav`. Remain silent for the first
three seconds, speak for four seconds, and remain silent for the final three
seconds.

For a direct ALSA-only test:

```bash
arecord -D boosted_mic -c 1 -r 16000 -f S16_LE -d 10 direct_test.wav
sox direct_test.wav -n stats
aplay direct_test.wav
```

Check levels in real time:

```bash
python3 check_db.py
```

### Mốc mic ổn định (2026-10-13)

Người dùng nói trực tiếp vào `main.py` trên Pi `192.168.1.121`; service thu qua
`boosted_mic` (16 kHz, mono, PCM16), VAD base `180 RMS`, rồi gửi một WAV qua
`robot/audio/input`. Giữ cấu hình production hiện tại; không tăng gain để bù
cho giọng thử phát qua loa vì nguồn âm này yếu hơn giọng người nói trực tiếp.

| Mẫu giọng người | RMS PCM16 | Peak PCM16 | Clipping |
| --- | ---: | ---: | ---: |
| `test_mic_record.py`, 2026-10-12 22:37 +07 | 914.6 (`-31.08 dBFS`) | 5043 (`-16.26 dBFS`) | 0% |
| `main.py` → MQTT, 2026-10-13 01:12 +07 | 1019.2 (`-30.14 dBFS`) | 8740 (`-11.48 dBFS`) | 0% |

Mức RMS của `main.py` cao hơn mẫu tay `11.4%`, vẫn cách clipping đáng kể.
Lượt live dài `11.072 s`, có `6.3 s` speech active; Pi nhận và phát hai
segment trả lời với ACK `played`. Đây là baseline **đường mic**, không phải
`PASS` cho transcript STT, nội dung trả lời hoặc phụ đề tablet.

- WAV gốc: `../artifacts/test_record_pi_manual_20261012.wav` (SHA-256
  `75ba546a1075496418e462ea7a5a609fe751d425f333506665a3fb62ae16d2bb`).
- WAV live: `../artifacts/user_live_20261013.wav` (SHA-256
  `e65f428758aaa32994dbf6a67d7244a277911a72a7ab089a0a74514af0f6038a`).
- Log Pi: `../artifacts/user_live_20261013_journal.log`; phân tích và giới hạn:
  `../docs/unclipping.md`.

Các WAV hiện là file local chưa được Git theo dõi; log `.log` bị `.gitignore`
bỏ qua. Sao lưu chúng nếu cần đối chiếu sau khi chuyển máy hoặc dọn workspace.

Khi mic có bug, đối chiếu device/format, ambient noise, VAD và RMS/peak/clipping
trên **giọng người cùng vị trí** trước khi đổi gain. Đọc
`journalctl -u audio-service -b --no-pager` và đo WAV bằng
`sox <file.wav> -n stats`.
Không chạy `test_mic_record.py` cùng lúc với `audio-service` vì tranh mic;
test ghi đè `test_record.wav` trong thư mục làm việc.

Start with 10 dB gain. Reduce it to 6 dB if silence is louder than approximately
-35 dBFS or if speech approaches clipping:

```bash
amixer -c 2 sset 'Mic Boost' 6dB
```

## Optional noise profile

Hardware routing and gain should be corrected before enabling noise reduction.
To create a SoX profile:

```bash
sudo python3 setup_alsa.py --noise-profile
```

## Adaptive VAD and Noise Floor Tracking

The service employs an adaptive Voice Activity Detector (VAD) designed to operate reliably in dynamic acoustic environments:

- **Robust Startup Calibration**: Discards initial I²S clock transients (`VAD_CALIBRATION_SETTLE_CHUNKS = 15`) and computes the initial noise floor using median statistics (`VAD_CALIBRATION_CHUNKS = 30`) to reject transient outliers.
- **Dynamic Safety Threshold**: VAD threshold is guaranteed to always remain safely above the estimated noise floor (`threshold >= noise_floor + VAD_NOISE_MARGIN`). Ceiling limits are constrained so they cannot pull the threshold below the ambient floor.
- **Idle Adaptation**: When no phrase is active, the noise floor adapts with asymmetric attack/release smoothing (`VAD_ADAPT_ALPHA_UP = 0.02`, `VAD_ADAPT_ALPHA_DOWN = 0.05`), allowing the threshold to track slow ambient shifts without learning speech into noise.
- **Speech-Start Debounce & Candidate Window**: Requires `VAD_SPEECH_START_CHUNKS` (default 3 consecutive chunks) exceeding the threshold before declaring speech onset. Elevated chunks are analyzed for dynamic energy variation (`VAD_MIN_SPEECH_VARIATION = 0.05`, `VAD_MIN_SPEECH_SPREAD = 10.0 RMS`); constant/steady elevated noise (such as fans or electrical hum turning on) is classified as a new noise floor and adapted into the threshold rather than falsely triggering phrases. Short clicks and noise bursts are rejected while preserving pre-roll audio.

## Run the service manually (for debugging)

If running without systemd:

```bash
python3 main.py
```

MQTT defaults:

- Broker: `localhost:1883`
- Microphone output: `robot/audio/input`
- Speaker input: `robot/audio/output`
- Status: `robot/audio/status`

## Hardware checks

- INMP441 `L/R` must be tied to GND for physical channel 0; do not leave it floating.
- Keep BCLK, WS, and SD wires short.
- Use a shared ground between the microphone, amplifier, and Raspberry Pi.
- Place a 100 nF decoupling capacitor close to the INMP441 power pins.
- This configuration intentionally uses ALSA card 2. Recheck `arecord -l` if the
  USB or audio hardware layout changes.
