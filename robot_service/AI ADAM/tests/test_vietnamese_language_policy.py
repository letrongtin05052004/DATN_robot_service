"""Regression tests cho Vietnamese-only language policy.

Chỉ kiểm tra policy hiện có trong AI ADAM/src/language_policy.py.
Không sửa policy trong batch này.
"""

from __future__ import annotations

import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.abspath(os.path.join(_HERE, "..", "src"))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

import language_policy  # noqa: E402
from language_policy import (  # noqa: E402
    INPUT_LANGUAGE_FALLBACK,
    OUTPUT_LANGUAGE_FALLBACK,
    LanguageDecision,
    validate_vietnamese_text,
)


def test_all_public_names_exist() -> None:
    """Mọi tên trong __all__ phải tồn tại để import-star không lỗi."""
    missing = [name for name in language_policy.__all__ if not hasattr(language_policy, name)]
    assert missing == [], f"stale names in __all__: {missing}"
    namespace: dict = {}
    exec("from language_policy import *", namespace)


# --- Câu tiếng Việt phải được chấp nhận -----------------------------------
ACCEPTED_VI = [
    "Cơ điện tử là gì?",
    "co dien tu la gi",
    "Cho tôi biết lịch học hôm nay",
    "cho toi biet lich hoc hom nay",
    "Nguyễn Văn An đang ở đâu?",
    "Tran Thi Bich hoc lop nao",
    "Phòng X03.06 có ai không?",
    "Lịch thi ở phòng X03.06 khi nào",
    "IUH là trường gì?",
    "PLC trong công nghiệp là gì",
    "Gửi mail tới sinhvien@iuh.edu.vn giúp tôi",
    "Truy cập https://iuh.edu.vn để xem thông tin",
    "Mã sinh viên 12345678 học ngành gì",
    "Bạn khỏe không?",
    "ban khoe khong",
    "Hôm nay trời đẹp quá",
    "hom nay troi dep qua",
    "Tôi muốn hỏi về môn học này",
    "toi muon hoi ve mon hoc nay",
    "Giảng viên IUH dạy PLC ở X03.06 lúc nào",
    "Dù chưa biết, tôi sẽ kiểm tra giúp bạn.",
    "Mẹ đi đâu rồi?",
    "Lệ sẽ thêm nó vào danh sách",
    "Má ơi, thế này là sao?",
    "Thêm nó vào giúp tôi",
    "Nguyễn Kỳ Vĩ sẽ kiểm tra",
    "Dù thế nào tôi cũng sẽ thử",
    "Mẹ nó tên là gì?",
    "Lệ ơi, má đi đâu rồi?",
    "Tôi sẽ thêm tên riêng vào",
    "Dù mẹ nó tên gì, tôi sẽ kiểm tra",
    "Lệ má sẽ thêm thế",
    "Má ơi, dù sao tôi cũng sẽ thử",
    "Thế nó tên gì, mẹ?",
    "Dù lệ má thế nào, tôi sẽ thêm",
    "Mẹ sẽ kiểm tra giúp bạn",
    "Nó tên là Nguyễn Kỳ Vĩ",
    "Dù chưa biết, mẹ sẽ thêm nó",
    "Lệ ơi, thế này là sao?",
    "Má sẽ kiểm tra giúp bạn",
]


# --- Câu ngoại ngữ / trộn phải bị từ chối ---------------------------------
REJECTED_FOREIGN = [
    # Tiếng Nga (incident)
    "Что такое мехатроника?",
    "Привет, как дела?",
    # Tiếng Trung
    "什么是机电一体化?",
    "你好，今天天气很好",
    # Tiếng Nhật
    "メカトロニクスとは何ですか",
    "こんにちは、元気ですか",
    # Tiếng Hàn
    "메카트로닉스가 무엇인가요",
    "안녕하세요 반갑습니다",
    # Tiếng Ả Rập
    "ما هو الميكاترونكس؟",
    "مرحبا كيف حالك",
    # Tiếng Hy Lạp
    "Τι είναι η μηχατρονική;",
    "Γεια σου, τι κάνεις",
    # Tiếng Anh rõ ràng
    "What is mechatronics?",
    "Please tell me about the schedule today",
    "Hello, how are you doing?",
    # Tiếng Pháp rõ ràng
    "Qu'est-ce que la mécatronique?",
    "Bonjour, comment allez-vous?",
    # Tiếng Tây Ban Nha rõ ràng
    "¿Qué es la mecatrónica?",
    "Hola, cómo estás hoy",
    # Latin dùng dấu chung nhưng không có tín hiệu từ chức năng Việt
    "Automatisation industrielle avancée",
    "Mecánica avanzada industrial",
    "Robotique industrielle avancée",
    "Déjà vu très intéressant",
    "Mécanique avancée",
    "Sécurité et contrôle",
    "Cómo estás, señor",
    "Café au lait s'il vous plaît",
    "Cơ điện tử là gì, déjà vu?",
    "Sécurité et contrôle",
    "Cơ điện tử là gì, déjà vu?",
    "Mécanique avancée et contrôle",
    "Cómo estás, señor",
    "Café au lait s'il vous plaît",
    "Déjà vu très intéressant",
]


# --- Câu Việt trộn mệnh đề ngoại ngữ --------------------------------------
REJECTED_MIXED = [
    "Cơ điện tử là gì, what is mechatronics?",
    "Cho tôi biết lịch học, please tell me the schedule",
    "Hôm nay trời đẹp, the weather is nice today",
    "Tôi muốn hỏi về PLC, how does it work?",
    # Mixed clauses với content marker tiếng Anh phổ biến
    "Cơ điện tử is very interesting.",
    "Tôi think this is good.",
    "Robot này works very well.",
    "Đây là a great question.",
    "Hệ thống is ready now.",
    "Bạn can explain this concept.",
    "Giảng viên dạy ở đâu, where is the teacher?",
    "Môn này khó quá, this subject is very difficult",
]


@pytest.mark.parametrize("text", ACCEPTED_VI)
def test_accepts_vietnamese(text: str) -> None:  # noqa: D401
    decision = validate_vietnamese_text(text)
    assert isinstance(decision, LanguageDecision)
    assert decision.allowed is True, f"expected allowed: {text!r} -> {decision.reason}"


@pytest.mark.parametrize("text", REJECTED_FOREIGN)
def test_rejects_foreign_language(text: str) -> None:
    decision = validate_vietnamese_text(text)
    assert decision.allowed is False, f"expected rejected: {text!r} -> {decision.reason}"
    assert decision.reason


@pytest.mark.parametrize("text", REJECTED_MIXED)
def test_rejects_mixed_vietnamese_foreign(text: str) -> None:
    decision = validate_vietnamese_text(text)
    assert decision.allowed is False, f"expected rejected: {text!r} -> {decision.reason}"


def test_rejects_empty_and_non_string() -> None:
    assert validate_vietnamese_text("").allowed is False
    assert validate_vietnamese_text("   ").allowed is False
    assert validate_vietnamese_text(None).allowed is False  # type: ignore[arg-type]
    assert validate_vietnamese_text(123).allowed is False  # type: ignore[arg-type]


