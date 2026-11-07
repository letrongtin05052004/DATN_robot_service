#!/usr/bin/env python3
"""Install the INMP441 ALSA configuration for Raspberry Pi 5 using the symbolic ALSA card ID sndrpigooglevoi."""

import argparse
import os
import shutil
import subprocess
import sys

try:
    import pwd
except ImportError:
    pwd = None


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ASOUND_SOURCE = os.path.join(SCRIPT_DIR, "asound.conf")
SERVICE_SOURCE = os.path.join(SCRIPT_DIR, "alsa-mic-init.service")
AUDIO_SERVICE_SOURCE = os.path.join(SCRIPT_DIR, "audio-service.service")
SYSTEM_ASOUND = "/etc/asound.conf"
SYSTEM_SERVICE = "/etc/systemd/system/alsa-mic-init.service"
SYSTEM_AUDIO_SERVICE = "/etc/systemd/system/audio-service.service"


def is_root():
    """Return True if running as root user."""
    return hasattr(os, "geteuid") and os.geteuid() == 0


def command_user_home():
    """Return the invoking user's home directory, including when called via sudo."""
    sudo_user = os.environ.get("SUDO_USER")
    if is_root() and sudo_user and pwd:
        try:
            return pwd.getpwnam(sudo_user).pw_dir
        except (KeyError, AttributeError):
            pass
    return os.path.expanduser("~")


def install_user_config():
    """Install the ALSA configuration in the invoking user's home directory."""
    destination = os.path.join(command_user_home(), ".asoundrc")
    try:
        shutil.copyfile(ASOUND_SOURCE, destination)
        print(f"[Setup ALSA] Installed {destination}")
        return True
    except OSError as exc:
        print(f"[Setup ALSA] Failed to install user config {destination}: {exc}")
        return False


def stop_conflicting_services():
    """Stop audio-service temporarily so the ALSA capture hardware can be tested/initialized."""
    if is_root():
        subprocess.run(["systemctl", "stop", "audio-service.service"], check=False)


def install_system_files():
    """Install system-wide ALSA and systemd files when running as root."""
    if not is_root():
        print("[Setup ALSA] System files were not installed because root access is required.")
        print(f"  sudo cp {ASOUND_SOURCE} {SYSTEM_ASOUND}")
        print(f"  sudo cp {SERVICE_SOURCE} {SYSTEM_SERVICE}")
        print(f"  sudo cp {AUDIO_SERVICE_SOURCE} {SYSTEM_AUDIO_SERVICE}")
        print("  sudo systemctl daemon-reload")
        print("  sudo systemctl enable --now alsa-mic-init.service")
        print("  sudo systemctl enable --now audio-service.service")
        return False

    try:
        shutil.copyfile(ASOUND_SOURCE, SYSTEM_ASOUND)
        shutil.copyfile(SERVICE_SOURCE, SYSTEM_SERVICE)
        shutil.copyfile(AUDIO_SERVICE_SOURCE, SYSTEM_AUDIO_SERVICE)
        subprocess.run(["systemctl", "daemon-reload"], check=True)
        subprocess.run(
            ["systemctl", "enable", "--now", "alsa-mic-init.service"],
            check=True,
        )
        subprocess.run(
            ["systemctl", "enable", "--now", "audio-service.service"],
            check=True,
        )
        subprocess.run(
            ["systemctl", "restart", "audio-service.service"],
            check=True,
        )
        print(f"[Setup ALSA] Installed {SYSTEM_ASOUND}")
        print(f"[Setup ALSA] Installed {SYSTEM_SERVICE}")
        print(f"[Setup ALSA] Installed {SYSTEM_AUDIO_SERVICE}")
        return True
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"[Setup ALSA] Failed to install system files: {exc}")
        return False


def initialize_microphone():
    """Create the softvol control and set a conservative microphone gain."""
    capture_command = [
        "arecord",
        "-D",
        "boosted_mic",
        "-c",
        "1",
        "-r",
        "16000",
        "-f",
        "S16_LE",
        "-d",
        "1",
        "/dev/null",
    ]
    try:
        capture = subprocess.run(capture_command, capture_output=True, text=True)
        if capture.returncode != 0:
            print(f"[Setup ALSA] arecord initialization failed: {capture.stderr.strip()}")
            return False

        gain = subprocess.run(
            ["amixer", "-c", "sndrpigooglevoi", "sset", "Mic Boost", "10dB"],
            capture_output=True,
            text=True,
        )
        if gain.returncode != 0:
            print(f"[Setup ALSA] Unable to set Mic Boost: {gain.stderr.strip()}")
            return False

        print("[Setup ALSA] Microphone initialized at 16 kHz mono with 10 dB gain.")
        return True
    except OSError as exc:
        print(f"[Setup ALSA] Microphone initialization failed: {exc}")
        return False


def create_noise_profile():
    """Record three seconds of silence and create an optional SoX profile."""
    noise_wav = os.path.join(SCRIPT_DIR, "noise_sample.wav")
    noise_profile = os.path.join(SCRIPT_DIR, "noise.prof")
    print("[Setup ALSA] Keep the room silent for the next three seconds.")

    try:
        capture = subprocess.run(
            [
                "arecord",
                "-D",
                "boosted_mic",
                "-c",
                "1",
                "-r",
                "16000",
                "-f",
                "S16_LE",
                "-d",
                "3",
                noise_wav,
            ],
            capture_output=True,
            text=True,
        )
        if capture.returncode != 0:
            print(f"[Setup ALSA] Noise recording failed: {capture.stderr.strip()}")
            return False

        profile = subprocess.run(
            ["sox", noise_wav, "-n", "noiseprof", noise_profile],
            capture_output=True,
            text=True,
        )
        if profile.returncode != 0:
            print(f"[Setup ALSA] Noise profile creation failed: {profile.stderr.strip()}")
            return False

        print(f"[Setup ALSA] Created {noise_profile}")
        return True
    except OSError as exc:
        print(f"[Setup ALSA] Noise profile creation failed: {exc}")
        return False


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--noise-profile",
        action="store_true",
        help="record three seconds of silence and create noise.prof",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    missing_files = [
        path for path in (ASOUND_SOURCE, SERVICE_SOURCE, AUDIO_SERVICE_SOURCE)
        if not os.path.isfile(path)
    ]
    if missing_files:
        for path in missing_files:
            print(f"[Setup ALSA] Missing configuration file: {path}")
        return 1

    if not install_user_config():
        return 1

    stop_conflicting_services()

    if not initialize_microphone():
        return 1

    if is_root():
        if not install_system_files():
            return 1
    else:
        install_system_files()

    if args.noise_profile:
        if not create_noise_profile():
            return 1

    print("[Setup ALSA] Setup complete.")
    print("[Setup ALSA] Verify with: python3 test_mic_record.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
