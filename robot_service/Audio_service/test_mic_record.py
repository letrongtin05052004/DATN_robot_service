import argparse
import os
import subprocess
import time

import numpy as np

import config
from audio_hardware import I2SMicrophoneRecorder, I2SSpeakerPlayer


try:
    import paho.mqtt.client as mqtt
except ImportError:  # pragma: no cover - paho is optional for default runs
    mqtt = None


RECORD_SECONDS = 10
OUTPUT_FILE = "test_record.wav"
PUBLISH_WAIT_TIMEOUT = 5.0


def print_ambient_assessment(recorder):
    noise_floor = float(getattr(recorder, "noise_floor", 0.0))
    threshold = float(getattr(recorder, "silence_threshold", 0.0))
    dbfs = recorder.rms_to_db(noise_floor)
    print("Ambient assessment")
    print(f"  Noise floor RMS : {noise_floor:.1f}")
    print(f"  Noise floor     : {dbfs:.1f} dBFS")
    print(f"  VAD threshold   : {threshold:.1f}")


def record_test_audio(recorder):
    frames = []
    started = time.monotonic()

    print(f"Recording {RECORD_SECONDS} seconds from boosted_mic...")
    print("Keep silent for 3 seconds, speak for 4 seconds, then keep silent.")

    while time.monotonic() - started < RECORD_SECONDS:
        raw_data = recorder.stream.read(config.CHUNK_SIZE, exception_on_overflow=False)
        pcm = recorder.process_input_pcm(raw_data)
        frames.append(pcm)

        rms = recorder.get_rms(pcm)
        normalized = rms / 32768.0
        dbfs = recorder.rms_to_db(rms)
        remaining = max(RECORD_SECONDS - (time.monotonic() - started), 0)
        meter_length = int(min(max((dbfs + 60) / 2, 0), 25))
        meter = "#" * meter_length
        print(
            f"{remaining:4.1f}s remaining | RMS {int(rms):5d} | "
            f"{normalized:.3f} | {dbfs:5.1f} dBFS | [{meter:<25}]",
            end="\r",
        )

    print()
    return frames


def print_metrics(frames):
    samples = np.frombuffer(b"".join(frames), dtype=np.int16).astype(np.float64)
    if samples.size == 0:
        print("No PCM samples were captured.")
        return

    peak = float(np.max(np.abs(samples)) / 32768.0)
    rms = float(np.sqrt(np.mean(samples ** 2)) / 32768.0)
    dc_offset = float(np.mean(samples) / 32768.0)

    print("Capture metrics")
    print(f"  Peak amplitude : {peak:.4f}")
    print(f"  RMS amplitude  : {rms:.4f}")
    print(f"  DC offset      : {dc_offset:.5f}")
    print(f"  Clipping       : {'YES' if peak >= 0.98 else 'no'}")


def print_sox_stats(path):
    try:
        result = subprocess.run(
            ["sox", path, "-n", "stats"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, subprocess.SubprocessError):
        return

    if result.stderr.strip():
        print("\nSoX statistics")
        print(result.stderr.strip())


def publish_wav(wav_bytes):
    """Publish the captured WAV once to robot/audio/input and wait for completion."""
    broker = config.MQTT_BROKER
    port = config.MQTT_PORT
    topic = config.MQTT_AUDIO_INPUT_TOPIC

    print("\nPublishing captured WAV to backend STT...")
    print(f"  Broker : {broker}:{port}")
    print(f"  Topic  : {topic}")
    print(f"  Payload: {len(wav_bytes)} bytes")

    if mqtt is None:
        print("  Result : FAILED (paho-mqtt not installed)")
        return 1

    client = mqtt.Client()
    published = {"done": False, "rc": None}

    def on_publish(_client, _userdata, _mid):
        published["done"] = True

    client.on_publish = on_publish

    try:
        client.connect(broker, port, keepalive=30)
    except Exception as exc:
        print(f"  Result : FAILED (connect error: {exc})")
        return 1

    try:
        client.loop_start()
        info = client.publish(topic, wav_bytes, qos=1)
        published["rc"] = info.rc
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            print(f"  Result : FAILED (publish rc={info.rc})")
            return 1

        deadline = time.monotonic() + PUBLISH_WAIT_TIMEOUT
        while not published["done"] and time.monotonic() < deadline:
            time.sleep(0.05)

        if published["done"]:
            print("  Result : OK (publish acknowledged)")
            return 0

        print("  Result : FAILED (publish not acknowledged before timeout)")
        return 1
    finally:
        client.loop_stop()
        client.disconnect()


def main(argv=None):
    parser = argparse.ArgumentParser(description="INMP441 capture test")
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Publish the captured WAV once to robot/audio/input for backend STT",
    )
    args = parser.parse_args(argv)

    print("=" * 72)
    print("INMP441 CAPTURE TEST - CARD 2, 16 KHZ MONO")
    print("=" * 72)

    recorder = I2SMicrophoneRecorder()
    if not recorder.open_stream():
        print("Unable to open boosted_mic. Run: sudo python3 setup_alsa.py")
        return 1

    try:
        print("Calibrating ambient noise before recording...")
        recorder.calibrate_noise()
        print_ambient_assessment(recorder)
        frames = record_test_audio(recorder)
        wav_bytes = recorder._package_wav(frames)
        if config.ENABLE_NOISE_REDUCTION:
            wav_bytes = recorder.apply_sox_noise_reduction(wav_bytes)
    finally:
        recorder.close()

    with open(OUTPUT_FILE, "wb") as output:
        output.write(wav_bytes)

    print(f"Saved {OUTPUT_FILE} ({os.path.getsize(OUTPUT_FILE) / 1024:.1f} KiB)")
    print_metrics(frames)
    print_sox_stats(OUTPUT_FILE)

    if args.publish:
        return publish_wav(wav_bytes)

    print("\nPlaying the captured WAV...")
    player = I2SSpeakerPlayer()
    try:
        player.play_audio_bytes(wav_bytes)
    finally:
        player.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
