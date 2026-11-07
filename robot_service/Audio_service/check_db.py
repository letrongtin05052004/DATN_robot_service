import time

import config
from audio_hardware import I2SMicrophoneRecorder


def classify_level(rms_float):
    if 0.01 <= rms_float <= 0.05:
        return "Noise floor"
    if rms_float < 0.08:
        return "Low level"
    if rms_float <= 0.45:
        return "Speech"
    if rms_float <= 0.85:
        return "Loud speech"
    return "Clipping"


def main():
    print("=" * 88)
    print("INMP441 REAL-TIME RMS AND DBFS TEST")
    print("Device: boosted_mic | Card: 2 | Stream: 16 kHz mono S16_LE")
    print("=" * 88)

    recorder = I2SMicrophoneRecorder()
    if not recorder.open_stream():
        print("[Test DB] Unable to open boosted_mic.")
        return 1

    print("[Test DB] Press Ctrl+C to stop.\n")
    print(f"{'Time':<10} | {'RMS':<10} | {'Normalized':<12} | {'dBFS':<9} | {'State':<14} | Meter")

    started = time.monotonic()
    try:
        while True:
            raw_data = recorder.stream.read(config.CHUNK_SIZE, exception_on_overflow=False)
            pcm = recorder.process_input_pcm(raw_data)
            rms = recorder.get_rms(pcm)
            normalized = rms / 32768.0
            dbfs = recorder.rms_to_db(rms)
            state = classify_level(normalized)
            meter_length = int(min(max((dbfs + 60) / 2, 0), 25))
            meter = "#" * meter_length
            elapsed = time.monotonic() - started
            print(
                f"{elapsed:7.1f}s | {int(rms):<10} | {normalized:<12.3f} | "
                f"{dbfs:5.1f} dB | {state:<14} | [{meter:<25}]",
                end="\r",
            )
    except KeyboardInterrupt:
        print("\n\n[Test DB] Test stopped.")
    finally:
        recorder.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
