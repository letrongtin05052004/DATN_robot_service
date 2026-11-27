#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Please run with sudo: sudo bash $0" >&2
  exit 1
fi

install -m 0755 "${SCRIPT_DIR}/pi_health_publisher.py" /usr/local/bin/pi_health_publisher.py
install -m 0644 "${SCRIPT_DIR}/adam-pi-health.service" /etc/systemd/system/adam-pi-health.service

systemctl daemon-reload
systemctl enable --now adam-pi-health.service
systemctl --no-pager --full status adam-pi-health.service
