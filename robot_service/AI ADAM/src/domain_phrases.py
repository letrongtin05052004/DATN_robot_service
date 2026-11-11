"""Dynamic Domain Phrases Extractor for Robot ADAM (Khoa Công nghệ Cơ khí IUH).

Tự động trích xuất toàn bộ danh mục thực thể từ CSDL `khoa_co_khi.db`
(mã phòng, tên phòng, aliases, tên giảng viên, mã ngành, thuật ngữ kỹ thuật)
để nạp vào Azure Speech SDK `PhraseListGrammar` và bộ chuẩn hóa ngữ âm L2/L3.
"""

import os
import re
import sqlite3
import time
from typing import List, Set

from src import config

_CACHED_PHRASES: List[str] = []
_LAST_DB_MTIME: float = 0.0
_LAST_CHECK_TIME: float = 0.0
_CACHE_TTL_S: float = 300.0  # 5 phút kiểm tra mtime một lần


def get_dynamic_domain_phrases() -> List[str]:
    """Trích xuất và trả về danh sách các cụm từ domain động từ CSDL SQLite."""
    global _CACHED_PHRASES, _LAST_DB_MTIME, _LAST_CHECK_TIME

    now = time.monotonic()
    db_path = config.SQLITE_DB_PATH

    if not os.path.exists(db_path):
        return _CACHED_PHRASES

    try:
        current_mtime = os.path.getmtime(db_path)
    except OSError:
        current_mtime = 0.0

    if _CACHED_PHRASES and (now - _LAST_CHECK_TIME < _CACHE_TTL_S) and (current_mtime == _LAST_DB_MTIME):
        return _CACHED_PHRASES

    phrases: Set[str] = set()

    # 1. Các neo âm học cơ bản và nhận diện robot
    anchors = [
        "Adam", "Adam ơi", "À Đàm ơi", "IUH", "Đại học Công nghiệp",
        "Khoa Cơ khí", "Công nghệ Cơ khí", "Khoa Công nghệ Cơ khí",
        "Nhà X", "Lầu 3", "Lầu 2", "Tầng 3", "Tầng 2",
        "CAD/CAM/CAE", "CAD/CAM", "CAE", "CNC", "CNC 1", "CNC 2",
        "Đo Lường", "In 3D/EDM", "In 3D", "EDM", "Smart Factory",
        "Nhà máy thông minh", "Khí nén", "Thủy lực", "Khí nén Thủy lực",
        "Cơ điện tử", "Tự động hóa", "Chế tạo máy",
        "Văn phòng Giáo vụ", "Giáo vụ khoa", "Thủ tục học vụ", "Hoãn thi",
        "Đơn hoãn thi", "Cứu xét", "Bảng điểm", "Lịch học", "Lịch thi",
        "Chuyển lớp", "Đơn từ", "Giấy tờ sinh viên",
        "Thạc sĩ Kỹ thuật Cơ khí", "Thạc sĩ Cơ khí", "8520103",
        "7510201", "7510202", "7510203", "144 tín chỉ", "Kỹ sư",
        "X03.01A", "X03.01B", "X03.02A", "X03.02B", "X03.03", "X03.04",
        "X03.05", "X03.06", "X03.07", "X03.08", "X03.09", "X03.10",
        "X03.11", "X03.12", "X02.02",
        "X không ba chấm không một A", "X không ba chấm một A",
        "X không ba chấm không hai A", "X không ba chấm không hai B",
        "X không ba chấm mười hai", "X không hai chấm không hai",
        "Nguyễn Đức Nam", "Đường Công Truyền", "Nguyễn Viễn Quốc",
        "Đặng Hoàng Minh", "Lê Ngọc Trân", "Ao Hùng Linh",
        "Nguyễn Thị Mỹ Dung", "Phạm Thị Nhẹ", "Trưởng khoa", "Phó Trưởng khoa",
        "Ban Chủ nhiệm", "Trưởng Bộ môn"
    ]
    for a in anchors:
        phrases.add(a)

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # 2. Phòng ban & Biệt danh & Dạng đọc ngữ âm
        digit_names = {
            '0': 'không', '1': 'một', '2': 'hai', '3': 'ba', '4': 'bốn',
            '5': 'năm', '6': 'sáu', '7': 'bảy', '8': 'tám', '9': 'chín'
        }
        for row in cursor.execute("SELECT ma_phong, ten_tieng_viet, ten_tieng_anh, aliases FROM phong_ban WHERE review_status='APPROVED' AND is_verified=1"):
            ma_phong = row[0]
            if ma_phong and isinstance(ma_phong, str):
                phrases.add(ma_phong.strip())
                m = re.match(r'^([A-Za-z])(\d{2})\.(\d{2})([A-Za-z]?)$', ma_phong.strip())
                if m:
                    pref = m.group(1).upper()
                    d1 = m.group(2)
                    d2 = m.group(3)
                    suf = m.group(4).upper() if m.group(4) else ""
                    w1 = " ".join(digit_names.get(c, c) for c in d1)
                    w2 = " ".join(digit_names.get(c, c) for c in d2)
                    phrases.add(f"{pref} {w1} chấm {w2} {suf}".strip())
                    phrases.add(f"phòng {pref} {w1} chấm {w2} {suf}".strip())
                    phrases.add(f"phòng làm việc {pref} {w1} chấm {w2} {suf}".strip())
                    if d2.startswith('0'):
                        single_d2 = digit_names.get(d2[1], d2[1])
                        phrases.add(f"{pref} {w1} chấm {single_d2} {suf}".strip())
            for item in row[1:]:
                if item:
                    for part in str(item).split(','):
                        p = part.strip()
                        if p and len(p) >= 2:
                            phrases.add(p)

        # 3. Ngành đào tạo
        for row in cursor.execute("SELECT ma_nganh, ten_tieng_viet, ten_tieng_anh FROM nganh_dao_tao WHERE review_status='APPROVED' AND is_verified=1"):
            for item in row:
                if item:
                    p = str(item).strip()
                    if p:
                        phrases.add(p)

        # 4. Nhân sự
        for row in cursor.execute("SELECT ho_ten, chuc_vu, bo_mon, phong_lam_viec FROM nhan_su WHERE review_status='APPROVED' AND is_verified=1"):
            for item in row:
                if item:
                    p = str(item).strip()
                    if p and len(p) >= 2:
                        phrases.add(p)

        # 5. Bộ môn
        for row in cursor.execute("SELECT ten_bo_mon FROM bo_mon WHERE review_status='APPROVED' AND is_verified=1"):
            for item in row:
                if item:
                    p = str(item).strip()
                    if p:
                        phrases.add(p)

        conn.close()
    except Exception as e:
        print(f"[DomainPhrases] Lỗi đọc CSDL: {e}")

    _CACHED_PHRASES = sorted(list(phrases))
    _LAST_DB_MTIME = current_mtime
    _LAST_CHECK_TIME = now
    return _CACHED_PHRASES