def test_rejects_only_codes_or_email() -> None:
    # Chỉ có mã/email/số không đủ để coi là câu Việt.
    assert validate_vietnamese_text("X03.06").allowed is False
    assert validate_vietnamese_text("sinhvien@iuh.edu.vn").allowed is False
    assert validate_vietnamese_text("12345678").allowed is False


def test_accepts_vietnamese_with_approved_tokens() -> None:
    text = "Sinh viên IUH học PLC tại X03.06, liên hệ a@iuh.edu.vn"
    decision = validate_vietnamese_text(text)
    assert decision.allowed is True, decision.reason


def test_fallbacks_are_valid_vietnamese() -> None:
    for fallback in (INPUT_LANGUAGE_FALLBACK, OUTPUT_LANGUAGE_FALLBACK):
        assert isinstance(fallback, str) and fallback.strip()
        decision = validate_vietnamese_text(fallback)
        assert decision.allowed is True, f"fallback invalid: {fallback!r} -> {decision.reason}"


# --- Regression: token Việt trùng marker ngoại ngữ không được chặn ---------
REGRESSION_VIETNAMESE = [
    "Adam hãy biểu cảm rất tức giận",
    "Adam hay biểu cảm rất tức giận",
    "Em sẽ cố gắng",
    "em se co gang",
    "Em cần thêm thời gian",
    "em can them thoi gian",
    "Hãy thêm nó vào danh sách",
    "hay them no vao danh sach",
    "Nó thể hiện rất rõ",
    "no the hien rat ro",
    "Mà cần thêm gì nữa không",
    "ma can them gi nua khong",
    "Câu khá phức tạp nhưng em vẫn hiểu",
    "cau kha phuc tap nhung em van hieu",
    (
        "Hôm nay em cần thêm thời gian để hoàn thành bài tập lớn môn cơ điện tử, "
        "xin thầy cho em hạn thêm một ngày vì em phải đi thực tập ở phòng X03.06 "
        "và cần chuẩn bị báo cáo gửi tới sinhvien@iuh.edu.vn trước khi nộp cho khoa"
    ),
]


@pytest.mark.parametrize("text", REGRESSION_VIETNAMESE)
def test_regression_vietnamese_function_words_not_blocked(text: str) -> None:
    decision = validate_vietnamese_text(text)
    assert decision.allowed is True, f"expected allowed: {text!r} -> {decision.reason}"


# --- Regression: câu trả lời tiếng Việt ngoài phạm vi (tên riêng) ---------
# Câu trả lời thực tế từ log voice_listener: tiếng Việt, có tên riêng
# "Nguyễn Kỳ Vĩ" và nội dung ngoài phạm vi kiến thức. Trước đây bị gắn nhầm
# foreign_language_markers; phải được allowed.
REGRESSION_OUT_OF_SCOPE_VI = (
    "Bạn đang nói về Nguyễn Kỳ Vĩ, em không tìm thấy thông tin cụ thể về "
    "người này trong cơ sở dữ liệu của em. Có muốn hỏi thêm về tuyển sinh "
    "hay ngành nào khác của Khoa Cơ khí không ạ?"
)


def test_regression_out_of_scope_vietnamese_answer_allowed() -> None:
    decision = validate_vietnamese_text(REGRESSION_OUT_OF_SCOPE_VI)
    assert decision.allowed is True, (
        f"expected allowed: {REGRESSION_OUT_OF_SCOPE_VI!r} -> {decision.reason}"
    )


def test_regression_technical_vietnamese_with_acronyms_allowed() -> None:
    """Câu tiếng Việt kỹ thuật nhiều acronym không bị false-positive foreign."""
    text = (
        "Cơ điện tử là sự tích hợp giữa cơ khí, điện tử, điều khiển và lập trình, "
        "còn tự động hóa tập trung vào việc dùng PLC, SCADA, HMI, robot, sensor, "
        "actuator và controller để vận hành hệ thống mà không cần con người can thiệp."
    )
    decision = validate_vietnamese_text(text)
    assert decision.allowed is True, f"expected allowed: {text!r} -> {decision.reason}"


def test_regression_vietnamese_metrology_sin_collocation_allowed() -> None:
    """Câu Việt kỹ thuật chứa 'thước sin' không bị coi là ngoại ngữ."""
    text = (
        "Trong đo lường chi tiết máy, thước sin dùng để kiểm tra góc nghiêng "
        "của mặt phẳng chuẩn với độ chính xác cao."
    )
    decision = validate_vietnamese_text(text)
    assert decision.allowed is True, f"expected allowed: {text!r} -> {decision.reason}"


def test_regression_spanish_sentence_with_sin_still_blocked() -> None:
    """Câu Tây Ban Nha có 'sin' vẫn bị chặn vì không có tiền tố Việt."""
    text = (
        "Trabajo sin descanso para terminar el proyecto y poder entregar "
        "todo el informe mañana por la tarde."
    )
    decision = validate_vietnamese_text(text)
    assert decision.allowed is False, f"expected blocked: {text!r}"


def test_stt_misheard_ca_as_ta_remains_vietnamese() -> None:
    transcript = (
        "nếu chỉ có một ta bị hỏng trước đây em có dám nói chính xác lúc nào "
        "động cơ sẽ hỏng Lần Nữa"
    )
    assert validate_vietnamese_text(transcript).allowed


def test_regression_foreign_language_still_blocked() -> None:
    """Câu ngoại ngữ thực vẫn bị chặn sau khi thêm guard kỹ thuật."""
    text = "The controller and sensor are connected to the robot actuator."
    decision = validate_vietnamese_text(text)
    assert decision.allowed is False, f"expected rejected: {text!r} -> {decision.reason}"
    assert decision.reason


def test_regression_french_standalone_blocked() -> None:
    """Câu Pháp thuần vẫn bị chặn."""
    text = "Bonjour, comment allez-vous aujourd'hui?"
    decision = validate_vietnamese_text(text)
    assert decision.allowed is False, f"expected rejected: {text!r} -> {decision.reason}"


def test_regression_spanish_standalone_blocked() -> None:
    """Câu TBN thuần vẫn bị chặn (không có tín hiệu Việt)."""
    text = "¿Qué es la mecatrónica industrial?"
    decision = validate_vietnamese_text(text)
    assert decision.allowed is False, f"expected rejected: {text!r} -> {decision.reason}"


# --- Regression: 'lo' Việt không bị đếm là marker Tây Ban Nha -----------
VI_WITH_LO = [
    (
        "Trong dây chuyền PLC lo trình tự khởi động, anh phải tự lo phần "
        "an toàn thiết bị trước khi chạy thử."
    ),
    (
        "Em lo phần lập trình PLC, còn anh lo trình tự cấp nguồn và "
        "kiểm tra encoder."
    ),
]


@pytest.mark.parametrize("text", VI_WITH_LO)
def test_accepts_vietnamese_tech_with_lo_token(text: str) -> None:
    """Token 'lo' Việt trùng marker TBN không được làm reject câu Việt."""
    decision = validate_vietnamese_text(text)
    assert decision.allowed is True, f"expected allowed: {text!r} -> {decision.reason}"


# --- Negative: TBN/thuần dùng 'lo' vẫn reject ---
SPANISH_WITH_LO = [
    "Lo siento, no entiendo",
    "Lo que pasa es importante",
    "Cơ điện tử là gì, lo siento?",
]


