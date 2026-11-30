#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd -- "$project_dir/AI ADAM"
python="$PWD/.venv/bin/python"
if [[ ! -x "$python" ]]; then
    echo 'Chưa có AI ADAM/.venv/bin/python. Cần cài môi trường backend trước.' >&2
    exit 1
fi
"$python" - <<'PY'
import socket
import sys

sockets = []
try:
    for port in (8008, 8765):
        sock = socket.socket()
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sockets.append(sock)
        try:
            sock.bind(('0.0.0.0', port))
        except OSError as exc:
            sys.exit(f'Không thể dùng port {port}: {exc}')
finally:
    for sock in sockets:
        sock.close()
PY
export PYTHONUNBUFFERED=1 PYTHONUTF8=1
if [[ -z "${CDT14_INTERNAL_TOKEN:-}" && -f "$project_dir/cdt14_dashboard/var/.internal_token" ]]; then
    export CDT14_INTERNAL_TOKEN="$(cat "$project_dir/cdt14_dashboard/var/.internal_token")"
fi
# robot_backend nạp .env qua src.config; biến môi trường shell được ưu tiên.
exec "$python" robot_backend.py "$@"
