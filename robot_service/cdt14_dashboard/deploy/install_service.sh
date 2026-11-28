#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PKG_DIR="$(cd -- "$DIR/.." && pwd)"
VAR_DIR="$PKG_DIR/var"

if [[ $EUID -ne 0 ]]; then
  echo "Vui lòng chạy với sudo: sudo $0"
  exit 1
fi

# Ensure var/ and chmod 0600 secrets exist
install -d -m 0700 -o tinle -g tinle "$VAR_DIR"
if [[ ! -f "$VAR_DIR/.internal_token" ]]; then
  openssl rand -hex 32 > "$VAR_DIR/.internal_token"
  chown tinle:tinle "$VAR_DIR/.internal_token"
fi
chmod 0600 "$VAR_DIR/.internal_token"

if [[ ! -f "$VAR_DIR/service.env" ]]; then
  cp "$DIR/service.env.example" "$VAR_DIR/service.env"
  chown tinle:tinle "$VAR_DIR/service.env"
  chmod 0600 "$VAR_DIR/service.env"
  echo "[CDT14] Đã tạo $VAR_DIR/service.env — hãy kiểm tra IP LAN Pi 5 & ROS_DOMAIN_ID."
fi

# Install 3-tier systemd units
install -m 0644 "$DIR/adam-base.service" /etc/systemd/system/adam-base.service
install -m 0644 "$DIR/adam-nav2.service" /etc/systemd/system/adam-nav2.service
install -m 0644 "$DIR/cdt14-dashboard.service" /etc/systemd/system/cdt14-dashboard.service

# Allow user tinle (cdt14-dashboard.service) to start/stop ONLY adam-nav2.service via polkit
install -d -m 0755 /etc/polkit-1/rules.d
cat <<'EOF' > /etc/polkit-1/rules.d/50-cdt14-adam-nav2.rules
polkit.addRule(function(action, subject) {
    if (action.id == "org.freedesktop.systemd1.manage-units" &&
        action.lookup("unit") == "adam-nav2.service" &&
        subject.user == "tinle") {
        return polkit.Result.YES;
    }
});
EOF
chmod 0644 /etc/polkit-1/rules.d/50-cdt14-adam-nav2.rules

systemctl daemon-reload
systemctl enable adam-base.service cdt14-dashboard.service
echo "[CDT14] Đã cài xong 3 tầng systemd (adam-base, adam-nav2, cdt14-dashboard) + polkit."
echo "  Khởi chạy: sudo systemctl restart adam-base.service cdt14-dashboard.service"
echo "  Xem log:   journalctl -u cdt14-dashboard.service -u adam-nav2.service -f"
