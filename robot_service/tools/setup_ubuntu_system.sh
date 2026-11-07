#!/usr/bin/env bash
set -euo pipefail
project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"

if (( EUID != 0 )); then
    exec sudo bash "$0" "$@"
fi
. /etc/os-release
if [[ "$ID" != ubuntu || "$VERSION_ID" != 24.04 ]]; then
    echo 'Cần Ubuntu 24.04 để dùng cấu hình này.' >&2
    exit 1
fi
apt-get update
if ! dpkg --configure -a; then
    apt-get --fix-broken install -y
fi
if [[ -n "${SUDO_UID:-}" && -n "${SUDO_USER:-}" && -S "/run/user/$SUDO_UID/bus" ]]; then
    user_bus=(runuser -u "$SUDO_USER" -- env "XDG_RUNTIME_DIR=/run/user/$SUDO_UID"
        "DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$SUDO_UID/bus" systemctl --user)
    if "${user_bus[@]}" is-active --quiet adam-mosquitto.service; then
        "${user_bus[@]}" disable --now adam-mosquitto.service
    fi
fi
apt-get install -y git curl ca-certificates python3-venv python3-pip python3-dev \
    build-essential ffmpeg portaudio19-dev alsa-utils libasound2-dev libgl1 \
    libglib2.0-0t64 v4l-utils mosquitto mosquitto-clients sqlite3 \
    clang cmake ninja-build pkg-config libgtk-3-dev liblzma-dev unzip xz-utils zip openjdk-17-jdk-headless
systemctl enable --now mosquitto

if [[ "${1:-}" == --ros ]]; then
    apt-get install -y software-properties-common
    add-apt-repository -y universe
    source_deb="$(mktemp --suffix=.deb)"
    trap 'rm -f -- "$source_deb"' EXIT
    # Nguồn chính thức: ros2_documentation/jazzy/Installation/_Apt-Repositories.rst.
    python3 - "$source_deb" <<'PY'
import json
import sys
import urllib.request

url = 'https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest'
with urllib.request.urlopen(url, timeout=60) as response:
    release = json.load(response)
asset = next(a for a in release['assets']
             if a['name'].startswith('ros2-apt-source_')
             and a['name'].endswith('.noble_all.deb'))
urllib.request.urlretrieve(asset['browser_download_url'], sys.argv[1])
PY
    dpkg -i "$source_deb"
    apt-get update
    apt-get install -y ros-jazzy-desktop ros-dev-tools
    if [[ ! -f /etc/ros/rosdep/sources.list.d/20-default.list ]]; then
        rosdep init
    fi
    if [[ -n "${SUDO_USER:-}" ]]; then
        runuser -u "$SUDO_USER" -- bash "$project_dir/tools/complete_ubuntu_user_setup.sh" ros
    fi
fi
