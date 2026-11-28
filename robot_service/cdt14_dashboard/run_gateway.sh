#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

if [[ ! -f "$DIR/cdt14.toml" ]]; then
  echo "[CDT14] Creating default cdt14.toml (chmod 0600)..."
  PYTHONPATH="$DIR/.." "$DIR/.venv/bin/python" -m cdt14_dashboard.hashpw --init-default "$DIR/cdt14.toml"
fi

export PYTHONPATH="$DIR/..:${PYTHONPATH:-}"
export CDT14_MOCK="${CDT14_MOCK:-1}"
if [[ -z "${CDT14_INTERNAL_TOKEN:-}" && -f "$DIR/var/.internal_token" ]]; then
  export CDT14_INTERNAL_TOKEN="$(cat "$DIR/var/.internal_token")"
fi

if [[ "$CDT14_MOCK" == "0" && -f /opt/ros/jazzy/setup.bash ]]; then
  set +u
  source /opt/ros/jazzy/setup.bash
  set -u
fi

exec "$DIR/.venv/bin/uvicorn" cdt14_dashboard.app:app \
  --host "${CDT14_HOST:-0.0.0.0}" \
  --port "${CDT14_PORT:-8080}" \
  --workers 1 \
  "$@"
