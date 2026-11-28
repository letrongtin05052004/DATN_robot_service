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

# Install 4 systemd units (base + ai + nav2 + dashboard)
install -m 0644 "$DIR/adam-base.service" /etc/systemd/system/adam-base.service
install -m 0644 "$DIR/adam-ai.service" /etc/systemd/system/adam-ai.service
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

# Install convenient CLI wrapper: `sudo adam-dash start | stop | status`
cat <<'EOF' > /usr/local/bin/adam-dash
#!/usr/bin/env bash
set -euo pipefail
case "${1:-status}" in
  start)
    systemctl start cdt14-dashboard.service
    echo "[ADAM] Đã bật Dashboard + AI ADAM + Base (http://127.0.0.1:8080)."
    ;;
  stop)
    systemctl stop adam-nav2.service cdt14-dashboard.service adam-ai.service adam-base.service
    echo "[ADAM] Đã tắt sạch toàn bộ dịch vụ Laptop."
    ;;
  restart)
    systemctl restart adam-base.service adam-ai.service cdt14-dashboard.service
    echo "[ADAM] Đã khởi động lại Dashboard + AI ADAM + Base."
    ;;
  status)
    systemctl status --no-pager adam-base.service adam-ai.service cdt14-dashboard.service adam-nav2.service || true
    ;;
  *)
    echo "Cách dùng: sudo adam-dash {start|stop|restart|status}"
    exit 1
    ;;
esac
EOF
chmod 0755 /usr/local/bin/adam-dash

systemctl daemon-reload
# Do NOT auto-start on laptop boot (start on demand via `sudo adam-dash start`)
systemctl disable adam-base.service adam-ai.service cdt14-dashboard.service 2>/dev/null || true

echo "[CDT14] Cài xong 4 unit systemd + lệnh tắt 'adam-dash' (không tự chạy lúc mở máy)."
echo "  Khi cần dùng: sudo adam-dash start"
echo "  Khi tắt sạch: sudo adam-dash stop"
echo "  Xem trạng thái: adam-dash status"