@pytest.mark.parametrize("text", SPANISH_WITH_LO)
def test_rejects_spanish_with_lo(text: str) -> None:
    """'lo' TBN không tự miễn trừ khi thiếu tín hiệu Việt rõ."""
    decision = validate_vietnamese_text(text)
    assert decision.allowed is False, f"expected rejected: {text!r} -> {decision.reason}"
    assert decision.reason


# --- Positive: đoạn Việt kỹ thuật có nhiều 'lo' ---
VI_TECH_MANY_LO = [
    (
        "Cơ điện tử dùng PLC lo trình tự, em lo phần lập trình còn anh "
        "phải tự lo an toàn thiết bị."
    ),
]


@pytest.mark.parametrize("text", VI_TECH_MANY_LO)
def test_accepts_vi_tech_many_lo(text: str) -> None:
    decision = validate_vietnamese_text(text)
    assert decision.allowed is True, f"expected allowed: {text!r} -> {decision.reason}"
    decision = validate_vietnamese_text(text)
    assert decision.allowed is True, f"expected allowed: {text!r} -> {decision.reason}"


SPANISH_OR_MIXED_WITH_LO = [
    "Lo siento, no entiendo",
    "Lo que pasa es importante",
    "Hola, lo siento mucho",
    "Cơ điện tử là gì, lo siento?",
    "Ngành này khó, lo que pasa",
]


@pytest.mark.parametrize("text", SPANISH_OR_MIXED_WITH_LO)
def test_rejects_spanish_or_mixed_lo(text: str) -> None:
    """Câu TBN thuần hoặc mixed vẫn bị chặn dù có 'lo'."""
    decision = validate_vietnamese_text(text)
    assert decision.allowed is False, f"expected rejected: {text!r} -> {decision.reason}"
    assert decision.reason


INDEPENDENT_FOREIGN_SENTENCES = [
    "Lo siento, I cannot help you with that.",
    "Lo que necesitas, please tell me the schedule.",
    "Bonjour, comment allez-vous aujourd'hui?",
]


@pytest.mark.parametrize("text", INDEPENDENT_FOREIGN_SENTENCES)
def test_rejects_independent_foreign_sentence(text: str) -> None:
    """Câu ngoại ngữ độc lập (Anh/Pháp/TBN) vẫn bị chặn."""
    decision = validate_vietnamese_text(text)
    assert decision.allowed is False, f"expected rejected: {text!r} -> {decision.reason}"
    assert decision.reason


# --- Regression: câu trả lời kỹ thuật tiếng Việt có acronym/thuật ngữ Latin ---
# Câu trả lời chuyên môn hợp lệ thường chứa acronym (PLC, CNC, IoT, AI, CAD/CAM)
# và thuật ngữ Latin (robot, sensor, actuator, controller, servo, encoder,
# inverter, driver, gateway, protocol, firmware, calibration, tolerance,
# throughput, feedback, setpoint, PLC/SCADA/HMI, CAD/CAM/CAE, CNC, IoT, AI,
# ROS, PID, VFD, HMI, MES, ERP, OPC-UA, Modbus, Ethernet/IP, Profinet...).
# Đây là các câu trả lời tiếng Việt hợp lệ, KHÔNG được coi là foreign/mixed.
TECHNICAL_VI_ANSWERS = [
    (
        "Cơ điện tử là sự tích hợp giữa cơ khí, điện tử, điều khiển và lập trình, "
        "còn tự động hóa tập trung vào việc dùng PLC, SCADA, HMI, robot, sensor, "
        "actuator và controller để vận hành hệ thống mà không cần con người can thiệp."
    ),
    (
        "Ngành Cơ điện tử đào tạo sinh viên về thiết kế hệ thống cơ khí, mạch điện tử, "
        "vi điều khiển, cảm biến, truyền động servo, encoder và lập trình nhúng; "
        "sinh viên cũng học CAD/CAM/CAE, PLC, HMI và robot công nghiệp."
    ),
    (
        "Hệ thống tự động hóa thường dùng PLC kết hợp SCADA để giám sát dây chuyền, "
        "giao tiếp qua Modbus, Profinet hoặc OPC-UA, điều khiển biến tần VFD, "
        "động cơ servo và các actuator khí nén."
    ),
    (
        "Trong đồ án, em dùng vi điều khiển STM32, cảm biến encoder, driver động cơ "
        "và thuật toán PID để ổn định tốc độ; firmware được nạp qua ST-Link và "
        "calibration được thực hiện trước khi chạy thử."
    ),
    (
        "Robot công nghiệp trong nhà máy thường được lập trình bằng ROS hoặc "
        "ngôn ngữ riêng của hãng, kết nối với PLC qua Ethernet/IP và gửi dữ liệu "
        "lên hệ thống MES/ERP để truy vết sản phẩm."
    ),
    (
        "Khi thiết kế cơ cấu, cần quan tâm đến tolerance, độ cứng vững, "
        "throughput và feedback từ sensor; nếu sai setpoint thì controller "
        "sẽ điều chỉnh actuator để đưa hệ về trạng thái mong muốn."
    ),
    (
        "Môn Cơ điện tử và Tự động hóa khác nhau ở trọng tâm: Cơ điện tử nhấn mạnh "
        "tích hợp cơ khí - điện tử - điều khiển - phần mềm, còn Tự động hóa nhấn "
        "mạnh PLC, SCADA, HMI, robot và quy trình vận hành nhà máy."
    ),
]


@pytest.mark.parametrize("text", TECHNICAL_VI_ANSWERS)
def test_accepts_technical_vietnamese_with_acronyms_and_latin_terms(text: str) -> None:
    decision = validate_vietnamese_text(text)
    assert decision.allowed is True, f"expected allowed: {text!r} -> {decision.reason}"


