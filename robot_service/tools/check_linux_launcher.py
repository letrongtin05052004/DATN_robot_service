#!/usr/bin/env python3
"""Chạy: python3 tools/check_linux_launcher.py (không khởi động robot thật)."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile

source = Path(__file__).resolve().parents[1] / 'start_backend.sh'
with tempfile.TemporaryDirectory(prefix='adam-launcher-') as directory:
    root = Path(directory)
    shutil.copy2(source, root / source.name)
    backend = root / 'AI ADAM'
    (backend / '.venv/bin').mkdir(parents=True)
    (backend / '.venv/bin/python').symlink_to(sys.executable)
    (backend / 'robot_backend.py').write_text(
        'import os, sys\n'
        'assert os.getcwd().endswith("AI ADAM")\n'
        'assert os.environ["PYTHONUNBUFFERED"] == "1"\n'
        'assert os.environ["MQTT_BROKER_IP"] == "127.0.0.42"\n'
        'assert sys.argv[1:] == ["--probe", "argument with spaces"]\n'
        'print("fake backend PASS")\n'
    )
    env = dict(os.environ, MQTT_BROKER_IP='127.0.0.42')
    command = ['bash', str(root / source.name), '--probe', 'argument with spaces']
    result = subprocess.run(command, cwd='/tmp', env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert 'fake backend PASS' in result.stdout
    with socket.socket() as occupied:
        occupied.bind(('0.0.0.0', 8765))
        occupied.listen()
        result = subprocess.run(command, env=env, capture_output=True, text=True)
        assert result.returncode != 0
        assert '8765' in result.stderr
print('PASS: launcher cwd, environment, arguments, occupied port')
