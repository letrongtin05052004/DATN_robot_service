# CDT14 Dashboard — Tài liệu Vận hành 1 Trang (Runbook)

**Hệ thống:** Robot tự hành lễ tân ADAM (IUH — CDT14)  
**Cổng mặc định:** `http://127.0.0.1:8080` (hoặc IP LAN/Tailscale Laptop `:8080`)

---

## 1. Kiến trúc Dịch vụ

| Thiết bị | Dịch vụ | Cổng / Giao thức | Chế độ chạy |
|---|---|---|---|
| **Pi 5** (`100.76.109.87`) | `adam-spine.service` | TCP `:9090`, MQTT | Tự khởi động (`systemd`) |
| **Pi 5** | `mosquitto.service` | MQTT `:1883` | Tự khởi động (`systemd`) |
| **Pi 5** | `adam-pi-health.service` | MQTT `robot/system/pi_health` | Tự khởi động (`systemd`) |
| **Pi 5** | `adam-vision.service` | MJPEG `:8090`, MQTT `robot/vision/detections` | Tự khởi động (`systemd`) |
| **Pi 5** | `audio-service.service` | MQTT `robot/audio/*` (Mic INMP441 + Loa MAX98357A) | Tự khởi động (`systemd`) |
| **Laptop** | `cdt14-dashboard.service` | HTTP/WS `:8080` (FastAPI, 1 worker) | `systemd` (`deploy/install_service.sh`) |
| **Laptop** | AI ADAM (`start_backend.sh`) | HTTP `:8008`, Tablet WS `:8765` | Chạy nền cùng `CDT14_INTERNAL_TOKEN` |
| **Laptop** | Nav2 (`real_navigation.launch.py`) | ROS 2 Jazzy | **Tự bật khi gạt `AUTO`, tự tắt khi gạt `MANUAL`** |
| **Tablet** | App **ADAM Face** | WS `ws://<Laptop-IP>:8765` | Kết nối tự động cùng mạng |

---

## 2. Lệnh Bật / Tắt / Kiểm tra nhanh

### Cài đặt & quản lý `cdt14-dashboard.service` trên Laptop
```bash
# Cài đặt service (chỉ chạy 1 lần)
sudo /home/tinle/DATN/robot_service/cdt14_dashboard/deploy/install_service.sh

# Điều khiển & xem log
sudo systemctl status cdt14-dashboard.service
sudo systemctl restart cdt14-dashboard.service
journalctl -u cdt14-dashboard.service -f
```

### Kiểm tra nhanh tất cả dịch vụ trên Pi 5
```bash
ssh pi5@100.76.109.87 "systemctl is-active adam-spine mosquitto adam-pi-health adam-vision audio-service"
```

---

## 3. Tài khoản & Bảo mật

- **OPERATOR (`CDT14`):** Toàn quyền điều khiển, nhận lease, chuyển `MANUAL`/`AUTO`, lưu Teachpoint, reset E-STOP (giữ 1s), cấu hình Media/AI/Ngân sách.
- **VIEWER (`fmeiuh`):** Chỉ xem telemetry/camera/log và **được phép bấm E-STOP khẩn cấp** (không được reset E-STOP).
- **Đổi mật khẩu trước demo công khai:**
  ```bash
  cd /home/tinle/DATN/robot_service/cdt14_dashboard
  .venv/bin/python -m cdt14_dashboard.hashpw
  # Dán hash Argon2id vào cdt14.toml rồi restart cdt14-dashboard.service
  ```
- **Bí mật (`chmod 0600`, không commit Git):** `var/.internal_token` (chia sẻ giữa Pi 5 Vision, AI ADAM và Dashboard) và `cdt14.toml`.

---

## 4. Quy tắc Chế độ `MANUAL` ↔ `AUTO` & An toàn

- **`MANUAL`:** Toàn bộ stack tự hành Nav2 + `adam_nav_bridge` bị **tắt sạch** để giải phóng CPU/RAM. Lái tay WASD/Joystick vẫn hoạt động qua `adam_spine_bridge` kèm khóa an toàn LiDAR chặn tiến khi vật cản `< 0.35 m` và deadman watchdog `300 ms`.
- **`AUTO`:** Dashboard tự khởi chạy `real_navigation.launch.py` (`~5–8s`), tự khôi phục `/initialpose` từ vị trí AMCL cuối cùng. Xe đứng yên chờ OPERATOR chọn điểm Teachpoint.
- **Khởi động lại Gateway giữa lúc `AUTO`:** Nav2 đang chạy **được giữ nguyên** (không kill đột ngột), UI tự reconnect trong `≤ 5s`.
- **E-STOP (`Space` hoặc nút đỏ):** Dừng tức thì ở mọi chế độ, hủy goal Nav2 + `/adam/cancel_final`.

---

## 5. Xử lý Sự cố Nhanh

1. **Camera lag > 1s:** Kiểm tra Laptop và Pi 5 có đang chung Wi-Fi/Hotspot không (`tailscale status` phải hiện `direct`, không dùng `relay "sin"`).
2. **Loa ADAM nhỏ:** Vào trang **Camera & Media** ➔ kéo thanh **Âm lượng** lên `80–100%` (khuếch đại phần mềm lên tới `3.0×` kèm bộ chống rè `alimiter`).
3. **Ô `TABLET` xám:** Kiểm tra app ADAM Face trên Tablet đã nối `ws://<Laptop-IP>:8765`, xác nhận bằng `curl -s http://127.0.0.1:8008/status | grep ws_clients`.
4. **Cần xuất log gửi phân tích:** Vào trang **Nhật ký & Kiểm thử** ➔ bấm **Tải gói chẩn đoán** (`/api/diag/bundle`). Log audit tự xoay vòng theo ngày và giới hạn `10 MB`/file (giữ 30 ngày trong `var/`).