# --- Regression: câu trả lời kỹ thuật tiếng Việt có acronym/thuật ngữ Latin ---
# Câu trả lời chuyên môn hợp lệ thường chứa acronym (PLC, CNC, IoT, AI, CAD/CAM)
# và thuật ngữ Latin (robot, sensor, actuator, controller, servo, encoder,
# mechatronics, automation, feedback, PID, SCADA, HMI, MCU, PCB, ROS, MATLAB,
# Simulink, Arduino, Raspberry Pi, Python, C++, Java, Linux, Ethernet, USB,
# WiFi, Bluetooth, HTTP, MQTT, JSON, API, SQL, Git, Docker, Cloud, Edge,
# Digital Twin, Industry 4.0, Lean, Six Sigma, Kaizen, OEE, KPI, ROI, BOM,
# CAD, CAM, CAE, FEA, CFD, FEM, GD&T, ISO, IEC, IEEE, ANSI, NEMA, IP67,
# 24VDC, 220VAC, 50Hz, 3-phase, PLC-based, real-time, closed-loop,
# open-loop, feed-forward, feed-back, set-point, dead-band, hysteresis,
# PWM, ADC, DAC, GPIO, UART, SPI, I2C, CAN, Modbus, Profibus, Profinet,
# EtherCAT, OPC-UA, TCP/IP, UDP, VPN, SSH, TLS, SSL, REST, GraphQL, gRPC).
# Đây là nội dung tiếng Việt hợp lệ, KHÔNG được coi là foreign/mixed.
REGRESSION_TECHNICAL_VIETNAMESE = [
    (
        "Cơ điện tử và tự động hóa khác nhau như thế nào? "
        "Cơ điện tử là sự tích hợp giữa cơ khí, điện tử, điều khiển và lập trình, "
        "còn tự động hóa tập trung vào việc dùng PLC, SCADA, HMI, robot, sensor, "
        "actuator và controller để vận hành hệ thống mà không cần con người can thiệp."
    ),
    (
        "Hệ thống điều khiển vòng kín dùng PID, encoder, servo, feedback và "
        "set-point để giữ ổn định tốc độ động cơ 24VDC trong dây chuyền sản xuất."
    ),
    (
        "Sinh viên ngành Cơ điện tử học CAD/CAM, CAE, FEA, MATLAB, Simulink, "
        "Arduino, Raspberry Pi, ROS, Python, C++ và Linux để thiết kế robot."
    ),
    (
        "Truyền thông công nghiệp dùng Modbus, Profibus, Profinet, EtherCAT, "
        "OPC-UA, MQTT, TCP/IP, Ethernet và WiFi để kết nối PLC với SCADA."
    ),
    (
        "Nhà máy thông minh áp dụng IoT, AI, Digital Twin, Cloud, Edge, "
        "Industry 4.0, Lean, Six Sigma, Kaizen, OEE, KPI và ROI để tối ưu."
    ),
    (
        "Thiết kế cơ khí cần BOM, GD&T, ISO, IEC, IEEE, ANSI, NEMA, IP67 "
        "và gia công CNC chính xác cao."
    ),
    (
        "Lập trình nhúng dùng MCU, PCB, GPIO, UART, SPI, I2C, CAN, PWM, "
        "ADC, DAC và real-time operating system."
    ),
    (
        "API, REST, GraphQL, gRPC, JSON, SQL, Git, Docker, SSH, TLS, SSL, "
        "VPN, HTTP và UDP là công cụ phần mềm thường dùng trong dự án."
    ),
    (
        "Điều khiển open-loop, closed-loop, feed-forward, feed-back, "
        "dead-band và hysteresis là các khái niệm cơ bản của tự động hóa."
    ),
    (
        "Hệ thống 3-phase 220VAC 50Hz dùng PLC-based controller và "
        "servo drive để điều khiển động cơ chính xác."
    ),
]


@pytest.mark.parametrize("text", REGRESSION_TECHNICAL_VIETNAMESE)
def test_regression_technical_vietnamese_with_acronyms_allowed(text: str) -> None:
    decision = validate_vietnamese_text(text)
    assert decision.allowed is True, (
        f"expected allowed: {text!r} -> {decision.reason}"
    )


def test_vietnamese_ma_sat_collocation_allowed() -> None:
    # Cụm kỹ thuật Việt 'ma sát' không được coi là French 'ma'.
    texts = [
        "Bôi trơn giúp giảm ma sát, nhiệt và mòn;",
        "Bôi trơn giảm ma sát trong ổ trục.",
        "giảm ma sát, nhiệt và mòn; cần bảo trì định kỳ",
    ]
    for text in texts:
        decision = validate_vietnamese_text(text)
        assert decision.allowed is True, (
            f"expected allowed: {text!r} -> {decision.reason}"
        )


def test_french_ma_still_rejected() -> None:
    # 'ma' French không kèm 'sát' có dấu phải vẫn bị reject.
    texts = [
        "La conception ma permets de reduire le frottement.",
        "ma friction et usure dans le systeme",
    ]
    for text in texts:
        decision = validate_vietnamese_text(text)
        assert decision.allowed is False, (
            f"expected rejected: {text!r} -> {decision.reason}"
        )


def test_output_language_fallback_is_neutral_and_valid() -> None:
    # Fallback không được yêu cầu người dùng hỏi lại bằng tiếng Việt.
    lowered = OUTPUT_LANGUAGE_FALLBACK.lower()
    assert "hỏi lại bằng tiếng việt" not in lowered
    assert "hỏi lại" not in lowered
    # Vẫn phải là tiếng Việt hợp lệ để có thể phát ra.
    decision = validate_vietnamese_text(OUTPUT_LANGUAGE_FALLBACK)
    assert decision.allowed is True, decision.reason


# --- Regression: câu ngoại ngữ tự do vẫn bị chặn --------------------------
REGRESSION_FOREIGN_STILL_BLOCKED = [
    "What is mechatronics?",
    "Please tell me about the schedule today",
    "Hello, how are you doing?",
    "Bonjour, comment allez-vous?",
    "Hola, cómo estás hoy",
    "Что такое мехатроника?",
    "什么是机电一体化?",
    "メカトロニクスとは何ですか",
    "메카트로닉스가 무엇인가요",
    "ما هو الميكاترونكس؟",
]


@pytest.mark.parametrize("text", REGRESSION_FOREIGN_STILL_BLOCKED)
def test_regression_foreign_still_blocked(text: str) -> None:
    decision = validate_vietnamese_text(text)
    assert decision.allowed is False, f"expected rejected: {text!r} -> {decision.reason}"
    assert decision.reason


# --- Regression: full answer mở đầu tiếng Việt + nội dung kỹ thuật ---------
REGRESSION_FULL_ANSWER_ACCEPTED = [
    "Có. Cơ điện tử học AI được và ứng dụng AIoT trong robot.",
    "Dạ. PLC S7-1200 lập trình bằng TIA Portal cho dây chuyền.",
    "Vâng. Máy CNC phay 3 trục dùng dao phay ngón để gia công nhôm.",
    "Đúng. Cơ khí chế tạo cần bản vẽ CAD và dung sai lắp ghép.",
    "Không. Cảm biến tiệm cận không đo được khoảng cách liên tục.",
    "Có. 1. Kiểm tra nguồn. 2. Đo tín hiệu PLC. 3. Chạy thử động cơ.",
    "Dạ. Chào bạn, mình hỗ trợ về cơ điện tử và PLC nhé.",
    "Vâng. Hệ thống khí nén dùng van 5/2 điều khiển xy-lanh.",
]


@pytest.mark.parametrize("text", REGRESSION_FULL_ANSWER_ACCEPTED)
def test_regression_full_answer_vietnamese_technical_allowed(text: str) -> None:
    decision = validate_vietnamese_text(text)
    assert decision.allowed is True, (
        f"expected allowed: {text!r} -> {decision.reason}"
    )


# --- Regression: full answer Việt dài nối câu ngoại ngữ độc lập -----------
REGRESSION_FULL_ANSWER_MIXED_REJECTED = [
    "Cơ điện tử có dùng CNC. Bonjour.",
    "PLC S7-1200 lập trình TIA Portal. Merci.",
    "Máy CNC phay 3 trục. Hola.",
    "Cảm biến tiệm cận đo khoảng cách. Hello.",
    "Cơ khí chế tạo cần bản vẽ CAD. What is mechatronics?",
    "Dạ. PLC dùng TIA Portal. Что такое мехатроника?",
    "Vâng. Máy CNC phay nhôm. 什么是机电一体化?",
]


@pytest.mark.parametrize("text", REGRESSION_FULL_ANSWER_MIXED_REJECTED)
def test_regression_full_answer_mixed_foreign_rejected(text: str) -> None:
    decision = validate_vietnamese_text(text)
    assert decision.allowed is False, (
        f"expected rejected: {text!r} -> {decision.reason}"
    )
    assert decision.reason


