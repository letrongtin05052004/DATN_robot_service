"""Vietnamese fault message catalog (guest TTS <= 200 chars + technical Dashboard banner)."""

from __future__ import annotations

DEFAULT_GUEST_TTS = (
    "Xin lỗi, ADAM đang gặp sự cố kỹ thuật và tạm dừng. Quý khách vui lòng liên hệ nhân viên."
)

# Each entry: key -> (guest_tts <= 200 chars, tech_banner)
FAULT_MESSAGES_VI: dict[str, tuple[str, str]] = {
    "esp:WATCHDOG": (
        DEFAULT_GUEST_TTS,
        "SOFT/OPEN esp:WATCHDOG — mất nhịp truyền Pi5-ESP32 lặp lại. Kiểm tra cáp USB serial và nguồn Pi5, sau đó Reset E-STOP -> ACK.",
    ),
    "esp:DEADLINE": (
        DEFAULT_GUEST_TTS,
        "SOFT/OPEN esp:DEADLINE — quá hạn chuyển động lặp lại. Kiểm tra chướng ngại vật/động cơ, sau đó Reset E-STOP -> ACK.",
    ),
    "esp:TIMING": (
        DEFAULT_GUEST_TTS,
        "SOFT/OPEN esp:TIMING — lỗi chu kỳ điều khiển ESP32 lặp lại. Kiểm tra nguồn & nhiệt độ MCU, sau đó Reset E-STOP -> ACK.",
    ),
    "esp:STALL1": (
        "Xin lỗi, bánh xe ADAM đang bị kẹt. Quý khách vui lòng nhường đường hoặc liên hệ nhân viên.",
        "HARD esp:STALL1 — kẹt bánh / quá tải động cơ 1 lặp lại. Kiểm tra bánh xe & vật cản cơ khí, sau đó Reset E-STOP -> ACK.",
    ),
    "esp:STALL2": (
        "Xin lỗi, bánh xe ADAM đang bị kẹt. Quý khách vui lòng nhường đường hoặc liên hệ nhân viên.",
        "HARD esp:STALL2 — kẹt bánh / quá tải động cơ 2 lặp lại. Kiểm tra bánh xe & vật cản cơ khí, sau đó Reset E-STOP -> ACK.",
    ),
    "esp:POLARITY": (
        DEFAULT_GUEST_TTS,
        "HARD esp:POLARITY — ngược chiều encoder/động cơ. Kiểm tra dây động cơ & encoder ngay, không tự chạy lại.",
    ),
    "esp:DIVERGENCE": (
        DEFAULT_GUEST_TTS,
        "HARD esp:DIVERGENCE — sai lệch quỹ đạo hai bánh lặp lại. Kiểm tra độ bám bánh & encoder, sau đó Reset E-STOP -> ACK.",
    ),
    "esp:CONFIG": (
        DEFAULT_GUEST_TTS,
        "SW_DEFECT esp:CONFIG — lỗi tham số firmware ESP32. Cần kỹ thuật viên kiểm tra cấu hình/code.",
    ),
    "esp:TIMER": (
        DEFAULT_GUEST_TTS,
        "HARD esp:TIMER — lỗi phần cứng bộ định thời ESP32. Khởi động lại nguồn ESP32 rồi ACK.",
    ),
    "esp:BOTH_PULSES_LOST": (
        DEFAULT_GUEST_TTS,
        "HARD esp:BOTH_PULSES_LOST — mất xung cả 2 encoder. Kiểm tra nguồn động cơ & jack encoder 2 bánh, sau đó Reset E-STOP -> ACK.",
    ),
    "esp:VEL_REVERSAL": (
        DEFAULT_GUEST_TTS,
        "HARD esp:VEL_REVERSAL — bánh quay ngược chiều lệnh lặp lại. Kiểm tra độ dốc/trượt bánh & driver, sau đó Reset E-STOP -> ACK.",
    ),
    "power:undervoltage": (
        "Xin lỗi, nguồn điện ADAM đang yếu nên phải tạm dừng. Quý khách vui lòng báo nhân viên.",
        "HARD power:undervoltage — sụt áp nguồn Pi 5 kéo dài >= 1s. Kiểm tra dây nguồn/buck 5V Pi 5.",
    ),
    "batt:low": (
        "Xin lỗi, pin ADAM đã yếu và cần sạc. Quý khách vui lòng liên hệ nhân viên hỗ trợ.",
        "HARD batt:low — pin dưới ngưỡng an toàn (<= 10% hoặc <= 20.0V). Cắm sạc ngay.",
    ),
    "pi:unexpected_reboot": (
        DEFAULT_GUEST_TTS,
        "HARD pi:unexpected_reboot — Pi 5 tự khởi động lại đột ngột khi đang hoạt động. Kiểm tra dây nguồn Pi 5.",
    ),
    "lidar:hw_fail": (
        "Xin lỗi, cảm biến an toàn của ADAM đang gặp lỗi nên tạm dừng. Quý khách vui lòng báo nhân viên.",
        "HARD lidar:hw_fail — không khôi phục được RPLiDAR sau reopen + USB reset. Kiểm tra cáp USB & nguồn LiDAR.",
    ),
    "LOCALIZATION_LOST": (
        "Xin lỗi, ADAM đang cần xác định lại vị trí. Quý khách vui lòng liên hệ nhân viên hỗ trợ.",
        "NEEDS_HUMAN LOCALIZATION_LOST — AMCL không hội tụ trên hành lang X3. Đưa robot về điểm neo và bấm Xác nhận vị trí.",
    ),
    "HARDWARE_SUSPECT": (
        DEFAULT_GUEST_TTS,
        "HARDWARE_SUSPECT — mất hoàn toàn kết nối Pi 5 (TCP + MQTT + ping đều mất). Kiểm tra dây nguồn Pi 5 và Wi-Fi/Hotspot.",
    ),
    "nav:aborted": (
        "Xin lỗi, lối đi phía trước đang bị chặn nên ADAM không thể đi tiếp. Quý khách vui lòng nhường đường giúp ADAM nhé.",
        "NEEDS_HUMAN nav:aborted — Nav2 thất bại lặp lại sau khi xóa costmap & né đường. Kiểm tra vật cản chặn kín hành lang.",
    ),
}


def get_fault_messages(key: str, fault_class: str = "HARD") -> tuple[str, str]:
    """Return (guest_tts <= 200 chars, tech_banner) in Vietnamese for a fault key."""
    if key in FAULT_MESSAGES_VI:
        guest, tech = FAULT_MESSAGES_VI[key]
        return guest[:200], tech
    tech = f"{fault_class} {key} — ADAM đang tạm dừng chờ nhân viên kiểm tra và xác nhận ACK."
    return DEFAULT_GUEST_TTS[:200], tech
