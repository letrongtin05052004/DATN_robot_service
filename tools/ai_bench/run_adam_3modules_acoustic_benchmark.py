#!/usr/bin/env python3
"""
Benchmark Âm Học Thực Tế (Physical Acoustic Over-The-Air) qua Loa & Micro Raspberry Pi 5
cho 3 Hạng mục nâng cấp của Robot ADAM:
  - Module 1: Chuẩn hóa ngữ âm ASR "kho" -> "khoa" (canon_khoa) & bảo toàn từ có dấu / kho công nghiệp.
  - Module 2: Hội thoại đa lượt (Multi-turn Context & Anaphora) - KHÔNG reset session giữa các lượt trong cùng kịch bản.
  - Module 3: Phòng ngự 2 lớp (Defense-in-Depth) chống cắt cụt câu trả lời.

Cấu hình quán cà phê:
  - Âm lượng giọng phát câu hỏi (Prompt Volume): 0.30 / 1.0
  - Âm lượng giọng trả lời của ADAM trên Pi 5 (SPEAKER_VOLUME_BOOST): 0.30 / 1.0
  - Loa Laptop: HOÀN TOÀN TẮT (0%)
"""

import os
import sys
import re
import json
import time
import csv
import hashlib
import argparse
import subprocess
import threading
from pathlib import Path
from typing import Dict, Any, List, Optional

import paho.mqtt.client as mqtt

PROJECT_ROOT = Path(__file__).resolve().parents[2]
AI_ADAM_DIR = PROJECT_ROOT / "robot_service" / "AI ADAM"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(AI_ADAM_DIR) not in sys.path:
    sys.path.insert(0, str(AI_ADAM_DIR))

from src.tts_stream import _synthesize_azure_speech, download_tts
from tools.ai_bench.run_rag_audio_benchmark import expand_all_abbreviations

VOICE_LISTENER_LOG = PROJECT_ROOT / "robot_service" / "log" / "voice_listener.log"
OUTPUT_RAW_CSV = PROJECT_ROOT / "outputs" / "ai_benchmark" / "raw" / "adam_3modules_acoustic_turns.csv"
OUTPUT_REPORT_JSON = PROJECT_ROOT / "outputs" / "ai_benchmark" / "results" / "adam_3modules_acoustic_results.json"

PI5_SSH = os.getenv("ADAM_PI5_SSH", "pi5@100.76.109.87")
PI5_MQTT_BROKER = os.getenv("ADAM_MQTT_BROKER", "100.76.109.87")
PI5_MQTT_PORT = int(os.getenv("ADAM_MQTT_PORT", "1883"))
LOCAL_PROMPT_DIR = Path("/tmp/adam_3modules_prompts")
REMOTE_PROMPT_DIR = "/tmp/adam_3modules_prompts"
SPEAKER_DEVICE = "plughw:CARD=sndrpigooglevoi,DEV=0"