def test_ws_server_send_subtitle_broadcasts_fallback_for_russian() -> None:
    """Defense-in-depth: RobotWebSocketServer.send_subtitle với tiếng Nga broadcast fallback, không raw."""
    import importlib
    ws_server = importlib.import_module("ws_server")

    server = ws_server.RobotWebSocketServer.__new__(ws_server.RobotWebSocketServer)
    server.clients = set()
    broadcast_calls = []

    def fake_broadcast(payload):
        broadcast_calls.append(payload)

    server.broadcast_sync = fake_broadcast  # type: ignore[assignment]

    russian = "Что такое мехатроника?"
    server.send_subtitle(russian)

    assert broadcast_calls, "send_subtitle phải broadcast ít nhất một payload"
    joined = " ".join(str(p) for p in broadcast_calls)
    assert russian not in joined
    assert OUTPUT_LANGUAGE_FALLBACK in joined


def test_ws_server_send_subtitle_typing_prefix_insufficient_signal_is_skipped() -> None:
    """Prefix typing=True chưa đủ tín hiệu Việt không được broadcast (không fallback, không raw)."""
    import importlib
    ws_server = importlib.import_module("ws_server")

    server = ws_server.RobotWebSocketServer.__new__(ws_server.RobotWebSocketServer)
    server.clients = set()
    broadcast_calls = []

    def fake_broadcast(payload):
        broadcast_calls.append(payload)

    server.broadcast_sync = fake_broadcast  # type: ignore[assignment]

    # Full caption tagged hợp lệ được gửi trước (typing=False).
    full_caption = "Dạ, em chào thầy cô ạ."
    server.send_subtitle(full_caption, typing=False, message_id="seg-1")
    assert len(broadcast_calls) == 1
    assert broadcast_calls[0]["text"] == full_caption
    assert broadcast_calls[0]["message_id"] == "seg-1"

    # Prefix ngắn typing=True chưa đủ tín hiệu Việt: KHÔNG broadcast gì thêm.
    server.send_subtitle("PLC", typing=True, message_id="seg-1")
    assert len(broadcast_calls) == 1, (
        f"prefix typing không đủ tín hiệu phải bị bỏ qua, got {broadcast_calls[1:]!r}"
    )
    joined = " ".join(str(p) for p in broadcast_calls)
    assert OUTPUT_LANGUAGE_FALLBACK not in joined
    assert "PLC" not in joined or full_caption in joined

    # Prefix hợp lệ tiếp theo cùng ID vẫn được broadcast bình thường.
    valid_prefix = "Dạ, em chào"
    server.send_subtitle(valid_prefix, typing=True, message_id="seg-1")
    assert len(broadcast_calls) == 2
    assert broadcast_calls[1]["text"] == valid_prefix
    assert broadcast_calls[1]["typing"] is True
    assert broadcast_calls[1]["message_id"] == "seg-1"


def test_ws_server_send_subtitle_russian_typing_false_still_fallback() -> None:
    """typing=False với ngoại ngữ vẫn fail-closed: broadcast fallback, không raw."""
    import importlib
    ws_server = importlib.import_module("ws_server")

    server = ws_server.RobotWebSocketServer.__new__(ws_server.RobotWebSocketServer)
    server.clients = set()
    broadcast_calls = []

    def fake_broadcast(payload):
        broadcast_calls.append(payload)

    server.broadcast_sync = fake_broadcast  # type: ignore[assignment]

    russian = "Что такое мехатроника?"
    server.send_subtitle(russian, typing=False, message_id="seg-ru")

    assert len(broadcast_calls) == 1
    assert broadcast_calls[0]["text"] == OUTPUT_LANGUAGE_FALLBACK
    assert broadcast_calls[0]["message_id"] == "seg-ru"
    joined = " ".join(str(p) for p in broadcast_calls)
    assert russian not in joined


def test_download_tts_russian_only_synthesizes_fallback() -> None:
    """Defense-in-depth: download_tts với tiếng Nga chỉ synthesize fallback, return_meta.text là fallback đã normalize."""
    import importlib
    tts_stream = importlib.import_module("tts_stream")

    synthesized = []

    def fake_synthesize(text, voice_style=None):
        synthesized.append(text)
        return b"audio_bytes"

    russian = "Что такое мехатроника?"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(tts_stream, "_synthesize_edge_tts", fake_synthesize)
        result = tts_stream.download_tts(russian)

    if isinstance(result, tuple):
        audio, meta = result
        meta_text = getattr(meta, "text", None) if not isinstance(meta, dict) else meta.get("text")
    else:
        audio, meta_text = result, None

    assert synthesized, "_synthesize_edge_tts phải được gọi"
    for t in synthesized:
        assert russian not in (t or "")
        assert OUTPUT_LANGUAGE_FALLBACK in (t or "")
    if meta_text is not None:
        assert russian not in meta_text
        assert OUTPUT_LANGUAGE_FALLBACK in meta_text


def _call_download_tts(tts_stream, text):
    """Gọi download_tts và trả (audio, meta) chuẩn hóa tuple/dict/attr."""
    result = tts_stream.download_tts(text, return_meta=True)
    if isinstance(result, tuple):
        audio, meta = result
    else:
        audio, meta = result, None
    return audio, meta


def _call_download_tts_prevalidated(tts_stream, text):
    """Gọi download_tts với prevalidated=True và trả (audio, meta) chuẩn hóa."""
    result = tts_stream.download_tts(text, return_meta=True, prevalidated=True)
    if isinstance(result, tuple):
        audio, meta = result
    else:
        audio, meta = result, None
    return audio, meta


def _meta_text(meta):
    if meta is None:
        return None
    if isinstance(meta, dict):
        return meta.get("text")
    return getattr(meta, "text", None)


def _meta_reason(meta):
    if meta is None:
        return None
    if isinstance(meta, dict):
        return meta.get("reason") or meta.get("error") or meta.get("status")
    return (
        getattr(meta, "reason", None)
        or getattr(meta, "error", None)
        or getattr(meta, "status", None)
    )


def test_download_tts_vietnamese_technical_segments_synthesize_normalized_source() -> None:
    """Regression: câu Việt kỹ thuật nhiều segment có PLC/SCADA phải synthesize text gốc đã normalize,
    không được thay bằng OUTPUT_LANGUAGE_FALLBACK do transliteration tạo foreign_language_markers.
    """
    import importlib
    tts_stream = importlib.import_module("tts_stream")

    synthesized = []

    def fake_synthesize(text, voice_style=None):
        synthesized.append(text)
        return b"audio_bytes"

    segments = [
        "Tự động hóa dùng PLC và SCADA để điều khiển dây chuyền sản xuất.",
        "Hệ thống SCADA thu thập dữ liệu từ nhiều PLC trong nhà máy.",
        "Kỹ sư cơ điện tử lập trình PLC, cấu hình SCADA và kiểm tra tín hiệu I/O.",
    ]

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(tts_stream, "_synthesize_edge_tts", fake_synthesize)
        for segment in segments:
            audio, meta = _call_download_tts(tts_stream, segment)
            assert audio, f"segment phải có audio: {segment!r}"
            meta_text = _meta_text(meta)
            if meta_text is not None:
                assert OUTPUT_LANGUAGE_FALLBACK not in meta_text, (
                    f"segment Việt kỹ thuật không được fallback: {segment!r} -> {meta_text!r}"
                )

    assert synthesized, "_synthesize_edge_tts phải được gọi cho segment Việt kỹ thuật"
    assert synthesized == [tts_stream.normalize_tts_text(segment) for segment in segments]


