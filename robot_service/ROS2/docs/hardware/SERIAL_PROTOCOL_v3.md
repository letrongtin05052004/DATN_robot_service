# ĐẶC TẢ GIAO THỨC TRUYỀN THÔNG NỐI TIẾP V3 (SERIAL PROTOCOL v3)
## Giao Tiếp Hardware UART2 Giữa Raspberry Pi 5 (`adam_spine`) và Bo Vi Điều Khiển ESP32

---

## 1. THÔNG SỐ VẬT LÝ & KẾT NỐI PHẦN CỨNG

| Tham Số | Giá Trị Quy Chuẩn | Ghi Chú |
|---|---|---|
| **Cổng phần cứng Pi 5** | `/dev/ttyAMA0` (hoặc `/dev/serial0`) | Định danh cố định qua udev: `/dev/adam_esp32` |
| **Cổng phần cứng ESP32** | Hardware UART2 | RX2 = GPIO 16, TX2 = GPIO 17 |
| **Baud Rate** | **`460800 bps`** | Đảm bảo truyền gói tin trong $< 1\text{ ms}$ |
| **Data bits / Parity / Stop** | `8N1` (8 data bits, No parity, 1 stop bit) | Chuẩn UART phổ thông |
| **Tần số chu kỳ Telemetry** | **`50 Hz` ($20\text{ ms}$/gói)** | Đồng bộ chính xác với `diff_drive_controller` |
| **Mạch bảo vệ** | Điện trở nối tiếp $330\ \Omega$ trên cả 2 đường RX/TX | Chống sốc áp, bảo vệ GPIO Pi 5 và ESP32 |
| **Nối mass (GND)** | **BẮT BUỘC NỐI CHUNG MASS** | Giữa Pi 5 (Pin 6) và ESP32 (GND) |

### Sơ đồ chân chi tiết:
```
Raspberry Pi 5                          Bo Mạch ESP32
Pin 8  (GPIO 14 TXD) ──[ R 330Ω ]──► GPIO 16 (RX2)
Pin 10 (GPIO 15 RXD) ◄──[ R 330Ω ]─── GPIO 17 (TX2)
Pin 6  (GND)         ──────────────── GND (Mass chung)
```

---

## 2. CẤU TRÚC GÓI TIN HẠ TẦNG (PACKET FRAMING)

Tất cả các gói tin đều bắt đầu bằng ký tự mở đầu (Start Byte), phân tách trường bằng dấu phẩy `,` và kết thúc bằng mã kiểm tra CRC và ký tự xuống dòng `\n`.

### 2.1. Chiều Xuống: Pi 5 ➔ ESP32 (Lệnh điều khiển vận tốc `D2_VEL`)

Định dạng ASCII nhỏ gọn:
```
$VEL,<w_left_rad_s>,<w_right_rad_s>,<crc16>\n
```

**Chi tiết trường:**
1. `$VEL`: Mã định danh lệnh điều khiển bánh xe (`0x24 0x56 0x45 0x4C`).
2. `<w_left_rad_s>`: Vận tốc góc bánh trái danh định (đơn vị: $\text{rad/s}$, số thực định dạng `%.3f`).
3. `<w_right_rad_s>`: Vận tốc góc bánh phải danh định (đơn vị: $\text{rad/s}$, số thực định dạng `%.3f`).
4. `<crc16>`: Mã checksum 4 ký tự HEX (CRC16-CCITT tính từ `$VEL` đến trước dấu phẩy cuối cùng).
5. `\n`: Ký tự kết thúc dòng `0x0A`.

**Ví dụ:**
```text
$VEL,2.500,2.500,A1F4\n
```
*(Robot tiến thẳng với vận tốc góc 2.5 rad/s mỗi bánh)*

---

### 2.2. Chiều Lên: ESP32 ➔ Pi 5 (Gói đo đạc định kỳ 50Hz `T`)

Định dạng ASCII nhỏ gọn:
```
$T,<enc_left>,<enc_right>,<gyro_z_rad_s>,<ax_mps2>,<ay_mps2>,<v_bat_mv>,<status_flag>,<crc16>\n
```

**Chi tiết trường:**
1. `$T`: Mã định danh gói Telemetry.
2. `<enc_left>`: Xung encoder tích lũy bánh trái (số nguyên `int32_t`, từ $-2^{31}$ đến $2^{31}-1$).
3. `<enc_right>`: Xung encoder tích lũy bánh phải (số nguyên `int32_t`).
4. `<gyro_z_rad_s>`: Vận tốc góc trục Z từ cảm biến IMU MPU6050 ($\text{rad/s}$, số thực `%.4f`).
5. `<ax_mps2>`: Gia tốc tuyến tính trục X ($m/s^2$, số thực `%.3f`).
6. `<ay_mps2>`: Gia tốc tuyến tính trục Y ($m/s^2$, số thực `%.3f`).
7. `<v_bat_mv>`: Điện áp bình ắc-quy / pin cấp nguồn ($mV$, số nguyên, ví dụ: `12450` nghĩa là $12.45\text{ V}$).
8. `<status_flag>`: Mã bit trạng thái thiết bị (`uint8_t` dạng hex: Bit 0 = E-Stop active, Bit 1 = Watchdog triggered, Bit 2 = MPU6050 OK, Bit 3 = Motor Fault).
9. `<crc16>`: Mã checksum CRC16-CCITT 4 ký tự HEX.
10. `\n`: Ký tự kết thúc dòng `0x0A`.

**Ví dụ:**
```text
$T,14520,14518,0.0012,0.015,-0.008,12450,04,B83C\n
```

---

## 3. CƠ CHẾ AN TOÀN WATCHDOG & NGẮT KHẨN CẤP

1. **Watchdog ngắt cứng 200ms trên ESP32:**
   - ESP32 duy trì một bộ đếm thời gian từ thời điểm nhận gói `$VEL` hợp lệ gần nhất (`last_cmd_time`).
   - Nếu $\Delta t > 200\text{ ms}$ mà không nhận được gói lệnh hợp lệ từ Pi 5 (do đứt cáp, treo hệ thống hoặc rớt mạng):
     - ESP32 **tự động cắt PWM động cơ về 0** và set bit `Watchdog triggered` trong gói `$T`.
     - Tuyệt đối không cho phép trôi tự do hay giữ nguyên vận tốc cũ.

2. **Cơ chế dừng khẩn cấp E-Stop:**
   - Nút nấm cơ khí ngắt trực tiếp rơ-le động lực cấp nguồn cho Driver động cơ.
   - ESP32 đọc chân giám sát E-Stop (GPIO 34): nếu phát hiện mất nguồn động lực, gửi cờ cảnh báo `Bit 0 = 1` trong gói `$T` lên Pi 5 để toàn bộ hệ thống ROS 2 nhận diện trạng thái dừng khẩn cấp.

---

## 4. THUẬT TOÁN TÍNH CRC16-CCITT

Đa thức chuẩn: $X^{16} + X^{12} + X^5 + 1$ (Giá trị khởi tạo `0xFFFF`, Poly `0x1021`).

Mã tham chiếu C/C++:
```c
uint16_t calculate_crc16(const uint8_t *data, size_t len) {
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (int j = 0; j < 8; j++) {
            if (crc & 0x8000) {
                crc = (crc << 1) ^ 0x1021;
            } else {
                crc <<= 1;
            }
        }
    }
    return crc;
}
```
Mã tham chiếu Python (`adam_spine.py`):
```python
def crc16_ccitt(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= (b << 8) & 0xFFFF
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc
```
