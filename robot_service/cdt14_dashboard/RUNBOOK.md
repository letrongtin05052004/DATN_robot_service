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
| **Laptop** | `adam-base.service` | `real_lidar.launch.py` (`adam_spine_bridge` + URDF) | Luôn chạy (`systemd`) |
| **Laptop** | `adam-nav2.service` | `real_navigation.launch.py` (`launch_bridge:=false`) | **Tự bật khi `AUTO`, tự tắt khi `MANUAL`** |
| **Laptop** | `cdt14-dashboard.service` | HTTP/WS `:8080` (FastAPI, 1 worker) | `systemd` (`deploy/install_service.sh`) |
| **Laptop** | AI ADAM (`start_backend.sh`) | HTTP `:8008`, Tablet WS `:8765` | Chạy nền cùng `CDT14_INTERNAL_TOKEN` |
| **Tablet** | App **ADAM Face** | WS `ws://<Laptop-IP>:8765` | Kết nối tự động cùng mạng |

> **Lưu ý debug:** Khi ở `AUTO`, `real_navigation.launch.py` cũng chạy thêm 1 instance `robot_state_publisher` giống hệt `adam-base.service` (cùng URDF/TF tĩnh, không sai TF, chỉ trùng tên node trong `ros2 node list`). Tất cả 3 unit dùng chung `ROS_DOMAIN_ID` (mặc định `0` trong `var/service.env` — mọi terminal debug `ros2 node list` / RViz phải export cùng `ROS_DOMAIN_ID`) và IP LAN Pi 5. `service.env.example` mặc định bind `127.0.0.1` (chỉ trình duyệt trên Laptop truy cập; nếu cần mở từ máy khác trong LAN thì thêm IP LAN vào `CDT14_HOST` và `CDT14_ALLOWED_HOSTS`).

---

## 2. Lệnh Bật / Tắt / Kiểm tra nhanh

### Cài đặt & quản lý trên Laptop (tự bật kèm AI ADAM + Base, không tự chạy lúc mở máy)
```bash
# Cài đặt 1 lần duy nhất
sudo /home/tinle/DATN/robot_service/cdt14_dashboard/deploy/install_service.sh

# Khi cần dùng robot (tự bật cùng lúc: Dashboard + AI ADAM + Base; Nav2 bật khi gạt AUTO)
sudo adam-dash start

# Khi dùng xong (tắt sạch toàn bộ kể cả Nav2)
sudo adam-dash stop

# Xem trạng thái / log
adam-dash status
journalctl -u cdt14-dashboard.service -u adam-ai.service -u adam-nav2.service -f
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
- **Khởi động lại Gateway giữa lúc `AUTO`:** Khi chạy bằng **3 tầng systemd** (`adam-base`, `adam-nav2`, `cdt14-dashboard`), Nav2 sống độc lập qua lần restart Gateway; Gateway tự khóa `recovering`, hủy mọi goal mồ côi trong `≤ 5s` và báo `ORPHAN_RECOVERED` *(lưu ý: chế độ subprocess dự phòng dùng `KillMode=control-group` chỉ dành cho dev, Gate G5 áp dụng cho chế độ 3 tầng systemd)*.
- **E-STOP (`Space` hoặc nút đỏ):** Dừng tức thì ở mọi chế độ, hủy goal Nav2 + `/adam/cancel_final`.

---

## 5. Xử lý Sự cố Nhanh

1. **Camera lag > 1s:** Kiểm tra Laptop và Pi 5 có đang chung Wi-Fi/Hotspot không (`tailscale status` phải hiện `direct`, không dùng `relay "sin"`).
2. **Loa ADAM nhỏ:** Vào trang **Camera & Media** ➔ kéo thanh **Âm lượng** lên `80–100%` (khuếch đại phần mềm lên tới `3.0×` kèm bộ chống rè `alimiter`).
3. **Ô `TABLET` xám:** Kiểm tra app ADAM Face trên Tablet đã nối `ws://<Laptop-IP>:8765`, xác nhận bằng `curl -s http://127.0.0.1:8008/status | grep ws_clients`.
4. **Cần xuất log gửi phân tích:** Vào trang **Nhật ký & Kiểm thử** ➔ bấm **Tải gói chẩn đoán** (`/api/diag/bundle`). Log audit tự xoay vòng theo ngày và giới hạn `10 MB`/file (giữ 30 ngày trong `var/`).
