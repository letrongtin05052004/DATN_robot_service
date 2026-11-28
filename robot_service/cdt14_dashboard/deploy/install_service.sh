#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
UNIT_SRC="$DIR/cdt14-dashboard.service"
UNIT_DST="/etc/systemd/system/cdt14-dashboard.service"

if [[ $EUID -ne 0 ]]; then
  echo "Vui lòng chạy với sudo: sudo $0"
  exit 1
fi

install -m 0644 "$UNIT_SRC" "$UNIT_DST"
systemctl daemon-reload
systemctl enable cdt14-dashboard.service
echo "[CDT14] Đã cài và bật cdt14-dashboard.service."
echo "  Khởi chạy: sudo systemctl restart cdt14-dashboard.service"
echo "  Xem log:   journalctl -u cdt14-dashboard.service -f"