def test_download_tts_prevalidated_short_vietnamese_segment_no_fallback() -> None:
    """Regression: segment ngắn 'Có.' thuộc full answer AI/AIoT đã validate allowed,
    khi gọi download_tts(prevalidated=True) phải synthesize 'Có.' chứ không OUTPUT_LANGUAGE_FALLBACK.
    """
    import importlib
    tts_stream = importlib.import_module("tts_stream")

    full_answer = "Có. Cơ điện tử học AI được và ứng dụng AIoT trong robot."
    segment = "Có."

    # Toàn câu phải được language guard chấp nhận (allowed) để làm tiền đề.
    decision = validate_vietnamese_text(full_answer)
    assert decision.allowed, (
        f"full answer AI/AIoT phải allowed, nhận: {decision!r}"
    )

    synthesized = []

    def fake_synthesize(text, voice_style=None):
        synthesized.append(text)
        return b"audio_bytes"

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(tts_stream, "_synthesize_edge_tts", fake_synthesize)
        audio, meta = _call_download_tts_prevalidated(tts_stream, segment)

    assert audio, "segment prevalidated phải có audio"
    meta_text = _meta_text(meta)
    if meta_text is not None:
        assert OUTPUT_LANGUAGE_FALLBACK not in meta_text, (
            f"segment prevalidated không được fallback: {meta_text!r}"
        )
    assert synthesized, "_synthesize_edge_tts phải được gọi cho segment prevalidated"
    assert synthesized == [tts_stream.normalize_tts_text(segment)], (
        f"phải synthesize đúng text segment, nhận: {synthesized!r}"
    )


@pytest.mark.parametrize(
    "text",
    [
        "Có.",
        "có.",
        "CÓ.",
        "  Có.  ",
        "Dạ.",
        "dạ.",
        "DẠ.",
        "  Dạ.  ",
    ],
)
def test_validate_vietnamese_text_short_vietnamese_one_word_allowed(text: str) -> None:
    """Regression: 'Có.'/'Dạ.' (kể cả case/whitespace) là lời Việt một từ hợp lệ, phải allowed."""
    decision = validate_vietnamese_text(text)
    assert decision.allowed, (
        f"'{text}' phải allowed (lời Việt một từ hợp lệ), nhận: {decision!r}"
    )


@pytest.mark.parametrize(
    "text",
    [
        "Bonjour.",
        "Hola.",
        "Gracias.",
        "Hello.",
        "Merci.",
    ],
)
def test_validate_vietnamese_text_foreign_one_word_rejected(text: str) -> None:
    """Regression: ngoại ngữ một từ vẫn bị từ chối (không nới guard)."""
    decision = validate_vietnamese_text(text)
    assert not decision.allowed, (
        f"'{text}' phải bị từ chối (ngoại ngữ một từ), nhận: {decision!r}"
    )


def test_ws_server_send_subtitle_prevalidated_keeps_text_and_id() -> None:
    """Regression: send_subtitle('Có.', message_id='seg-1', prevalidated=True) giữ đúng text/id;
    send_subtitle('Có.', message_id='seg-2') mặc định cũng giữ 'Có.' (lời Việt một từ hợp lệ);
    send_subtitle('Bonjour.', message_id='seg-3') mặc định vẫn fallback và giữ message_id.
    """
    import importlib
    ws_server = importlib.import_module("ws_server")

    server = ws_server.RobotWebSocketServer.__new__(ws_server.RobotWebSocketServer)
    server.clients = set()
    broadcast_calls = []

    def fake_broadcast(payload):
        broadcast_calls.append(payload)

    server.broadcast_sync = fake_broadcast  # type: ignore[assignment]

    # prevalidated=True: giữ đúng text và message_id.
    server.send_subtitle("Có.", message_id="seg-1", prevalidated=True)
    assert broadcast_calls, "send_subtitle prevalidated phải broadcast"
    joined_prevalidated = " ".join(str(p) for p in broadcast_calls)
    assert "Có." in joined_prevalidated, (
        f"prevalidated phải giữ text 'Có.', nhận: {joined_prevalidated!r}"
    )
    assert "seg-1" in joined_prevalidated, (
        f"prevalidated phải giữ message_id 'seg-1', nhận: {joined_prevalidated!r}"
    )
    assert OUTPUT_LANGUAGE_FALLBACK not in joined_prevalidated, (
        "prevalidated không được chèn OUTPUT_LANGUAGE_FALLBACK"
    )

    # Mặc định (không prevalidated): 'Có.' là lời Việt một từ hợp lệ, phải giữ nguyên.
    broadcast_calls.clear()
    server.send_subtitle("Có.", message_id="seg-2")
    assert broadcast_calls, "send_subtitle mặc định phải broadcast"
    joined_default = " ".join(str(p) for p in broadcast_calls)
    assert "Có." in joined_default, (
        f"mặc định phải giữ 'Có.' (lời Việt một từ hợp lệ), nhận: {joined_default!r}"
    )
    assert OUTPUT_LANGUAGE_FALLBACK not in joined_default, (
        f"mặc định không được fallback cho 'Có.', nhận: {joined_default!r}"
    )
    assert "seg-2" in joined_default, (
        f"mặc định phải giữ message_id 'seg-2', nhận: {joined_default!r}"
    )

    # Mặc định với ngoại ngữ một từ: vẫn fallback và giữ message_id.
    broadcast_calls.clear()
    server.send_subtitle("Bonjour.", message_id="seg-3")
    assert broadcast_calls, "send_subtitle mặc định phải broadcast"
    joined_foreign = " ".join(str(p) for p in broadcast_calls)
    assert OUTPUT_LANGUAGE_FALLBACK in joined_foreign, (
        f"mặc định phải fallback cho 'Bonjour.', nhận: {joined_foreign!r}"
    )
    assert "seg-3" in joined_foreign, (
        f"mặc định phải giữ message_id 'seg-3', nhận: {joined_foreign!r}"
    )


def test_download_tts_foreign_script_still_synthesizes_fallback() -> None:
    """Text ngoại ngữ/script vẫn phải synthesize fallback, không đọc nguyên văn."""
    import importlib
    tts_stream = importlib.import_module("tts_stream")

    synthesized = []

    def fake_synthesize(text, voice_style=None):
        synthesized.append(text)
        return b"audio_bytes"

    foreign = "Что такое мехатроника?"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(tts_stream, "_synthesize_edge_tts", fake_synthesize)
        audio, meta = _call_download_tts(tts_stream, foreign)

    assert synthesized, "_synthesize_edge_tts phải được gọi cho foreign input"
    for t in synthesized:
        assert foreign not in (t or ""), f"không được synthesize nguyên văn foreign: {t!r}"
        assert OUTPUT_LANGUAGE_FALLBACK in (t or ""), f"foreign phải dùng fallback: {t!r}"
    meta_text = _meta_text(meta)
    if meta_text is not None:
        assert foreign not in meta_text
        assert OUTPUT_LANGUAGE_FALLBACK in meta_text