def parse_latest_voice_listener_log(after_time: float = 0.0, log_path: Path = VOICE_LISTENER_LOG) -> Dict[str, str]:
    """Đọc thông tin STT, normalized_query, session_id và câu trả lời thực tế gần nhất từ voice_listener.log."""
    if not log_path.exists():
        return {}
    res: Dict[str, str] = {}
    try:
        with open(str(log_path), "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()[-120:]
        for line in reversed(lines):
            if after_time > 0:
                m_time = re.match(r"^\[(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\]", line)
                if m_time:
                    try:
                        line_ts = time.mktime(time.strptime(m_time.group(1), "%Y-%m-%d %H:%M:%S"))
                        if line_ts < (after_time - 2.0):
                            continue
                    except Exception:
                        pass
            if "🤖 [ROBOT ANSWER]:" in line and "answer" not in res:
                res["answer"] = line.split("🤖 [ROBOT ANSWER]:", 1)[1].strip()
            if "💬 [ANSWER EVIDENCE]" in line:
                m_sid = re.search(r"session_id=([^\s]+)", line)
                if m_sid and "session_id" not in res:
                    res["session_id"] = m_sid.group(1)
                m_prov = re.search(r"provider=([a-zA-Z0-9_]+)", line)
                if m_prov and "provider" not in res:
                    res["provider"] = m_prov.group(1)
                m_raw = re.search(r"raw_stt=(['\"])(.*?)\1", line)
                if m_raw and "raw_stt" not in res:
                    res["raw_stt"] = m_raw.group(2)
                m_norm = re.search(r"normalized=(['\"])(.*?)\1", line)
                if m_norm and "normalized_query" not in res:
                    res["normalized_query"] = m_norm.group(2)
            if "📋 [TURN EVIDENCE]" in line:
                m_sid = re.search(r"session_id=([^\s]+)", line)
                if m_sid and "session_id" not in res:
                    res["session_id"] = m_sid.group(1)
                m_raw = re.search(r"raw_stt=(['\"])(.*?)\1", line)
                if m_raw and "raw_stt" not in res:
                    res["raw_stt"] = m_raw.group(2)
                m_norm = re.search(r"normalized=(['\"])(.*?)\1", line)
                if m_norm and "normalized_query" not in res:
                    res["normalized_query"] = m_norm.group(2)
    except Exception:
        pass
    return res


SCENARIOS: List[Dict[str, Any]] = [
    # =========================================================================
    # MODULE 1: Chuẩn hóa ngữ âm ASR "kho" -> "khoa" (canon_khoa)
    # =========================================================================
    {
        "scenario_id": "M1_POS_1",
        "module": "Module 1 (canon_khoa)",
        "description": "Đọc 'trưởng kho cơ khí' -> Chuẩn hóa thành 'trưởng khoa cơ khí' & trả lời đúng",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, trưởng kho cơ khí là ai?",
                "preserve_literal_kho": True,
                "expect_any": ["nguyễn đức nam"],
                "forbid_any": [],
                "check_canon_khoa": "positive",
            }
        ],
    },
    {
        "scenario_id": "M1_POS_2",
        "module": "Module 1 (canon_khoa)",
        "description": "Đọc 'văn phòng kho cơ khí' -> Chuẩn hóa thành 'văn phòng khoa cơ khí' & trả lời đúng",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, văn phòng kho cơ khí nằm ở phòng nào?",
                "preserve_literal_kho": True,
                "expect_any": ["x03.01a", "tầng 3", "x03"],
                "forbid_any": [],
                "check_canon_khoa": "positive",
            }
        ],
    },
    {
        "scenario_id": "M1_POS_3",
        "module": "Module 1 (canon_khoa)",
        "description": "Đọc 'phó trưởng kho cơ khí' -> Chuẩn hóa thành 'phó trưởng khoa cơ khí' & nêu đủ 2 thầy",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, những ai là phó trưởng kho cơ khí?",
                "preserve_literal_kho": True,
                "expect_any": ["đường công truyền", "nguyễn vũ lân"],
                "forbid_any": [],
                "check_canon_khoa": "positive",
            }
        ],
    },
    {
        "scenario_id": "M1_NEG_1",
        "module": "Module 1 (canon_khoa)",
        "description": "Đối chứng từ có dấu 'khó' -> Tuyệt đối không biến 'khó' thành 'khoa'",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, môn chi tiết máy có khó không?",
                "preserve_literal_kho": True,
                "expect_any": ["chi tiết máy", "môn", "học", "kiến thức", "cơ khí"],
                "forbid_any": ["có khoa không"],
                "check_canon_khoa": "negative",
            }
        ],
    },

    # =========================================================================
    # MODULE 2: Hội thoại Đa lượt (Multi-turn Context & Anaphora)
    # =========================================================================
    {
        "scenario_id": "MT1_PERSON_CHAIN",
        "module": "Module 2 (Multi-turn Context)",
        "description": "Chuỗi 3 lượt: Hỏi Trưởng khoa -> Hỏi email thầy ấy -> Hỏi phòng làm việc thầy ấy (Không reset giữa các lượt)",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, ai là Trưởng khoa Cơ khí?",
                "expect_any": ["nguyễn đức nam"],
                "forbid_any": [],
            },
            {
                "turn_no": 2,
                "speech_text": "Cho xin email của thầy ấy?",
                "expect_any": ["nguyenducnam@iuh.edu.vn", "nguyễn đức nam"],
                "forbid_any": ["chưa rõ bạn đang hỏi"],
            },
            {
                "turn_no": 3,
                "speech_text": "Thầy ấy làm việc ở phòng nào?",
                "expect_any": ["x03.01b", "tầng 3", "trưởng khoa"],
                "forbid_any": ["chưa rõ bạn đang hỏi"],
            },
        ],
    },
    {
        "scenario_id": "MT2_ROOM_DEIXIS",
        "module": "Module 2 (Multi-turn Context)",
        "description": "Chuỗi 2 lượt: Hỏi phòng X03.06 -> Hỏi 'Phòng đó có những thiết bị thực hành gì?'",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, phòng X03.06 là phòng gì?",
                "expect_any": ["tự động hóa", "x03.06", "cơ điện tử", "lê ngọc trân"],
                "forbid_any": [],
            },
            {
                "turn_no": 2,
                "speech_text": "Phòng đó có những thiết bị thực hành gì?",
                "expect_any": ["x03.06", "lê ngọc trân", "trưởng bộ môn", "cơ điện tử"],
                "forbid_any": ["chưa rõ"],
            },
        ],
    },
    {
        "scenario_id": "MT3_ANTI_HIJACK",
        "module": "Module 2 (Multi-turn Anti-Hijack)",
        "description": "Chuỗi 3 lượt bẫy chống hút nhầm: Hỏi thầy Trân -> Đổi sang thầy Đặng Hoàng Minh -> Hỏi độc lập 'Phòng đo lường nằm ở phòng nào?'",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, thầy Lê Ngọc Trân dạy môn gì?",
                "expect_any": ["lê ngọc trân", "cơ điện tử", "robot", "điều khiển", "plc", "tự động"],
                "forbid_any": [],
            },
            {
                "turn_no": 2,
                "speech_text": "Thầy Đặng Hoàng Minh dạy môn gì?",
                "expect_any": ["đặng hoàng minh", "tự động", "điều khiển"],
                "forbid_any": ["lê ngọc trân"],
            },
            {
                "turn_no": 3,
                "speech_text": "Phòng đo lường nằm ở phòng nào?",
                "expect_any": ["x03.10", "tầng 3", "lầu 3", "đo lường"],
                "forbid_any": ["lê ngọc trân", "x03.06"],
            },
        ],
    },
    {
        "scenario_id": "MT4_CLOUD_AB_CHOICE",
        "module": "Module 2 (AI Cloud Multi-turn A/B Choice)",
        "description": "Chuỗi 3 lượt AI Cloud (DeepSeek): Hỏi 2 vấn đề A/B -> Chọn tìm hiểu vấn đề thứ hai (B) mà Adam vừa nói -> Hỏi Adam còn nhớ vừa nói về 2 loại nào không",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, trong cơ điện tử, cảm biến tiệm cận cảm ứng từ và cảm biến tiệm cận điện dung khác nhau thế nào?",
                "expect_any": ["cảm ứng từ", "điện dung", "kim loại", "từ trường", "điện trường"],
                "forbid_any": [],
                "expect_provider": "deepseek",
            },
            {
                "turn_no": 2,
                "speech_text": "Cho mình tìm hiểu kỹ hơn về loại thứ hai mà bạn vừa nói đi.",
                "expect_any": ["điện dung", "điện môi", "điện trường", "phi kim", "tiệm cận"],
                "forbid_any": ["chưa rõ"],
                "expect_provider": "deepseek",
            },
            {
                "turn_no": 3,
                "speech_text": "Bạn còn nhớ vừa nói về hai loại cảm biến nào không?",
                "expect_any": ["cảm ứng từ", "điện dung"],
                "forbid_any": ["chưa rõ", "không nhớ"],
                "expect_provider": "deepseek",
            },
        ],
    },

    # =========================================================================
    # MODULE 3: Phòng ngự 2 lớp (Defense-in-Depth: Rút gọn Tầng 1 & Cứu hộ Tầng 2)
    # =========================================================================
    {
        "scenario_id": "M3_DEFENSE_1",
        "module": "Module 3 (Defense-in-Depth)",
        "description": "Câu hỏi liệt kê môn học chuyên ngành Cơ điện tử -> Nêu gọn 3-4 môn tiêu biểu, không liệt kê 1, 2, 3, không bị cắt cụt",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, ngành Công nghệ Kỹ thuật Cơ điện tử học những môn chuyên ngành nào?",
                "expect_any": ["plc", "robot", "cơ điện tử", "điều khiển", "vi điều khiển", "tự động", "cảm biến", "scada", "cad"],
                "forbid_any": ["1.", "2.", "3."],
                "check_untruncated": True,
            }
        ],
    },
    {
        "scenario_id": "M3_DEFENSE_2",
        "module": "Module 3 (Defense-in-Depth)",
        "description": "Câu hỏi học thuật chuyên sâu về nguyên lý bộ điều khiển PID -> Trả lời hoàn chỉnh, không đứt gãy giữa chừng",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, nguyên lý hoạt động của bộ điều khiển PID là gì?",
                "expect_any": ["pid", "tỉ lệ", "tỷ lệ", "tích phân", "vi phân", "sai số"],
                "forbid_any": [],
                "check_untruncated": True,
            }
        ],
    },

    # =========================================================================
    # NHÓM BẢO CHỨNG TỔNG QUÁT HÓA (ANTI-MEMORIZATION / OOD ZERO-SHOT)
    # =========================================================================
    {
        "scenario_id": "OOD_M1_WAREHOUSE_NEG",
        "module": "Module 1 OOD (Kho xưởng công nghiệp)",
        "description": "Bẫy từ kho xưởng: 'kho vật tư' -> Tuyệt đối không biến thành 'khoa vật tư'",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, trong xưởng gia công cơ khí, người ta phân loại kho vật tư và dụng cụ cắt như thế nào?",
                "preserve_literal_kho": True,
                "expect_any": ["vật tư", "dụng cụ", "phôi", "dao", "vật liệu", "cơ khí", "phân loại"],
                "forbid_any": ["khoa vật tư"],
                "check_canon_khoa": "negative",
            }
        ],
    },
    {
        "scenario_id": "OOD_M1_FACULTY_UNION_POS",
        "module": "Module 1 OOD (Đoàn thể học vụ mới)",
        "description": "Từ vựng tổ chức mới: 'liên chi đoàn kho cơ khí' -> Chuẩn hóa thành 'khoa cơ khí'",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, liên chi đoàn kho cơ khí ở phòng nào?",
                "preserve_literal_kho": True,
                "expect_any": ["x03.01", "đoàn", "văn phòng", "nhà x", "lầu 3"],
                "forbid_any": [],
                "check_canon_khoa": "positive",
            }
        ],
    },
    {
        "scenario_id": "OOD_M2_DEPUTY_DEAN_CHAIN",
        "module": "Module 2 OOD (Nhân sự SQLite mới)",
        "description": "Chuỗi 3 lượt nhân sự mới: TS. Nguyễn Viễn Quốc -> Email thầy ấy -> Phòng làm việc thầy ấy (Không reset session)",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, thầy Nguyễn Viễn Quốc giữ chức vụ gì trong khoa?",
                "expect_any": ["phó trưởng khoa", "nguyễn viễn quốc"],
                "forbid_any": [],
            },
            {
                "turn_no": 2,
                "speech_text": "Cho xin email của thầy ấy?",
                "expect_any": ["nguyenvienquoc@iuh.edu.vn", "nguyễn viễn quốc"],
                "forbid_any": ["chưa rõ"],
            },
            {
                "turn_no": 3,
                "speech_text": "Thầy ấy làm việc ở phòng nào?",
                "expect_any": ["x03.02b", "x03", "lầu 3", "tầng 3", "phó trưởng khoa", "cơ điện tử"],
                "forbid_any": ["chưa rõ"],
            },
        ],
    },
    {
        "scenario_id": "OOD_M2_CLOUD_OPTION_A",
        "module": "Module 2 OOD (AI Cloud Chọn Phương án 1/A)",
        "description": "Chuỗi 3 lượt AI Cloud: So sánh Động cơ bước vs Servo -> Chọn loại thứ nhất (A - Động cơ bước) -> Hỏi lại trí nhớ phiên",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, trong kỹ thuật điều khiển, động cơ bước và động cơ servo khác nhau cơ bản thế nào?",
                "expect_any": ["động cơ bước", "servo", "xung", "vòng hở", "vòng kín", "encoder"],
                "forbid_any": [],
                "expect_provider": "deepseek",
            },
            {
                "turn_no": 2,
                "speech_text": "Cho mình tìm hiểu sâu hơn về loại thứ nhất mà bạn vừa nói đi.",
                "expect_any": ["động cơ bước", "bước", "xung", "mô-men", "mất bước", "vi bước"],
                "forbid_any": ["chưa rõ", "loại thứ hai là động cơ servo"],
                "expect_provider": "deepseek",
            },
            {
                "turn_no": 3,
                "speech_text": "Bạn còn nhớ vừa nói về hai loại động cơ nào không?",
                "expect_any": ["động cơ bước", "servo"],
                "forbid_any": ["chưa rõ", "không nhớ"],
                "expect_provider": "deepseek",
            },
        ],
    },
    {
        "scenario_id": "OOD_M3_INVERTER_DEFENSE",
        "module": "Module 3 OOD (Câu hỏi Biến tần chuyên sâu)",
        "description": "Câu hỏi học thuật chuyên sâu về nguyên lý biến tần (Inverter/VFD) -> Trả lời hoàn chỉnh không cụt",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, nguyên lý hoạt động cơ bản của biến tần dùng trong điều khiển động cơ là gì?",
                "expect_any": ["biến tần", "chỉnh lưu", "nghịch lưu", "tần số", "điện áp", "động cơ"],
                "forbid_any": [],
                "check_untruncated": True,
            }
        ],
    },

    # =========================================================================
    # 3 KỊCH BẢN BENCHMARK TOÀN DIỆN THỰC TẾ (BENCHMARK 3 SCENARIOS LIỀN MẠCH)
    # Thỏa mãn đủ 6 yêu cầu:
    # 1. CSDL SQLite (nhân sự, phòng ban, ngành học)
    # 2. Website Khoa Cơ khí (quy định 144 tín chỉ cấp bằng kỹ sư, thực tập HK2)
    # 3. Địa điểm ADAM phục vụ (Nhà X, Lầu 3, Trường ĐH Công nghiệp TP.HCM - IUH)
    # 4. Gọi AI Cloud DeepSeek
    # 5. Trí nhớ phiên đa lượt (Session memory / Anaphora / Chọn phương án B)
    # 6. Cơ chế 2 lớp bảo vệ (Layer 1 Concise Local + Layer 2 DeepSeek Rescue + D7b)
    # =========================================================================
    {
        "scenario_id": "SCENARIO_1_CAMPUS_AND_MAJORS",
        "module": "Kịch bản 1: Địa điểm & Ngành học (CSDL SQLite + Phiên)",
        "description": "Tân sinh viên tìm hiểu Địa điểm phục vụ & Ngành học Khoa Cơ khí (5 lượt liền mạch)",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, văn phòng Khoa Công nghệ Cơ khí nằm ở phòng nào và lầu mấy của Nhà X?",
                "expect_any": ["x03.01a", "lầu 3", "tầng 3", "nhà x", "văn phòng"],
                "forbid_any": [],
                "expect_provider": "local",
            },
            {
                "turn_no": 2,
                "speech_text": "Khoa Cơ khí có những ngành đào tạo đại học nào?",
                "expect_any": ["công nghệ kỹ thuật cơ khí", "chế tạo máy", "cơ điện tử"],
                "forbid_any": [],
                "expect_provider": "local",
            },
            {
                "turn_no": 3,
                "speech_text": "Ngành thứ ba bạn vừa kể là gì?",
                "expect_any": ["cơ điện tử", "công nghệ kỹ thuật cơ điện tử"],
                "forbid_any": [],
                "expect_provider": "local",
            },
            {
                "turn_no": 4,
                "speech_text": "Ai đang làm Trưởng bộ môn ngành Cơ điện tử vậy Adam?",
                "expect_any": ["lê ngọc trân"],
                "forbid_any": [],
                "expect_provider": "local",
            },
            {
                "turn_no": 5,
                "speech_text": "Cho xin email và phòng làm việc của thầy ấy?",
                "expect_any": ["x03.06", "lê ngọc trân", "lengoctran@iuh.edu.vn", "trưởng bộ môn"],
                "forbid_any": [],
                "expect_provider": "local",
            },
        ],
    },
    {
        "scenario_id": "SCENARIO_2_NOTICES_AND_WAREHOUSE",
        "module": "Kịch bản 2: Thông báo Học vụ & OOD Kho xưởng (Web Docs + Phiên + OOD)",
        "description": "Sinh viên tra cứu Thông báo Học vụ, Thủ tục Thực tập & Bẫy kho xưởng (5 lượt liền mạch)",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, theo quy định của khoa, sinh viên tốt nghiệp đại học được cấp bằng gì và cần tích lũy bao nhiêu tín chỉ?",
                "expect_any": ["144 tín chỉ", "kỹ sư"],
                "forbid_any": [],
                "expect_provider": "local",
            },
            {
                "turn_no": 2,
                "speech_text": "Theo thông báo của khoa, sinh viên nộp đơn đăng ký thực tập doanh nghiệp học kỳ hai ở phòng nào?",
                "expect_any": ["x03.01a", "giáo vụ khoa", "văn phòng", "x3.01a"],
                "forbid_any": [],
                "expect_provider": "local",
            },
            {
                "turn_no": 3,
                "speech_text": "Adam có nhớ phòng giáo vụ khoa bạn vừa nhắc tới là phòng nào không?",
                "expect_any": ["x03.01a", "x3.01a", "nhà x", "lầu 3", "văn phòng"],
                "forbid_any": [],
                "expect_provider": "local",
            },
            {
                "turn_no": 4,
                "speech_text": "Trong xưởng gia công cơ khí, kho phôi và kho vật tư được quản lý thế nào?",
                "preserve_literal_kho": True,
                "expect_any": ["kho", "phôi", "vật tư", "dao", "kệ", "phiếu", "quản lý", "vật liệu"],
                "forbid_any": ["khoa vật tư"],
                "check_canon_khoa": "negative",
                "expect_provider": "deepseek",
            },
            {
                "turn_no": 5,
                "speech_text": "Khoa mình hiện có những Phó Trưởng khoa nào vậy Adam?",
                "expect_any": ["đường công truyền", "nguyễn viễn quốc", "phó trưởng khoa"],
                "forbid_any": [],
                "expect_provider": "local",
            },
        ],
    },
    {
        "scenario_id": "SCENARIO_3_TECH_CLOUD_AND_DEFENSE",
        "module": "Kịch bản 3: Kỹ thuật AI Cloud & Phòng thủ 2 lớp (Cloud + Phiên A/B + Defense + D7b)",
        "description": "Kỹ sư Doanh nghiệp tìm hiểu Kỹ thuật & Kiểm tra Phòng thủ 2 lớp (5 lượt liền mạch)",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, trong hệ thống cơ điện tử, phương pháp điều khiển PID và điều khiển mờ khác nhau cơ bản thế nào?",
                "expect_any": ["pid", "điều khiển mờ", "tỉ lệ", "tích phân", "vi phân", "luật", "sai số"],
                "forbid_any": [],
                "expect_provider": "deepseek",
            },
            {
                "turn_no": 2,
                "speech_text": "Bạn hãy giải thích rõ hơn về phương pháp thứ hai là điều khiển mờ đi.",
                "expect_any": ["điều khiển mờ", "mờ", "ngôn ngữ", "luật", "giải mờ", "nếu"],
                "forbid_any": [],
                "expect_provider": "deepseek",
            },
            {
                "turn_no": 3,
                "speech_text": "Adam ơi, ngành Công nghệ Kỹ thuật Cơ điện tử học những môn chuyên ngành nào?",
                "expect_any": ["cơ điện tử", "tự động hóa", "điều khiển", "robot", "cơ khí", "lập trình", "điện tử"],
                "forbid_any": ["1.", "2.", "3."],
                "check_untruncated": True,
                "expect_provider": "local",
            },
            {
                "turn_no": 4,
                "speech_text": "Adam ơi, trong xưởng gia công cơ khí, người ta phân loại kho vật tư và dụng cụ cắt như thế nào?",
                "preserve_literal_kho": True,
                "expect_any": ["kho", "vật tư", "dụng cụ", "dao", "phân loại", "phôi", "gia công"],
                "check_untruncated": True,
                "expect_provider": "deepseek",
            },
            {
                "turn_no": 5,
                "speech_text": "Thầy Nguyễn Đức Nam Trưởng khoa có chuyên môn và lĩnh vực nghiên cứu là gì?",
                "expect_any": ["nguyễn đức nam", "chế tạo máy", "kỹ thuật cơ khí", "chuyên môn", "trưởng khoa"],
                "forbid_any": [],
                "expect_provider": "local",
            },
        ],
    },
    {
        "scenario_id": "INSTITUTION_OVERVIEW_2Q",
        "module": "Giới thiệu Trường ĐH Công nghiệp TP.HCM & Khoa Cơ khí",
        "description": "Hai câu hỏi bắt buộc: Giới thiệu trường IUH và Giới thiệu Khoa Công nghệ Cơ khí",
        "turns": [
            {
                "turn_no": 1,
                "speech_text": "Adam ơi, giới thiệu sơ về trường đại học công nghiệp TP. HCM?",
                "expect_any": ["đại học công nghiệp", "iuh", "bộ công thương", "hạnh thông", "thành phố hồ chí minh", "1956", "abet"],
                "forbid_any": ["quận gò vấp", "ngoài phạm vi", "chưa có dữ liệu", "chưa hoàn tất"],
                "expect_provider": "sqlite_tool",
            },
            {
                "turn_no": 2,
                "speech_text": "Adam ơi, giới thiệu sơ về khoa cơ khí - đại học công nghiệp tp.hcm?",
                "expect_any": ["khoa công nghệ cơ khí", "nhà x", "lầu 3", "cơ điện tử", "cơ khí", "chế tạo máy", "1956"],
                "forbid_any": ["ngoài phạm vi", "chưa có dữ liệu", "chưa hoàn tất", "robot và trí tuệ nhân tạo"],
                "expect_provider": "sqlite_tool",
            },
        ],
    },
]


