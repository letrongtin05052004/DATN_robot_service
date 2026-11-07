#!/usr/bin/env bash
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
track="${1:-}"
case "$track" in vision|flutter|ollama|ros) ;; *) echo 'Dùng: complete_ubuntu_user_setup.sh vision|flutter|ollama|ros' >&2; exit 2 ;; esac
logs="$root/.ai-flow/artifacts/ubuntu_setup_20261026"
cache="$HOME/.cache/adam-setup"
mkdir -p "$logs" "$cache"
export PATH="$HOME/.local/bin:$PATH"
export LD_LIBRARY_PATH="$HOME/.local/share/adam-system/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export UV_HTTP_TIMEOUT=300 UV_CONCURRENT_DOWNLOADS=3
exec >> "$logs/${track}_setup.log" 2>&1
printf 'RUNNING %s\n' "$(date -Is)" > "$logs/${track}.status"
trap 'result=$?; if (( result == 0 )); then state=PASS; else state=CHANGES_REQUIRED; fi; printf "%s exit=%s %s\n" "$state" "$result" "$(date -Is)" > "$logs/${track}.status"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

download() {
    aria2c -c -x 4 -s 4 --summary-interval=60 --console-log-level=warn \
        --download-result=hide --checksum="sha-256=$3" -d "$cache" -o "$2" "$1"
}

case "$track" in
ros)
    set +u
    source /opt/ros/jazzy/setup.bash
    set -u
    cd "$root/ROS2"
    /usr/bin/rosdep update --rosdistro jazzy
    /usr/bin/rosdep install --from-paths src --ignore-src --rosdistro jazzy -r -y
    /usr/bin/colcon build --symlink-install
    /usr/bin/python3 tests/check_scaffold.py
    /usr/bin/colcon test
    /usr/bin/colcon test-result --verbose
    set +u
    source install/setup.bash
    set -u
    ros2 pkg prefix adam_bringup
    ros2 launch adam_bringup inspect.launch.py --show-args
    ;;
vision)
    cd "$root/Computer_vision_1"
    mkdir -p "$cache/vision-wheels"
    uv pip install --python .venv/bin/python -r requirements.txt \
        -c constraints-ubuntu-cpu.txt --index https://download.pytorch.org/whl/cpu \
        --find-links "$cache/vision-wheels" --index-strategy unsafe-first-match pytest pytest-subtests
    uv pip check --python .venv/bin/python
    .venv/bin/python -m pytest tests -q --junitxml="$logs/vision_pytest.xml"
    .venv/bin/python - <<'PY'
import cv2
import mediapipe
import numpy as np
import torch
try:
    from fer import FER
except ImportError:
    from fer.fer import FER

assert not torch.version.cuda, 'Cần PyTorch CPU'
assert cv2.cvtColor(np.zeros((20, 20, 3), np.uint8), cv2.COLOR_BGR2GRAY).shape == (20, 20)
FER(mtcnn=False)
print('PASS: OpenCV/NumPy, MediaPipe, PyTorch CPU, FER model load')
PY
    uv pip freeze --python .venv/bin/python > "$logs/vision_freeze.txt"
    ;;
flutter)
    archive=flutter_linux_3.35.7-stable.tar.xz
    download "https://storage.googleapis.com/flutter_infra_release/releases/stable/linux/$archive" \
        "$archive" 146df531f9ac6a11a918013c1a70faafc053d4811c8cb69a413fd70748d51c3d
    sdk="$HOME/.local/share/adam-flutter-3.35.7"
    if [[ ! -x "$sdk/flutter/bin/flutter" ]]; then
        mkdir -p "$sdk"
        tar -xf "$cache/$archive" -C "$sdk"
    fi
    if [[ -e "$HOME/.local/bin/flutter" || -L "$HOME/.local/bin/flutter" ]]; then
        [[ "$(readlink -f "$HOME/.local/bin/flutter")" == "$sdk/flutter/bin/flutter" ]]
    else
        ln -s "$sdk/flutter/bin/flutter" "$HOME/.local/bin/flutter"
    fi
    if [[ ! -e "$HOME/.local/bin/dart" && ! -L "$HOME/.local/bin/dart" ]]; then
        ln -s "$sdk/flutter/bin/dart" "$HOME/.local/bin/dart"
    fi
    export FLUTTER_SUPPRESS_ANALYTICS=true DART_SUPPRESS_ANALYTICS=true
    flutter --disable-analytics
    flutter --no-version-check --version
    cd "$root/Adam_face_tablet/apptest"
    flutter --no-version-check pub get
    result=0
    flutter --no-version-check analyze || result=$?
    flutter --no-version-check test --reporter expanded || result=$?
    exit "$result"
    ;;
