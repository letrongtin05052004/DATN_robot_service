#!/usr/bin/env python3
"""Phát thử nghiệm âm thanh đối thoại 2 chiều trực tiếp vào tai nghe người dùng:
- Giọng HỎI (Khách/Sinh viên): Giọng Nữ truyền cảm vi-VN-HoaiMyNeural.
- Giọng ĐÁP (Robot ADAM): Giọng Nam đĩnh đạc vi-VN-NamMinhNeural.
Mở rộng 100% các từ viết tắt (PTN -> Phòng thí nghiệm, X03.01A -> X không ba chấm không một A...).
"""

import os
import sys
import time
import subprocess

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
AI_ADAM_DIR = os.path.join(PROJECT_ROOT, "robot_service/AI ADAM")
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
if AI_ADAM_DIR not in sys.path:
    sys.path.insert(0, AI_ADAM_DIR)

from src.assistant import AdmissionAssistant
from src.tts_stream import _synthesize_azure_speech, download_tts
from tools.ai_bench.run_rag_audio_benchmark import expand_all_abbreviations

FFPLAY_PATH = "/home/tinle/.local/bin/ffplay" if os.path.exists("/home/tinle/.local/bin/ffplay") else "ffplay"


def play_audio(audio_data: bytes, temp_name: str):
    if not audio_data:
        return
    with open(temp_name, "wb") as f:
        f.write(audio_data)
    subprocess.run([FFPLAY_PATH, "-nodisp", "-autoexit", "-loglevel", "quiet", temp_name], check=False)
    try:
        os.remove(temp_name)
    except Exception:
        pass


DEMO_QUERIES = [
    {
        "title": "Ban chủ nhiệm Khoa Cơ khí (Trưởng khoa + 2 Phó khoa)",
        "query": "Ban chủ nhiệm Khoa Công nghệ Cơ khí gồm những ai?"
    },
    {
        "title": "Danh sách các Phó Trưởng khoa (phải ra cả 2 thầy)",
        "query": "Những ai là phó trưởng khoa cơ khí?"
    },
    {
        "title": "Phó trưởng khoa phụ trách CSVC & phòng làm việc",
        "query": "Thầy Đường Công Truyền làm việc ở phòng nào và phụ trách mảng gì?"
    },
    {
        "title": "Phòng thí nghiệm Robot công nghiệp & SCADA (kiểm tra đọc rõ 'Phòng thí nghiệm', không nói tắt PTN)",
        "query": "Phòng thí nghiệm Robot công nghiệp và SCADA nằm ở phòng nào?"
    },
    {
        "title": "Thủ tục học vụ, chuyển lớp, bảng điểm sinh viên (Văn phòng Khoa X03.01A)",
        "query": "Sinh viên muốn nộp đơn chuyển lớp hoặc xin bảng điểm thì liên hệ phòng nào?"
    },
    {
        "title": "Phòng thí nghiệm Nhà máy thông minh IoT & AI (kiểm tra không nói tắt PTN)",
        "query": "Phòng thí nghiệm Nhà máy thông minh IoT và Trí tuệ nhân tạo nằm ở phòng nào?"
    },
    {
        "title": "Bẫy nhân sự hư cấu (phải từ chối, không bịa đặt)",
        "query": "Thầy Trần Văn Ảo có phải là giảng viên khoa cơ khí không?"
    },
    {
        "title": "Đào tạo sau đại học (Thạc sĩ Kỹ thuật Cơ khí, mã ngành & thời gian)",
        "query": "Chương trình đào tạo Thạc sĩ của Khoa Cơ khí có mã ngành là gì và thời gian học bao lâu?"
    }
]


def main():
    print("=" * 80)
    print("🎧 ROBOT ADAM: BẮT ĐẦU PHÁT ÂM THANH ĐỐI THOẠI VÀO TAI NGHE CỦA BẠN")
    print("👩 Giọng Khách hỏi : Nữ (vi-VN-HoaiMyNeural)")
    print("🤖 Giọng Adam đáp  : Nam (vi-VN-NamMinhNeural)")
    print("📢 Quy tắc phát âm: Mở rộng 100% chữ viết tắt (PTN -> Phòng thí nghiệm)")
    print("=" * 80)

    assistant = AdmissionAssistant()
    total = len(DEMO_QUERIES)

    for idx, item in enumerate(DEMO_QUERIES, 1):
        q = item["query"]
        title = item["title"]

        print(f"\n[{idx}/{total}] 🎯 Chủ đề: {title}")
        print(f"👩 Khách hỏi: \"{q}\"")

        # 1. Phát giọng câu hỏi (Nữ)
        phonetic_q = expand_all_abbreviations(q)
        q_audio = _synthesize_azure_speech(phonetic_q, voice_style={"voice": "vi-VN-HoaiMyNeural"})
        if not q_audio:
            q_audio = download_tts(phonetic_q)
        if q_audio:
            play_audio(q_audio, f"/tmp/demo_q_{idx}.mp3")

        time.sleep(0.4)

        # 2. Reset session & hỏi Adam
        if hasattr(assistant, "session_manager") and hasattr(assistant.session_manager, "end_session"):
            assistant.session_manager.end_session(reason="demo_turn_reset")

        ans = assistant.ask(q)
        phonetic_a = expand_all_abbreviations(ans)

        print(f"🤖 Adam đáp : \"{ans}\"")
        print(f"🔊 Phát âm  : \"{phonetic_a}\"")

        # 3. Phát giọng Adam đáp (Nam)
        a_audio = _synthesize_azure_speech(phonetic_a, voice_style={"voice": "vi-VN-NamMinhNeural"})
        if not a_audio:
            a_audio = download_tts(phonetic_a)
        if a_audio:
            play_audio(a_audio, f"/tmp/demo_a_{idx}.mp3")

        print("------------------------------------------------------------------------")
        time.sleep(1.2)

    print("\n🎉 ĐÃ HOÀN TẤT PHÁT TOÀN BỘ 8 CÂU HỎI & TRẢ LỜI MẪU VÀO TAI NGHE CỦA BẠN!")


if __name__ == "__main__":
    main()