def test_download_tts_empty_input_returns_empty_text_meta_without_synthesis() -> None:
    """Input rỗng không synthesize, return_meta phải báo empty_text."""
    import importlib
    tts_stream = importlib.import_module("tts_stream")

    synthesized = []

    def fake_synthesize(text, voice_style=None):
        synthesized.append(text)
        return b"audio_bytes"

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(tts_stream, "_synthesize_edge_tts", fake_synthesize)
        audio, meta = _call_download_tts(tts_stream, "   ")

    assert not synthesized, "input rỗng không được gọi _synthesize_edge_tts"
    assert not audio, "input rỗng không được trả audio"
    meta_text = _meta_text(meta)
    meta_reason = _meta_reason(meta)
    assert meta_text == "", f"return_meta.text phải rỗng: {meta_text!r}"
    assert meta_reason == "empty_text", f"return_meta phải báo empty_text: {meta_reason!r}"


def test_synthesize_edge_tts_no_boundary_kwarg_and_returns_mp3_bytes() -> None:
    """Regression: _synthesize_edge_tts không truyền boundary, dùng voice vi-VN-NamMinhNeural, trả bytes MP3."""
    import asyncio
    import importlib
    import types

    tts_stream = importlib.import_module("tts_stream")

    # MP3 frame tối thiểu hợp lệ (header 0xFF 0xFB + payload) để validator chấp nhận.
    fake_mp3 = b"\xff\xfb\x90\x00" + b"\x00" * 512

    captured: dict = {}

    class _FakeCommunicate:
        def __init__(self, text, voice=None, **kwargs):
            captured["text"] = text
            captured["voice"] = voice
            captured["kwargs"] = kwargs

        async def stream(self):
            yield {"type": "audio", "data": fake_mp3}

    fake_edge_tts = types.SimpleNamespace(Communicate=_FakeCommunicate)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(tts_stream, "edge_tts", fake_edge_tts, raising=False)
        result = tts_stream._synthesize_edge_tts("Xin chào, tôi là Adam.")

    assert "boundary" not in captured.get("kwargs", {}), (
        f"_synthesize_edge_tts không được truyền boundary: {captured.get('kwargs')!r}"
    )
    assert captured.get("voice") == "vi-VN-NamMinhNeural", (
        f"voice phải là vi-VN-NamMinhNeural: {captured.get('voice')!r}"
    )
    assert isinstance(result, (bytes, bytearray)), f"phải trả bytes: {type(result)!r}"
    assert bytes(result) == fake_mp3, "bytes trả về phải khớp audio stream"


def test_decision_is_frozen_dataclass() -> None:
    decision = validate_vietnamese_text("Cơ điện tử là gì?")
    with pytest.raises(Exception):
        decision.allowed = False  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Regression: Azure Speech REST fallback cùng voice vi-VN-NamMinhNeural
# ---------------------------------------------------------------------------

_AZURE_VOICE = "vi-VN-NamMinhNeural"
_AZURE_MP3 = b"\xff\xfb\x90\x00" + b"\x00" * 512


def _azure_env(monkeypatch, key=None, region=None):
    for name in ("AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION"):
        monkeypatch.delenv(name, raising=False)
    if key is not None:
        monkeypatch.setenv("AZURE_SPEECH_KEY", key)
    if region is not None:
        monkeypatch.setenv("AZURE_SPEECH_REGION", region)


def _patch_urlopen(monkeypatch, tts_stream, recorder):
    class _Resp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return _AZURE_MP3

    def _fake_urlopen(req, timeout=None):
        recorder["called"] = True
        recorder["url"] = getattr(req, "full_url", None) or getattr(req, "get_full_url", lambda: None)()
        recorder["headers"] = {k.lower(): v for k, v in req.header_items()}
        recorder["body"] = req.data
        recorder["timeout"] = timeout
        return _Resp()

    monkeypatch.setattr(tts_stream.urllib.request, "urlopen", _fake_urlopen)


def _patch_urlopen_read_fail_once(monkeypatch, tts_stream, recorder):
    """First urlopen/read raises IncompleteRead, second returns valid MP3. Counts calls."""
    import http.client

    calls = {"n": 0}

    class _Resp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return _AZURE_MP3

    class _BadResp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            raise http.client.IncompleteRead(b"partial", 100)

    def _fake_urlopen(req, timeout=None):
        calls["n"] += 1
        recorder["called"] = True
        recorder.setdefault("urls", []).append(
            getattr(req, "full_url", None) or getattr(req, "get_full_url", lambda: None)()
        )
        if calls["n"] == 1:
            return _BadResp()
        return _Resp()

    monkeypatch.setattr(tts_stream.urllib.request, "urlopen", _fake_urlopen)
    recorder["calls"] = calls


def test_azure_fallback_skipped_without_env_and_no_network(monkeypatch) -> None:
    """Edge trả None + thiếu AZURE_SPEECH_KEY/REGION -> không gọi urllib, meta failed."""
    import importlib

    tts_stream = importlib.import_module("tts_stream")
    _azure_env(monkeypatch)
    monkeypatch.setattr(
        tts_stream, "_synthesize_edge_tts", lambda text, voice_style=None: None
    )

    recorder: dict = {}
    _patch_urlopen(monkeypatch, tts_stream, recorder)

    audio, meta = tts_stream.download_tts("Xin chào, tôi là Adam.", return_meta=True)

    assert recorder.get("called") is not True, "thiếu env không được gọi Azure"
    assert meta.get("provider") != "azure_speech", f"không được báo azure_speech: {meta!r}"
    assert meta.get("status") == "failed" or meta.get("ok") is False, f"meta phải failed: {meta!r}"


def test_azure_fallback_posts_regional_url_with_escaped_ssml(monkeypatch) -> None:
    """Edge None + đủ env -> POST đúng regional URL, key header, SSML escaped, voice đúng, provider azure_speech."""
    import importlib

    tts_stream = importlib.import_module("tts_stream")
    _azure_env(monkeypatch, key="test-key-not-real", region="southeastasia")
    monkeypatch.setattr(
        tts_stream, "_synthesize_edge_tts", lambda text, voice_style=None: None
    )

    recorder: dict = {}
    _patch_urlopen(monkeypatch, tts_stream, recorder)

    text = "Cơ điện tử và tự động hóa & điều khiển khác nhau thế nào?"
    audio, meta = tts_stream.download_tts(text, return_meta=True)

    assert recorder.get("called") is True, "đủ env phải gọi Azure"
    assert recorder["url"] == (
        "https://southeastasia.tts.speech.microsoft.com/cognitiveservices/v1"
    ), f"URL regional sai: {recorder['url']!r}"
    headers = recorder["headers"]
    assert headers.get("ocp-apim-subscription-key") == "test-key-not-real", "thiếu key header"
    assert "test-key-not-real" not in str(recorder.get("body", b"")), "không được nhét key vào body"
    body = recorder["body"].decode("utf-8")
    assert "&amp;" in body, f"SSML phải escape &: {body!r}"
    assert "& điều" not in body, "không được để & thô trong SSML"
    assert _AZURE_VOICE in body, f"voice phải là {_AZURE_VOICE}: {body!r}"
    assert "audio/mpeg" in headers.get("content-type", "") or "ssml" in headers.get("content-type", ""), (
        f"content-type sai: {headers.get('content-type')!r}"
    )
    assert isinstance(audio, (bytes, bytearray)), f"phải trả bytes MP3: {type(audio)!r}"
    assert audio == _AZURE_MP3, "audio phải khớp MP3 Azure"
    assert meta.get("provider") == "azure_speech", f"provider phải azure_speech: {meta!r}"