ollama)
    (ollama show qwen2.5:3b >/dev/null 2>&1 || ollama pull qwen2.5:3b) > "$logs/ollama_pull_qwen.log" 2>&1 &
    qwen_pid=$!
    (ollama show mxbai-embed-large >/dev/null 2>&1 || ollama pull mxbai-embed-large) > "$logs/ollama_pull_embedding.log" 2>&1 &
    embedding_pid=$!
    archive=ollama-linux-amd64.tar.zst
    download "https://github.com/ollama/ollama/releases/download/v0.40.11/$archive" \
        "$archive" 7bedab90dd122661be78798e9f0edf37fccf0cccf2699d2c58ea1a3afdc04b6d
    # RTX 3050/driver 580 đã được nvidia-smi xác nhận; giữ runtime GPU chính thức.
    mkdir -p "$HOME/.local/lib"
    tar --zstd -xf "$cache/$archive" -C "$HOME/.local" lib/ollama
    wait "$qwen_pid"
    wait "$embedding_pid"
    systemctl --user restart adam-ollama.service
    ollama list
    cd "$root/AI ADAM"
    .venv/bin/python - <<'PY'
import hashlib
import json
from pathlib import Path
import socket
import sqlite3
import tempfile
import time
import urllib.request
from langchain_ollama import OllamaEmbeddings
from src import config
from src.db_manager import build_vector_db, calculate_md5, save_hash

def call(path, payload):
    request = urllib.request.Request('http://127.0.0.1:11434' + path,
                                     data=json.dumps(payload).encode(),
                                     headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.load(response)

for attempt in range(30):
    try:
        with urllib.request.urlopen('http://127.0.0.1:11434/api/version', timeout=2):
            break
    except OSError:
        time.sleep(1)
else:
    raise RuntimeError('Ollama chưa sẵn sàng sau restart')
result = call('/api/generate', {'model': 'qwen2.5:3b', 'prompt': 'Say OK.',
                               'stream': False, 'options': {'num_predict': 8}})
assert result.get('response'), result
result = call('/api/embed', {'model': 'mxbai-embed-large', 'input': 'ADAM setup check'})
assert len(result['embeddings'][0]) == 1024
for port in (8008, 8765):
    with socket.socket() as sock:
        if sock.connect_ex(('127.0.0.1', port)) == 0:
            raise RuntimeError('Cần dừng backend trước khi rebuild Chroma')
database = Path(config.SQLITE_DB_PATH)
before = hashlib.sha256(database.read_bytes()).hexdigest()
with tempfile.TemporaryDirectory(prefix='adam-index-') as directory:
    snapshot = Path(directory) / 'knowledge.db'
    with sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True) as source:
        with sqlite3.connect(snapshot) as target:
            source.backup(target)
    index = build_vector_db(str(snapshot), OllamaEmbeddings(model=config.EMBEDDING_MODEL))
    assert index._collection.count() > 0
    print('Chroma documents:', index._collection.count())
assert hashlib.sha256(database.read_bytes()).hexdigest() == before, 'SQLite changed'
save_hash(calculate_md5(database))
print('PASS: Qwen inference, embedding 1024, Chroma index; SQLite preserved')
PY
    ;;
esac