class AcousticThreeModulesRunner:
    def __init__(self, pi5_ssh: str = PI5_SSH, mqtt_broker: str = PI5_MQTT_BROKER, mqtt_port: int = PI5_MQTT_PORT, volume: float = 0.30):
        self.pi5_ssh = pi5_ssh
        self.mqtt_broker = mqtt_broker
        self.mqtt_port = mqtt_port
        self.volume = volume

        try:
            from paho.mqtt.enums import CallbackAPIVersion
            self.mqtt_client = mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2, client_id=f"e2e_3modules_{int(time.time())}")
        except Exception:
            self.mqtt_client = mqtt.Client(client_id=f"e2e_3modules_{int(time.time())}")

        self.mqtt_client.on_connect = self._on_connect
        self.mqtt_client.on_message = self._on_message

        self._lock = threading.Lock()
        self._current_events: Dict[str, Any] = {}
        self._input_event = threading.Event()
        self._output_event = threading.Event()
        self._telemetry_event = threading.Event()
        self._ack_playing_event = threading.Event()
        self._ack_played_event = threading.Event()
        self._turn_start_time = 0.0

    def _on_connect(self, client, userdata, flags, rc, properties=None):
        if rc == 0:
            client.subscribe("robot/audio/input", qos=1)
            client.subscribe("robot/audio/output", qos=1)
            client.subscribe("robot/audio/ack", qos=1)
            client.subscribe("robot/ai/turn_telemetry", qos=1)
            print(f"[*] [MQTT] Đã kết nối và subscribe các topic giám sát trên broker {self.mqtt_broker}:{self.mqtt_port}")

    def _on_message(self, client, userdata, msg):
        recv_time = time.time()
        topic = msg.topic
        with self._lock:
            if recv_time < getattr(self, "_turn_start_time", 0.0):
                return
            if topic == "robot/audio/input":
                self._current_events["t1_input_recv"] = recv_time
                self._current_events["input_bytes_len"] = len(msg.payload)
                self._input_event.set()
            elif topic == "robot/audio/output":
                self._current_events["t7_output_sent"] = recv_time
                self._current_events["output_bytes_len"] = len(msg.payload)
                self._output_event.set()
            elif topic == "robot/ai/turn_telemetry":
                try:
                    payload = json.loads(msg.payload.decode("utf-8"))
                    self._current_events["session_id"] = payload.get("session_id", "")
                    self._current_events["turn_id"] = payload.get("turn_id", "")
                    self._current_events["last_provider"] = payload.get("last_provider", "unknown")
                    self._current_events["raw_stt"] = payload.get("raw_stt", "")
                    self._current_events["cleaned_question"] = payload.get("cleaned_question", "")
                    self._current_events["answer"] = payload.get("answer", "")
                    self._telemetry_event.set()
                except Exception:
                    pass
            elif topic == "robot/audio/ack":
                try:
                    payload = json.loads(msg.payload.decode("utf-8"))
                    status = payload.get("status")
                    ts = payload.get("timestamp", recv_time)
                    if status == "playing":
                        self._current_events["t9_ack_playing"] = ts
                        self._current_events["duration_ms"] = payload.get("duration_ms", 0)
                        self._ack_playing_event.set()
                    elif status == "played":
                        self._current_events["t_played"] = ts
                        self._ack_played_event.set()
                except Exception:
                    pass

    def start_mqtt(self):
        self.mqtt_client.connect(self.mqtt_broker, self.mqtt_port, 60)
        self.mqtt_client.loop_start()
        time.sleep(1.0)

    def stop_mqtt(self):
        self.mqtt_client.loop_stop()
        self.mqtt_client.disconnect()

    def reset_session_and_flush_mic(self):
        """Chỉ gọi ở ĐẦU mỗi kịch bản độc lập để xóa session trước đó."""
        try:
            self.mqtt_client.publish("robot/session/reset", json.dumps({"command": "flush", "timestamp": time.time()}), qos=1)
        except Exception:
            pass

    def wait_for_speaker_free(self, timeout: float = 30.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            res = subprocess.run(
                ["ssh", "-o", "ConnectTimeout=3", self.pi5_ssh, "fuser /dev/snd/pcmC2D0p 2>/dev/null || true"],
                capture_output=True, text=True
            )
            if not res.stdout.strip():
                time.sleep(1.2)
                return True
            time.sleep(0.4)
        return False

    def synthesize_and_sync_prompt(self, tag_id: str, speech_text: str, preserve_literal_kho: bool = False) -> Optional[str]:
        LOCAL_PROMPT_DIR.mkdir(parents=True, exist_ok=True)
        vol_tag = int(round(self.volume * 100))
        text_hash = hashlib.md5(speech_text.encode("utf-8")).hexdigest()[:8]
        local_wav = LOCAL_PROMPT_DIR / f"prompt_{tag_id}_{text_hash}_v{vol_tag}.wav"
        remote_wav = f"{REMOTE_PROMPT_DIR}/prompt_{tag_id}_{text_hash}_v{vol_tag}.wav"

        if not local_wav.exists() or os.getenv("FORCE_REGEN_PROMPTS", "0") == "1":
            tts_text = speech_text if preserve_literal_kho else expand_all_abbreviations(speech_text)
            audio_bytes = _synthesize_azure_speech(tts_text, voice_name="vi-VN-HoaiMyNeural")
            if not audio_bytes:
                try:
                    from gtts import gTTS
                    import io
                    fp = io.BytesIO()
                    gTTS(text=tts_text, lang="vi").write_to_fp(fp)
                    audio_bytes = fp.getvalue()
                except Exception:
                    audio_bytes = download_tts(tts_text)
            if not audio_bytes:
                print(f"[!] Lỗi: Không thể tổng hợp âm thanh cho {tag_id}")
                return None

            proc = subprocess.Popen(
                [
                    "ffmpeg", "-y", "-i", "pipe:0",
                    "-af", f"adelay=1000|1000,volume={self.volume}",
                    "-ar", "16000", "-ac", "1", "-f", "wav", str(local_wav)
                ],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            proc.communicate(input=audio_bytes)

        chk = subprocess.run(["ssh", "-o", "ConnectTimeout=5", self.pi5_ssh, f"test -s {remote_wav}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if chk.returncode == 0:
            return remote_wav

        for _ in range(5):
            subprocess.run(
                ["ssh", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=3", self.pi5_ssh, f"mkdir -p {REMOTE_PROMPT_DIR}"],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            res = subprocess.run(
                ["scp", "-q", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=3", str(local_wav), f"{self.pi5_ssh}:{remote_wav}"],
                capture_output=True
            )
            if res.returncode == 0:
                return remote_wav
            time.sleep(1.5)
        return None


def evaluate_turn(turn_cfg: Dict[str, Any], raw_stt: str, normalized_query: str, answer: str, provider: str = "") -> Dict[str, Any]:
    ans_lower = (answer or "").lower()
    norm_lower = (normalized_query or "").lower()
    raw_lower = (raw_stt or "").lower()

    if not answer:
        return {"passed": False, "reason": "Không nhận được câu trả lời từ Backend"}

    expect_prov = turn_cfg.get("expect_provider", "").lower()
    if expect_prov:
        prov_actual = (provider or "").lower()
        if expect_prov == "deepseek":
            if not prov_actual.startswith("deepseek"):
                return {"passed": False, "reason": f"Sai provider: kỳ vọng 'deepseek', thực tế '{provider}'"}
        elif expect_prov in ("local", "sqlite_tool"):
            if prov_actual not in ("local", "sqlite_tool", "hybrid", "recall_verified", "guard", "system"):
                return {"passed": False, "reason": f"Sai provider: kỳ vọng '{expect_prov}', thực tế '{provider}'"}
        elif prov_actual != expect_prov:
            return {"passed": False, "reason": f"Sai provider: kỳ vọng '{expect_prov}', thực tế '{provider}'"}

    expect_any = [k.lower() for k in turn_cfg.get("expect_any", [])]
    forbid_any = [k.lower() for k in turn_cfg.get("forbid_any", [])]

    matched_expect = [k for k in expect_any if k in ans_lower]
    if expect_any and not matched_expect:
        return {"passed": False, "reason": f"Thiếu từ khóa kỳ vọng ({expect_any}) trong câu trả lời"}

    matched_forbid = [k for k in forbid_any if k in ans_lower or k in norm_lower]
    if matched_forbid:
        return {"passed": False, "reason": f"Xuất hiện cụm từ bị cấm: {matched_forbid}"}

    canon_mode = turn_cfg.get("check_canon_khoa")
    if canon_mode == "positive":
        if "khoa" not in norm_lower and "khoa" not in ans_lower:
            return {"passed": False, "reason": "Chưa chuẩn hóa 'kho' -> 'khoa'"}
    elif canon_mode == "negative":
        if "có khoa không" in norm_lower or "khoa vật tư" in norm_lower:
            return {"passed": False, "reason": "Lỗi đổi nhầm 'kho' -> 'khoa'"}

    if turn_cfg.get("check_untruncated"):
        stripped = answer.strip()
        if not stripped or stripped[-1] not in ".!?…":
            return {"passed": False, "reason": "Câu trả lời có dấu hiệu bị cắt cụt (không kết thúc bằng dấu câu)"}

    return {"passed": True, "reason": f"Khớp kỳ vọng ({matched_expect[:2]})"}


def main():
    parser = argparse.ArgumentParser(description="Run Physical Acoustic Benchmark on Pi 5 for ADAM 3 Modules")
    parser.add_argument("--volume", type=float, default=0.35, help="Âm lượng giọng phát câu hỏi (0.0 - 1.0, mặc định 0.35 cho quán cà phê)")
    parser.add_argument("--only", type=str, default="", help="Danh sách scenario_id cách nhau bởi dấu phẩy cần chạy lại và cập nhật vào báo cáo")
    parser.add_argument("--output-json", type=str, default=str(OUTPUT_REPORT_JSON))
    parser.add_argument("--output-csv", type=str, default=str(OUTPUT_RAW_CSV))
    parser.add_argument("--reset-between-scenarios", action="store_true", default=False, help="Chỉ định nếu muốn reset session giữa các kịch bản (mặc định: False để GIỮ NGUYÊN session)")
    args = parser.parse_args()

    only_ids = {s.strip() for s in args.only.split(",") if s.strip()} if args.only else set()
    active_scenarios = [s for s in SCENARIOS if not only_ids or s["scenario_id"] in only_ids]

    print("=" * 82)
    print("  ROBOT ADAM: BENCHMARK ÂM HỌC THỰC TẾ QUA LOA & MICRO PI 5 (3 MODULE NÂNG CẤP)")
    print(f"  - Chế độ Quán Cà Phê: Âm lượng giọng hỏi = {args.volume:.2f}/1.0 | Giọng ADAM = 0.35/1.0")
    print("  - Loa Laptop: HOÀN TOÀN TẮT (0%)")
    print("  - Phép đo Đa lượt (Multi-turn): Giữ nguyên phiên hội thoại giữa các lượt trong cùng kịch bản")
    print("=" * 82)

    runner = AcousticThreeModulesRunner(volume=args.volume)
    runner.start_mqtt()

    os.makedirs(os.path.dirname(args.output_csv), exist_ok=True)
    os.makedirs(os.path.dirname(args.output_json), exist_ok=True)

    prev_records: List[Dict[str, Any]] = []
    if only_ids and os.path.exists(args.output_json):
        try:
            with open(args.output_json, "r", encoding="utf-8") as f_prev:
                prev_data = json.load(f_prev)
                prev_records = [r for r in prev_data.get("results", []) if r.get("scenario_id") not in only_ids]
        except Exception:
            prev_records = []

    # Warm-up ALSA trên Pi 5 nhẹ nhàng
    subprocess.run(
        ["ssh", "-o", "ConnectTimeout=5", runner.pi5_ssh, f"aplay -q -d 1 -f S16_LE -r 16000 -c 1 -D {SPEAKER_DEVICE} /dev/zero 2>/dev/null || true"],
        check=False
    )
    time.sleep(1.0)

    fieldnames = [
        "scenario_id", "module", "turn_no", "session_id", "speech_text",
        "raw_stt", "normalized_query", "answer_text", "last_provider",
        "turnaround_s", "ai_compute_s", "passed", "reason"
    ]

    all_records: List[Dict[str, Any]] = list(prev_records)

    try:
        for sc_idx, scenario in enumerate(active_scenarios, start=1):
            sc_id = scenario["scenario_id"]
            module_name = scenario["module"]
            desc = scenario["description"]
            turns = scenario["turns"]

            print("\n" + "=" * 82)
            print(f"🎬 KỊCH BẢN [{sc_idx}/{len(active_scenarios)}] {sc_id} | {module_name}")
            print(f"   Mô tả: {desc}")
            print("=" * 82)

            # Reset session chỉ khi yêu cầu tường minh (mặc định giữ nguyên session theo yêu cầu người dùng)
            if args.reset_between_scenarios:
                runner.reset_session_and_flush_mic()
                runner.wait_for_speaker_free(timeout=20.0)
                time.sleep(2.2)
            else:
                runner.wait_for_speaker_free(timeout=20.0)
                time.sleep(1.2)

            scenario_session_id = ""

            for turn in turns:
                turn_no = turn["turn_no"]
                speech_text = turn["speech_text"]
                preserve_kho = bool(turn.get("preserve_literal_kho", False))
                tag_id = f"{sc_id}_T{turn_no}"

                print(f"\n  ▶️ [Lượt {turn_no}/{len(turns)}] Phát qua Loa Pi 5 (vol={args.volume:.2f}): \"{speech_text}\"")
                remote_wav = runner.synthesize_and_sync_prompt(tag_id, speech_text, preserve_literal_kho=preserve_kho)
                if not remote_wav:
                    print(f"  [!] Không thể tạo file WAV cho {tag_id}")
                    continue

                runner.wait_for_speaker_free(timeout=25.0)
                if turn_no > 1:
                    # Nghỉ 3.0s sau khi loa rảnh để micro INMP441 hoàn tất 1.0s echo cooldown + 0.25s pop flush và ALSA nhả thiết bị
                    time.sleep(3.0)

                play_cmd = f"aplay -q -D {SPEAKER_DEVICE} {remote_wav}"

                # Thực hiện phát và thu (cho phép tối đa 1 lần phát lại nếu ồn quán cà phê làm mic chưa bắt kịp)
                raw_stt = ""
                normalized_query = ""
                answer = ""
                provider = "unknown"
                session_id = ""
                turnaround_s = 0.0
                ai_compute_s = 0.0

                for attempt in range(1, 3):
                    with runner._lock:
                        runner._current_events = {}
                        runner._input_event.clear()
                        runner._output_event.clear()
                        runner._telemetry_event.clear()
                        runner._ack_playing_event.clear()
                        runner._ack_played_event.clear()
                    runner._turn_start_time = time.time()

                    # Nếu là lượt > 1 nhưng cần retry mà câu hỏi chưa có "Adam ơi", giữ nguyên vì session vẫn đang mở
                    for _aplay_retry in range(3):
                        res_aplay = subprocess.run(
                            ["ssh", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=3", runner.pi5_ssh, play_cmd],
                            capture_output=True, text=True
                        )
                        if "Device or resource busy" in (res_aplay.stderr or ""):
                            time.sleep(1.5)
                            continue
                        break
                    t_speech_end = time.time()

                    got_input = runner._input_event.wait(timeout=16.0)
                    t1_input = runner._current_events.get("t1_input_recv", time.time())

                    got_telemetry = runner._telemetry_event.wait(timeout=28.0) if got_input else False
                    t7_output = runner._current_events.get("t7_output_sent", time.time())
                    ai_compute_s = round(max(0.01, t7_output - t1_input), 3) if got_input else 0.0

                    raw_stt = runner._current_events.get("raw_stt", "")
                    normalized_query = runner._current_events.get("cleaned_question", "")
                    answer = runner._current_events.get("answer", "")
                    provider = runner._current_events.get("last_provider", "unknown")
                    session_id = runner._current_events.get("session_id", "")

                    log_data = parse_latest_voice_listener_log(after_time=runner._turn_start_time)
                    if not answer and log_data.get("answer"):
                        answer = log_data["answer"]
                    if not raw_stt and log_data.get("raw_stt"):
                        raw_stt = log_data["raw_stt"]
                    if log_data.get("normalized_query"):
                        normalized_query = log_data["normalized_query"]
                    if provider in ("unknown", "") and log_data.get("provider"):
                        provider = log_data["provider"]
                    if not session_id and log_data.get("session_id"):
                        session_id = log_data["session_id"]

                    got_playing = runner._ack_playing_event.wait(timeout=15.0) if (got_telemetry or answer) else False
                    t9_playing = runner._current_events.get("t9_ack_playing", time.time())
                    turnaround_s = round(max(0.01, t9_playing - t_speech_end), 3) if got_playing else 0.0

                    if got_playing:
                        runner._ack_played_event.wait(timeout=75.0)

                    is_clarify = (provider == "clarify") or any(
                        k in (answer or "").lower()
                        for k in ("chưa nghe rõ", "nói lại giúp adam", "nghe chưa rõ thuật ngữ")
                    )
                    if got_input and answer and not is_clarify:
                        break

                    if attempt == 1:
                        print("  🔄 [Retry âm học quán cà phê]: Phát lại câu hỏi của lượt hiện tại (KHÔNG reset session)...")
                        runner.wait_for_speaker_free(timeout=20.0)
                        time.sleep(1.8)

                if turn_no == 1 and session_id:
                    scenario_session_id = session_id

                eval_res = evaluate_turn(turn, raw_stt, normalized_query, answer, provider)
                is_pass = eval_res["passed"]
                reason = eval_res["reason"]

                if turn_no > 1 and scenario_session_id and session_id and session_id != scenario_session_id:
                    reason += f" [Cảnh báo: session_id đổi từ {scenario_session_id} -> {session_id}]"

                if is_pass:
                    status_str = "✅ PASS"
                else:
                    status_str = "⚠️ WARN"

                print(f"     👂 Micro Pi 5 nghe (raw_stt)  : \"{raw_stt}\"")
                print(f"     🔧 Chuẩn hóa (normalized)     : \"{normalized_query}\"")
                print(f"     🤖 ADAM trả lời (vol=0.35)    : \"{answer}\"")
                print(f"     📊 Kết quả: {status_str} | Provider: {provider} | Session: {session_id} | Turnaround: {turnaround_s}s | Lý do: {reason}")

                rec = {
                    "scenario_id": sc_id,
                    "module": module_name,
                    "turn_no": turn_no,
                    "session_id": session_id,
                    "speech_text": speech_text,
                    "raw_stt": raw_stt,
                    "normalized_query": normalized_query,
                    "answer_text": answer,
                    "last_provider": provider,
                    "turnaround_s": turnaround_s,
                    "ai_compute_s": ai_compute_s,
                    "passed": is_pass,
                    "reason": reason,
                }
                all_records.append(rec)

    finally:
        runner.stop_mqtt()

    sc_order = {s["scenario_id"]: idx for idx, s in enumerate(SCENARIOS)}
    all_records.sort(key=lambda r: (sc_order.get(r.get("scenario_id", ""), 999), int(r.get("turn_no", 1))))

    with open(args.output_csv, "w", newline="", encoding="utf-8") as csv_file:
        csv_writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        csv_writer.writeheader()
        for r in all_records:
            csv_writer.writerow(r)

    total_turns = len(all_records)
    passed_turns = sum(1 for r in all_records if r.get("passed"))
    acc_pct = round((passed_turns / max(1, total_turns)) * 100, 2)
    report = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "protocol": "Physical Acoustic Over-The-Air Benchmark (3 Upgraded Modules - Coffee Shop Mode)",
        "hardware": "Raspberry Pi 5 (MAX98357A Speaker vol=0.35 + INMP441 Microphone) + Android Tablet",
        "prompt_volume": args.volume,
        "adam_speaker_volume": 0.35,
        "total_turns": total_turns,
        "passed_turns": passed_turns,
        "accuracy_pct": acc_pct,
        "results": all_records,
    }
    with open(args.output_json, "w", encoding="utf-8") as f_json:
        json.dump(report, f_json, indent=2, ensure_ascii=False)

    print("\n" + "=" * 82)
    print("  🎉 HOÀN TẤT BENCHMARK ÂM HỌC THỰC TẾ 3 MODULE TRÊN PI 5")
    print(f"  - Tổng số lượt đo : {total_turns}")
    print(f"  - Số lượt ĐẠT     : {passed_turns}/{total_turns} ({acc_pct}%)")
    print(f"  - Báo cáo JSON    : {args.output_json}")
    print(f"  - Dữ liệu CSV     : {args.output_csv}")
    print("=" * 82)


if __name__ == "__main__":
    main()