def test_azure_only_when_config_present_edge_not_called(monkeypatch) -> None:
    """Có key+region -> Azure-only cho cả lượt; Edge không được gọi."""
    import importlib

    tts_stream = importlib.import_module("tts_stream")
    _azure_env(monkeypatch, key="test-key-not-real", region="southeastasia")

    def _edge_forbidden(text, voice_style=None):
        raise AssertionError("Edge không được gọi khi Azure config hợp lệ")

    monkeypatch.setattr(tts_stream, "_synthesize_edge_tts", _edge_forbidden)

    recorder: dict = {}
    _patch_urlopen(monkeypatch, tts_stream, recorder)

    audio, meta = tts_stream.download_tts("Xin chào, tôi là Adam.", return_meta=True)

    assert recorder.get("called") is True, "Azure phải được gọi khi có key+region"
    assert audio == _AZURE_MP3, "audio phải khớp MP3 Azure"
    assert meta.get("provider") == "azure_speech", f"provider phải azure_speech: {meta!r}"


def test_azure_request_failure_no_audio_edge_not_called(monkeypatch) -> None:
    """Azure lỗi -> không audio, không fallback Edge."""
    import importlib

    tts_stream = importlib.import_module("tts_stream")
    _azure_env(monkeypatch, key="test-key-not-real", region="southeastasia")

    def _edge_forbidden(text, voice_style=None):
        raise AssertionError("Edge không được gọi khi Azure config hợp lệ")

    monkeypatch.setattr(tts_stream, "_synthesize_edge_tts", _edge_forbidden)
    monkeypatch.setattr(
        tts_stream, "_synthesize_azure_speech", lambda *a, **k: None
    )

    audio, meta = tts_stream.download_tts("Xin chào, tôi là Adam.", return_meta=True)

    assert not audio, f"Azure lỗi phải trả no-audio: {audio!r}"
    assert meta.get("provider") != "edge_tts", f"không được fallback Edge: {meta!r}"


def test_azure_incomplete_read_retries_once_same_request(monkeypatch) -> None:
    """IncompleteRead lần 1, lần 2 MP3 hợp lệ -> retry đúng một lần, cùng URL, trả audio."""
    import importlib

    tts_stream = importlib.import_module("tts_stream")
    _azure_env(monkeypatch, key="test-key-not-real", region="southeastasia")
    monkeypatch.setattr(
        tts_stream, "_synthesize_edge_tts",
        lambda text, voice_style=None: (_ for _ in ()).throw(
            AssertionError("Edge không được gọi khi Azure config hợp lệ")
        ),
    )

    recorder: dict = {}
    _patch_urlopen_read_fail_once(monkeypatch, tts_stream, recorder)

    audio, meta = tts_stream.download_tts("Xin chào, tôi là Adam.", return_meta=True)

    assert recorder["calls"]["n"] == 2, f"phải retry đúng một lần: {recorder['calls']['n']}"
    urls = recorder.get("urls", [])
    assert len(urls) == 2 and urls[0] == urls[1], f"retry phải cùng URL: {urls!r}"
    assert audio == _AZURE_MP3, "sau retry phải trả MP3 hợp lệ"
    assert meta.get("provider") == "azure_speech", f"provider phải azure_speech: {meta!r}"


def test_azure_incomplete_read_then_fail_returns_no_audio(monkeypatch) -> None:
    """Lần 1 IncompleteRead với partial ID3 >100 bytes, lần 2 fail -> không trả partial, không provider Azure."""
    import importlib
    import http.client
    import urllib.error

    tts_stream = importlib.import_module("tts_stream")
    _azure_env(monkeypatch, key="test-key-not-real", region="southeastasia")
    monkeypatch.setattr(
        tts_stream, "_synthesize_edge_tts",
        lambda text, voice_style=None: (_ for _ in ()).throw(
            AssertionError("Edge không được gọi khi Azure config hợp lệ")
        ),
    )

    partial_id3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 300
    calls = {"n": 0}

    class _Resp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            raise http.client.IncompleteRead(partial_id3)

    def _fake_urlopen(req, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return _Resp()
        raise urllib.error.URLError("retry failed")

    monkeypatch.setattr(tts_stream.urllib.request, "urlopen", _fake_urlopen)

    audio, meta = tts_stream.download_tts("Xin chào, tôi là Adam.", return_meta=True)

    assert calls["n"] == 2, f"phải retry đúng một lần: {calls['n']}"
    assert not audio, f"không được trả partial bytes khi cả 2 lần fail: {audio!r}"
    assert meta.get("provider") != "azure_speech", f"không provider Azure: {meta!r}"
    assert meta.get("provider") != "edge_tts", f"không fallback Edge: {meta!r}"


def test_azure_http_4xx_no_retry(monkeypatch) -> None:
    """HTTP 4xx -> không retry, không audio, không fallback Edge."""
    import importlib
    import urllib.error

    tts_stream = importlib.import_module("tts_stream")
    _azure_env(monkeypatch, key="test-key-not-real", region="southeastasia")

    calls = {"n": 0}

    def _fake_urlopen(req, timeout=None):
        calls["n"] += 1
        raise urllib.error.HTTPError(
            getattr(req, "full_url", "") or "", 401, "Unauthorized", {}, None
        )

    monkeypatch.setattr(tts_stream.urllib.request, "urlopen", _fake_urlopen)
    monkeypatch.setattr(
        tts_stream, "_synthesize_edge_tts",
        lambda text, voice_style=None: (_ for _ in ()).throw(
            AssertionError("Edge không được gọi khi Azure config hợp lệ")
        ),
    )

    audio, meta = tts_stream.download_tts("Xin chào, tôi là Adam.", return_meta=True)

    assert calls["n"] == 1, f"HTTP 4xx không được retry: {calls['n']}"
    assert not audio, f"HTTP 4xx phải trả no-audio: {audio!r}"
    assert meta.get("provider") != "edge_tts", f"không được fallback Edge: {meta!r}"


def test_azure_fallback_invalid_region_no_network(monkeypatch) -> None:
    """Region không hợp lệ -> không gọi mạng."""
    import importlib

    tts_stream = importlib.import_module("tts_stream")
    _azure_env(monkeypatch, key="test-key-not-real", region="not a region!!")
    monkeypatch.setattr(
        tts_stream, "_synthesize_edge_tts", lambda text, voice_style=None: None
    )

    recorder: dict = {}
    _patch_urlopen(monkeypatch, tts_stream, recorder)

    audio, meta = tts_stream.download_tts("Xin chào, tôi là Adam.", return_meta=True)

    assert recorder.get("called") is not True, "region invalid không được gọi mạng"
    assert meta.get("provider") != "azure_speech", f"không được báo azure_speech: {meta!r}"
