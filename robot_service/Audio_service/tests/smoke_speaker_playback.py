import os
import sys
import subprocess
import tempfile

TEST_DIR = os.path.dirname(os.path.abspath(__file__))
SERVICE_DIR = os.path.dirname(TEST_DIR)
if SERVICE_DIR not in sys.path:
    sys.path.insert(0, SERVICE_DIR)

from audio_hardware import I2SSpeakerPlayer


def generate_test_tone(fmt: str, duration_sec: float = 0.4, freq: int = 1000) -> bytes:
    with tempfile.NamedTemporaryFile(suffix=f".{fmt}", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={duration_sec}",
            tmp_path
        ]
        res = subprocess.run(cmd, capture_output=True, timeout=10)
        if res.returncode != 0:
            raise RuntimeError(f"Failed to generate {fmt} fixture: {res.stderr.decode()}")

        with open(tmp_path, "rb") as f:
            data = f.read()
        return data
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def main():
    print("=" * 60)
    print("  AUDIO HARDWARE SPEAKER PLAYBACK SMOKE TEST")
    print("=" * 60)

    player = I2SSpeakerPlayer()

    # 1. Test WAV fixture
    print("\n[Step 1] Generating and playing synthetic WAV fixture (1000Hz sine, 0.4s)...")
    wav_data = generate_test_tone("wav", 0.4, 1000)
    print(f"Generated WAV payload: {len(wav_data)} bytes.")
    res_wav = player.play_audio_bytes(wav_data)
    print(f"WAV playback result: {'PASS' if res_wav else 'FAIL'}")
    assert res_wav, "WAV playback failed"

    # 2. Test MP3 fixture
    print("\n[Step 2] Generating and playing synthetic MP3 fixture (800Hz sine, 0.4s)...")
    mp3_data = generate_test_tone("mp3", 0.4, 800)
    print(f"Generated MP3 payload: {len(mp3_data)} bytes.")
    res_mp3 = player.play_audio_bytes(mp3_data)
    print(f"MP3 playback result: {'PASS' if res_mp3 else 'FAIL'}")
    assert res_mp3, "MP3 playback failed"

    # 3. Test Corrupt payload
    print("\n[Step 3] Testing corrupt payload rejection...")
    corrupt_data = b"RANDOM_CORRUPT_NON_AUDIO_PAYLOAD" * 5
    res_corrupt = player.play_audio_bytes(corrupt_data)
    print(f"Corrupt payload rejected: {'PASS' if not res_corrupt else 'FAIL'}")
    assert not res_corrupt, "Corrupt payload should be rejected with False"

    # 4. Test Empty payload
    print("\n[Step 4] Testing empty payload rejection...")
    res_empty = player.play_audio_bytes(b"")
    print(f"Empty payload rejected: {'PASS' if not res_empty else 'FAIL'}")
    assert not res_empty, "Empty payload should be rejected with False"

    print("\n" + "=" * 60)
    print("  ALL SMOKE CHECKS PASSED SUCCESSFULLY")
    print("=" * 60)


if __name__ == "__main__":
    main()
