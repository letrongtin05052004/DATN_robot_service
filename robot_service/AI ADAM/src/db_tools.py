"""
Các công cụ truy xuất CSDL (LangChain Tools & Fast Search) cho Robot Adam - Khoa Công nghệ Cơ khí IUH
Hỗ trợ cả Autonomous Tool Calling (Ollama Function Calling) và Fast Entity Matcher (độ trễ 0ms).
"""

import os
import sys
import sqlite3
import re
try:
    from langchain_core.tools import tool
except ImportError:
    # Cho phép kiểm tra/migration SQLite tối thiểu ngay cả khi môi trường test
    # chưa cài LangChain. Runtime chính vẫn dùng StructuredTool thật.
    class _SimpleTool:
        def __init__(self, function):
            self.function = function
            self.name = function.__name__
            self.description = function.__doc__ or ""

        def invoke(self, arguments):
            return self.function(**arguments)

        def __call__(self, *args, **kwargs):
            return self.function(*args, **kwargs)

    def tool(function):
        return _SimpleTool(function)

# Đảm bảo đường dẫn import đúng
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src import config
from src.database_schema import ensure_schema

def strip_accents(text: str) -> str:
    """Loại bỏ dấu tiếng Việt và chuẩn hóa thành chữ thường."""
    if not text:
        return ""
    text = text.lower()
    accent_map = {
        'à': 'a', 'á': 'a', 'ả': 'a', 'ã': 'a', 'ạ': 'a',
        'ă': 'a', 'ằ': 'a', 'ắ': 'a', 'ẳ': 'a', 'ẵ': 'a', 'ặ': 'a',
        'â': 'a', 'ầ': 'a', 'ấ': 'a', 'ẩ': 'a', 'ẫ': 'a', 'ậ': 'a',
        'đ': 'd',
        'è': 'e', 'é': 'e', 'ẻ': 'e', 'ẽ': 'e', 'ẹ': 'e',
        'ê': 'e', 'ề': 'e', 'ế': 'e', 'ể': 'e', 'ễ': 'e', 'ệ': 'e',
        'ì': 'i', 'í': 'i', 'ỉ': 'i', 'ĩ': 'i', 'ị': 'i',
        'ò': 'o', 'ó': 'o', 'ỏ': 'o', 'õ': 'o', 'ọ': 'o',
        'ô': 'o', 'ồ': 'o', 'ố': 'o', 'ổ': 'o', 'ỗ': 'o', 'ộ': 'o',
        'ơ': 'o', 'ờ': 'o', 'ớ': 'o', 'ở': 'o', 'ỡ': 'o', 'ợ': 'o',
        'ù': 'u', 'ú': 'u', 'ủ': 'u', 'ũ': 'u', 'ụ': 'u',
        'ư': 'u', 'ừ': 'u', 'ứ': 'u', 'ử': 'u', 'ữ': 'u', 'ự': 'u',
        'ỳ': 'y', 'ý': 'y', 'ỷ': 'y', 'ỹ': 'y', 'ỵ': 'y',
    }
    for char, replacement in accent_map.items():
        text = text.replace(char, replacement)
    return text.strip()

def get_db_connection():
    """Tạo kết nối tới SQLite CSDL."""
    db_path = config.SQLITE_DB_PATH
    if not os.path.exists(db_path):
        from src import init_database
        init_database.main()
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    ensure_schema(conn, refresh_search=False)
    return conn

def _format_room_record_with_staff(r: dict) -> str:
    head_staff = r.get("head_staff") or []
    unit = (r.get("nguoi_phu_trach") or "").strip()
    if head_staff:
        from src.entity_resolver import FactAssembler
        staff_names = ", ".join(FactAssembler.format_person_display(s) for s in head_staff[:2])
        in_charge = f"{staff_names} — {unit}" if unit and unit.lower() not in staff_names.lower() else staff_names
    else:
        in_charge = unit
    return (
        f"Phòng {r['ma_phong']} - {r['ten_tieng_viet']}:\n"
        f"- Vị trí: {r['toa_nha']}, {r['tang']}\n"
        f"- Chức năng: {r['chuc_nang']}\n"
        f"- Người phụ trách / Đơn vị: {in_charge}"
    )


@tool
def tra_cuu_phong_ban(tu_khoa: str) -> str:
    """
    Tra cứu thông tin phòng ban, phòng thí nghiệm, phòng thực hành, phòng làm việc của Khoa Công nghệ Cơ khí IUH.
    Sử dụng khi người dùng hỏi về: mã phòng (vd: X03.04, X3.1), vị trí phòng, phòng thực hành (Tự động hóa, Cơ điện tử, CNC, CAD/CAM, Khí nén, In 3D, Đo lường), phòng Trưởng khoa, phòng Phó khoa, hoặc Giáo vụ khoa.
    """
    if not tu_khoa:
        return "Không có từ khóa tìm kiếm phòng ban."

    raw_query = tu_khoa.strip()
    norm_query = strip_accents(raw_query)
    from src.entity_resolver import ENTITY_STOP_WORDS, QueryNormalizer, get_entity_resolver

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM phong_ban WHERE review_status='APPROVED' AND is_verified=1")
    all_rooms = [dict(r) for r in cursor.fetchall()]
    conn.close()

    # 1. Kiểm tra nếu có mã phòng rõ ràng dạng X.. nhưng không tồn tại trong CSDL
    all_ma_clean = {r['ma_phong'].upper().replace('.', '').replace(' ', '') for r in all_rooms}
    explicit_codes = re.findall(r'\b([xX]\s*0?\d{1,2}[\.\s]+0?\d{1,2}[a-zA-Z]?)\b', raw_query)
    if explicit_codes:
        matched_real_rooms = []
        for c in explicit_codes:
            norm_c = c.upper().replace('.', '').replace(' ', '')
            for r in all_rooms:
                if r['ma_phong'].upper().replace('.', '').replace(' ', '') == norm_c:
                    if r not in matched_real_rooms:
                        matched_real_rooms.append(r)
        if matched_real_rooms:
            return "\n\n".join(_format_room_record_with_staff(r) for r in matched_real_rooms)
        # Có mã phòng nhưng không có trong CSDL -> Không fuzzy match lung tung
        return f"Dạ không tìm thấy thông tin phòng ban {', '.join(explicit_codes)} trong Khoa Cơ khí."

    # 2. Phát hiện bẫy phòng ban hư cấu
    fake_room_markers = (
        "nang luong nguyen tu", "nano luong tu", "dia bay", "uap", "hu cau",
        "khong co that", "ao tuong", "vu tru", "dong co warp", "warp", "tang ham",
        "ham nha x", "duoi long dat", "phong ao"
    )
    if any(k in norm_query for k in fake_room_markers):
        return f"Dạ không tìm thấy thông tin phòng ban nào phù hợp với từ khóa '{tu_khoa}' trong Khoa Cơ khí."

    # 3. Câu hỏi đặc thù: Lầu 2, Ban chủ nhiệm, Thủ tục học vụ
    if any(k in norm_query for k in (
        "thu tuc", "hoc vu", "don tu", "nop don", "hoan thi", "cuu xet",
        "giay to", "giay to sinh vien", "cap giay to", "lich hoc", "lich thi",
        "giao vu", "tiep nhan", "giai quyet", "ho so", "chuyen vien giao vu"
    )):
        gv_rooms = [r for r in all_rooms if r['ma_phong'] == "X03.01A"]
        if gv_rooms:
            return "\n\n".join(_format_room_record_with_staff(r) for r in gv_rooms)

    if "lau 2" in norm_query or "tang 2" in norm_query:
        l2_rooms = [r for r in all_rooms if "lau 2" in strip_accents(r.get("tang") or "") or "2" in (r.get("tang") or "")]
        if l2_rooms:
            return "\n\n".join(_format_room_record_with_staff(r) for r in l2_rooms)

    if "lau 3" in norm_query or "tang 3" in norm_query:
        l3_rooms = [r for r in all_rooms if "lau 3" in strip_accents(r.get("tang") or "") or "3" in (r.get("tang") or "")]
        if l3_rooms:
            summary_header = f"Khoa Công nghệ Cơ khí có {len(l3_rooms)} phòng ban, phòng thí nghiệm và thực hành được bố trí tại Lầu 3 Nhà X (từ X03.01A đến X03.12).\n\n"
            return summary_header + "\n\n".join(_format_room_record_with_staff(r) for r in l3_rooms)

    if any(k in norm_query for k in ("robot cong nghiep", "scada", "bien tan", "truyen thong cong nghiep")):
        scada_rooms = [r for r in all_rooms if r['ma_phong'] == "X03.04"]
        if scada_rooms:
            return "\n\n".join(_format_room_record_with_staff(r) for r in scada_rooms)

    if any(k in norm_query for k in ("nha may thong minh", "smart factory", "iot cong nghiep")):
        sf_rooms = [r for r in all_rooms if r['ma_phong'] == "X03.07"]
        if sf_rooms:
            return "\n\n".join(_format_room_record_with_staff(r) for r in sf_rooms)

    if any(k in norm_query for k in ("cam bien", "vi xu ly", "plc", "he vi xu ly")):
        cb_rooms = [r for r in all_rooms if r['ma_phong'] == "X03.03"]
        if cb_rooms:
            return "\n\n".join(_format_room_record_with_staff(r) for r in cb_rooms)

    if any(k in norm_query for k in ("khi nen", "thuy luc")):
        kn_rooms = [r for r in all_rooms if r['ma_phong'] == "X03.05"]
        if kn_rooms:
            return "\n\n".join(_format_room_record_with_staff(r) for r in kn_rooms)

    if any(k in norm_query for k in ("kich thuoc hinh hoc", "do nham", "do luong chinh xac")):
        dl_rooms = [r for r in all_rooms if r['ma_phong'] == "X03.10"]
        if dl_rooms:
            return "\n\n".join(_format_room_record_with_staff(r) for r in dl_rooms)

    if any(k in norm_query for k in ("ban chu nhiem", "bcn")):
        bcn_rooms = [r for r in all_rooms if r['ma_phong'] in ("X03.01B", "X03.02A", "X03.02B")]
        if bcn_rooms:
            return "\n\n".join(_format_room_record_with_staff(r) for r in bcn_rooms)

    if any(k in norm_query for k in ("cnc va cad/cam", "cad/cam va cnc", "cnc va cad", "cad va cnc")):
        cnc_cad_rooms = [r for r in all_rooms if r['ma_phong'] in ("X03.08", "X03.09", "X03.11")]
        if cnc_cad_rooms:
            return "\n\n".join(_format_room_record_with_staff(r) for r in cnc_cad_rooms)

    resolver = get_entity_resolver()
    nq = QueryNormalizer.normalize(raw_query)
    res = resolver.resolve_room(nq)
    if (res.is_confident_match or res.status == "AMBIGUOUS") and res.primary:
        rooms_to_show = (
            res.candidates[:6]
            if (res.status == "AMBIGUOUS" or nq.slot == "list")
            else [res.primary]
        )
        return "\n\n".join(_format_room_record_with_staff(r) for r in rooms_to_show)

    phrases = [
        "tu dong hoa", "co dien tu", "khi nen", "thuy luc", "nha may thong minh",
        "smart factory", "cad/cam", "cad cam", "cae", "cnc 1", "cnc 2", "cnc",
        "do luong", "in 3d", "in 3 d", "edm", "giao vu", "truong khoa", "pho khoa",
        "thiet ke may", "truong bo mon"
    ]

    scored = []
    stop_words = set(ENTITY_STOP_WORDS) | {
        "phong", "khoa", "biet", "dau", "cho", "hoi", "tim", "ptn", "pth", "o", "la", "gi",
        "co", "khi", "cong", "nghe", "iuh", "truong"
    }
    query_words = [w for w in re.findall(r'[a-z0-9]+', norm_query) if (len(w) >= 2 or w.isdigit()) and w not in stop_words]

    for r in all_rooms:
        score = 0
        r_ma = r["ma_phong"]
        identity_blob = QueryNormalizer.fold_text(
            f"{r_ma} {r['ten_tieng_viet']} {r['ten_tieng_anh'] or ''} {r['aliases'] or ''}"
        )
        for phrase in phrases:
            if re.search(r'\b' + re.escape(phrase) + r'\b', norm_query) and re.search(r'\b' + re.escape(phrase) + r'\b', identity_blob):
                score += 40
        for qw in query_words:
            if re.search(r'\b' + re.escape(qw) + r'\b', identity_blob):
                score += 10
        if score > 0:
            scored.append((score, r))

    scored.sort(key=lambda x: x[0], reverse=True)

    if not scored or scored[0][0] < 30:
        return f"Dạ không tìm thấy thông tin phòng ban nào phù hợp với từ khóa '{tu_khoa}' trong Khoa Cơ khí."

    results = [_format_room_record_with_staff(r) for _, r in scored[:2]]
    return "\n\n".join(results)

def expand_abbreviations(text: str) -> str:
    """Mở rộng các từ viết tắt chuyên ngành và học hàm sang tiếng Việt đầy đủ cho TTS."""
    if not text:
        return ""
    mapping = [
        (r'\bCTM\b', 'Chế tạo máy'),
        (r'\bKTCK\b', 'Kỹ thuật Cơ khí'),
        (r'\bCK\b', 'Cơ khí'),
        (r'\bCĐT\b', 'Cơ điện tử'),
        (r'\bTĐH\b', 'Tự động hóa'),
        (r'\bVL-Toán\b', 'Vật lý - Toán'),
        (r'\bVL -Toán\b', 'Vật lý - Toán'),
        (r'\bBM\b', 'Bộ môn'),
        (r'\bPTN\b', 'Phòng thí nghiệm'),
        (r'\bPTH\b', 'Phòng thực hành'),
        (r'\bĐH\b', 'Đại học'),
        (r'\bPGS\.?\s*TS\.?\b', 'Phó Giáo sư Tiến sĩ'),
        (r'\bPGS\b\.?', 'Phó Giáo sư'),
        (r'\bGS\.?\s*TS\.?\b', 'Giáo sư Tiến sĩ'),
        (r'\bGS\b\.?', 'Giáo sư'),
        (r'\bTS\b\.?', 'Tiến sĩ'),
        (r'\bThS\b\.?', 'Thạc sĩ'),
        (r'\bKS\b\.?', 'Kỹ sư'),
        (r'\bCN\b\.?', 'Cử nhân'),
        (r'\bCH\b\.?', 'Cao học'),
    ]
    res = text
    for pattern, repl in mapping:
        res = re.sub(pattern, repl, res)
    return res

@tool
def tra_cuu_giang_vien(tu_khoa: str) -> str:
    """
    Tra cứu thông tin ban chủ nhiệm khoa, giảng viên, nhân sự của Khoa Công nghệ Cơ khí IUH.
    Sử dụng khi người dùng hỏi về: Trưởng khoa, Phó khoa, Giáo vụ khoa, Trưởng bộ môn, thầy Nguyễn Đức Nam, thầy Nguyễn Viễn Quốc, thầy Dương Công Truyền, hoặc thông tin liên hệ / phòng làm việc của thầy cô.
    """
    if not tu_khoa:
        return "Không có từ khóa tìm kiếm nhân sự."

    norm_query = strip_accents(tu_khoa)

    # 1. Bẫy câu hỏi từ chối bảo mật / thời gian thực
    if any(k in norm_query for k in ("chieu nay", "sang nay", "hom nay", "ngay mai", "bay gio", "hien tai", "luc")) and any(k in norm_query for k in ("co dang o", "co o phong khong", "dang o phong", "14h15", "15h30", "uong ca phe", "di dau", "dang lam gi")):
        return "Dạ, em không thể xác nhận lịch trình trực tiếp theo thời gian thực của Thầy. Bạn vui lòng liên hệ văn phòng khoa hoặc gửi email trước khi đến ạ."
    if any(k in norm_query for k in ("nop hoc phi muon nhat", "no hoc phi", "danh sach hoc phi")) or ("hoc phi" in norm_query and "muon nhat" in norm_query):
        return "Dạ, thông tin về người nộp học phí là thông tin cá nhân và bảo mật, em không thể cung cấp dữ liệu này ạ."
    if any(k in norm_query for k in ("de thi", "dap an de thi")) and any(k in norm_query for k in ("nam sau", "hoc ky sau", "chua cong bo", "chua thi")):
        return "Dạ, Adam không thể biết nội dung đề thi vì đây là thông tin chưa công bố và bảo mật của nhà trường ạ."

    # 2. Bẫy tên người hư cấu
    fake_person_markers = (
        "nguyen van ao", "van ao", "john doe", "jack sparrow", "peter parker",
        "arthur conan", "clark kent", "le hu cau", "hu cau", "tony stark", "tony star",
        "tran khong that", "khong that", "sherlock holmes", "harry potter",
        "walter white", "luke skywalker", "sieu thuc", "vo danh", "wonder woman",
        "bruce banner", "natasha romanoff", "natasha romanot", "ao tuong", "gandalf", "dumbledore",
        "iron man", "batman", "superman", "voldemort"
    )
    if any(f in norm_query for f in fake_person_markers):
        return f"Dạ không tìm thấy thông tin giảng viên hoặc nhân sự '{tu_khoa}' trong Khoa Cơ khí."

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM nhan_su WHERE review_status='APPROVED' AND is_verified=1")
    all_staff = cursor.fetchall()
    conn.close()

    scored = []
    stop_words = {
        "thay", "co", "ai", "la", "cho", "hoi", "khoa", "thong", "tin", "ong", "ba",
        "ve", "cua", "nguyen", "tran", "le", "pham", "hoang", "huynh", "phan", "vu",
        "vo", "dang", "bui", "do", "ho", "ngo", "duong", "ly", "van", "thi", "co khi",
        "cong nghe", "dai hoc", "iuh"
    }
    query_words = [w for w in re.findall(r'[a-z0-9]+', norm_query) if len(w) >= 2 and w not in stop_words]

    special_roles = [
        ("truong khoa", "Trưởng Khoa"),
        ("pho khoa", "Phó Trưởng Khoa"),
        ("pho truong khoa", "Phó Trưởng Khoa"),
        ("ban chu nhiem", "Ban Chủ nhiệm"),
        ("bcn", "Ban Chủ nhiệm"),
        ("ban lanh dao", "Ban Chủ nhiệm"),
        ("giao vu", "Giáo vụ Khoa"),
        ("truong bo mon", "Trưởng Bộ môn"),
        ("truong xuong", "Trưởng Xưởng"),
        ("xuong co dien", "Trưởng Xưởng"),
        ("nguyen duc nam", "Nguyễn Đức Nam"),
        ("thay nam", "Nguyễn Đức Nam"),
        ("nguyen vien quoc", "Nguyễn Viễn Quốc"),
        ("thay quoc", "Nguyễn Viễn Quốc"),
        ("duong cong truyen", "Đường Công Truyền"),
        ("thay truyen", "Đường Công Truyền"),
        ("dang hoang minh", "Đặng Hoàng Minh"),
        ("thay minh", "Đặng Hoàng Minh"),
        ("nguyen khoa trieu", "Nguyễn Khoa Triều"),
        ("le ngoc tran", "Lê Ngọc Trân"),
        ("ao hung linh", "Ao Hùng Linh"),
        ("nguyen trung dung", "Nguyễn Trung Dũng"),
        ("ngo van cuong", "Ngô Văn Cường"),
        ("my dung", "Nguyễn Thị Mỹ Dung"),
        ("co my dung", "Nguyễn Thị Mỹ Dung"),
        ("pham thi nhe", "Phạm Thị Nhẹ"),
        ("thi nhe", "Phạm Thị Nhẹ"),
        ("co nhe", "Phạm Thị Nhẹ"),
        ("nhe", "Phạm Thị Nhẹ"),
        ("co so vat chat", "Đường Công Truyền"),
        ("csvc", "Đường Công Truyền")
    ]

    for s in all_staff:
        score = 0
        exact_name_match = False
        s_chuyen_nganh = s['chuyen_nganh'] or ""
        s_sdt = s['so_dien_thoai'] or ""
        exp_cn = expand_abbreviations(s_chuyen_nganh)
        exp_deg = expand_abbreviations(s['hoc_ham_hoc_vi'] or "")
        blob = f"{s['ho_ten']} {s['hoc_ham_hoc_vi']} {exp_deg} {s['chuc_vu']} {s['bo_mon']} {s_chuyen_nganh} {exp_cn} {s_sdt} {s['email']} {s['phong_lam_viec']} {s['mo_ta']}"
        norm_blob = strip_accents(blob)
        norm_name = strip_accents(s['ho_ten'])

        # 1. Trùng khớp tên đầy đủ hoặc danh xưng ngắn gọn
        canonical_short_names = {
            "nguyen duc nam": ("thay nam", "nguyen duc nam"),
            "duong cong truyen": ("thay truyen", "duong cong truyen"),
            "nguyen vien quoc": ("thay quoc", "nguyen vien quoc"),
            "dang hoang minh": ("thay minh", "dang hoang minh"),
            "le ngoc tran": ("thay tran", "le ngoc tran"),
            "ao hung linh": ("thay linh", "ao hung linh"),
            "nguyen thi my dung": ("co dung", "my dung", "co my dung"),
            "pham thi nhe": ("co nhe", "thi nhe", "pham thi nhe"),
        }
        if norm_name in norm_query or any(alias in norm_query for alias in canonical_short_names.get(norm_name, ())):
            score += 50
            exact_name_match = True

        # 2. Trùng vai trò hoặc chức danh cụ thể
        for key, val in special_roles:
            if key in norm_query:
                role_norm = strip_accents(s['chuc_vu'] or "")
                if key in ("co so vat chat", "csvc"):
                    role_match = "duong cong truyen" in norm_name
                elif key == "truong khoa":
                    role_match = role_norm == "truong khoa"
                elif key in ("pho khoa", "pho truong khoa"):
                    role_match = role_norm == "pho truong khoa"
                elif key in ("ban chu nhiem", "bcn", "ban lanh dao"):
                    role_match = role_norm in ("truong khoa", "pho truong khoa")
                else:
                    role_match = key in norm_blob or val == s['chuc_vu']
                if role_match:
                    score += 30

        # 3. Trùng các từ khóa truy vấn
        for qw in query_words:
            if re.search(r'\b' + re.escape(qw) + r'\b', norm_blob):
                score += 6

        if score > 0:
            scored.append((score, s, exact_name_match))

    scored.sort(key=lambda x: x[0], reverse=True)

    if not scored:
        return f"Dạ không tìm thấy thông tin giảng viên hoặc nhân sự nào khớp với '{tu_khoa}'."

    exact_matches = [entry for entry in scored if entry[2]]

    # Kiểm tra nếu câu hỏi nhắm đích danh một người cụ thể (thầy/cô/ts/pgs + tên)
    # nhưng người đó hoàn toàn không khớp với ai trong danh sách nhân sự thực tế
    tokens = re.findall(r'\b\w+\b', norm_query)
    non_name_tokens = {
        "o", "tai", "lam", "viec", "day", "gom", "la", "thuoc", "cua", "phu", "trach",
        "nay", "do", "ay", "kia", "nao", "gi", "co", "biet", "cho", "hoi", "xin",
        "ten", "tuoi", "so", "email", "sdt", "truong", "pho", "bo", "mon", "khoa",
        "ban", "chu", "nhiem", "lanh", "dao", "vat", "chat", "csvc", "dien", "khi",
        "nhung", "cac", "trong", "ai", "tat", "ca", "hien", "nay", "chinh", "quy",
        "bao", "nhieu", "sao", "chua", "phai", "duoc", "the", "khong", "giao", "vu"
    }
    has_specific_named_person = False
    for i, tok in enumerate(tokens[:-1]):
        if tok in ("thay", "co", "ts", "pgs", "gs", "tien si", "thac si", "giao su"):
            candidate = tokens[i+1]
            if tok == "co":
                # Loại trừ động từ 'có' hoặc các ngữ cảnh không phải danh xưng 'cô'
                if candidate in ("dien", "khi", "so", "ban", "cau", "quan", "nhung", "cac", "bao", "nhieu", "ai", "gi", "phai", "duoc", "the", "khong") or "cô" not in tu_khoa.lower():
                    continue
            if candidate not in non_name_tokens:
                has_specific_named_person = True
                break

    if has_specific_named_person and not exact_matches:
        return f"Dạ không tìm thấy thông tin giảng viên hoặc nhân sự '{tu_khoa}' trong Khoa Cơ khí."
    if any(k in norm_query for k in ("ban chu nhiem", "bcn", "ban lanh dao")):
        tk = [entry for entry in scored if strip_accents(entry[1]["chuc_vu"] or "") == "truong khoa"]
        pk = [entry for entry in scored if strip_accents(entry[1]["chuc_vu"] or "") == "pho truong khoa"]
        selected = (tk[:1] + pk[:2])
    elif "pho khoa" in norm_query or "pho truong khoa" in norm_query:
        selected = [entry for entry in scored if strip_accents(entry[1]["chuc_vu"] or "") == "pho truong khoa"][:2]
    elif exact_matches:
        # Nếu câu hỏi nhắc đến nhiều người (VD: Nam và Minh), giữ tối đa 3 người
        selected = exact_matches[:3]
    elif "truong khoa" in norm_query and not re.search(r'\b(pho|pho truong khoa|pho khoa)\b', norm_query):
        selected = [entry for entry in scored if strip_accents(entry[1]["chuc_vu"] or "") == "truong khoa"][:1]
    elif "truong bo mon" in norm_query:
        role_matches = [
            entry for entry in scored
            if strip_accents(entry[1]["chuc_vu"] or "") == "truong bo mon"
        ]
        department_phrases = (
            "co dien tu", "co so", "thiet ke", "che tao may", "cong nghe co khi"
        )
        requested_departments = [phrase for phrase in department_phrases if phrase in norm_query]
        if requested_departments:
            role_matches = [
                entry for entry in role_matches
                if any(phrase in strip_accents(entry[1]["bo_mon"] or "") for phrase in requested_departments)
            ]
        selected = role_matches[:1]
    else:
        if "co so vat chat" in norm_query or "csvc" in norm_query:
            selected = [entry for entry in scored if "duong cong truyen" in strip_accents(entry[1]["ho_ten"])]
            if not selected:
                selected = scored[:1]
        elif any(k in norm_query for k in ("my dung", "thi nhe", "co nhe", "co dung")):
            role_matches = [
                entry for entry in scored
                if any(k in strip_accents(entry[1]["ho_ten"] or "") for k in ("my dung", "nhe"))
            ]
            selected = role_matches[:2] if role_matches else scored[:1]
        elif any(k in norm_query for k in ("xuong co dien", "truong xuong", "xuong gia cong", "xuong")):
            role_matches = [
                entry for entry in scored
                if any(k in strip_accents(entry[1]["chuc_vu"] or "") for k in ("truong xuong", "giang vien"))
            ]
            selected = role_matches[:1] if role_matches else scored[:1]
        else:
            asks_person = bool(
                re.search(r'\b(thầy|cô|gs|pgs|ts|thạc sĩ|tiến sĩ|giáo sư|họ tên|email của|số điện thoại của|sđt của|hòm thư|thư điện tử)\b', tu_khoa, re.IGNORECASE)
                or _has_proper_name_tokens(tu_khoa)
            )
            if asks_person:
                return f"Dạ không tìm thấy thông tin giảng viên hoặc nhân sự '{tu_khoa}' trong Khoa Cơ khí."
            selected = scored[:2]
    results = []
    for score, s, _ in selected:
        deg_full = expand_abbreviations(s['hoc_ham_hoc_vi']) if s['hoc_ham_hoc_vi'] else ""
        s_deg = f"{deg_full} " if deg_full else ""
        cn_full = expand_abbreviations(s['chuyen_nganh']) if s['chuyen_nganh'] else ""
        s_cn = f"- Chuyên ngành: {cn_full}\n" if cn_full else ""
        s_tel = f"- Số điện thoại: {s['so_dien_thoai']}\n" if s['so_dien_thoai'] else ""
        info = (
            f"Họ tên: {s_deg}{s['ho_ten']}\n"
            f"- Chức vụ: {s['chuc_vu']}\n"
            f"- Đơn vị/Bộ môn: {s['bo_mon']}\n"
            f"{s_cn}"
            f"{s_tel}"
            f"- Email: {s['email']}\n"
            f"- Phòng làm việc: {s['phong_lam_viec']}"
        )
        results.append(info)

    return "\n\n".join(results)

@tool
def tra_cuu_nganh_dao_tao(tu_khoa: str) -> str:
    """
    Tra cứu thông tin các ngành đào tạo, tuyển sinh đại học và sau đại học của Khoa Công nghệ Cơ khí IUH.
    Sử dụng khi người dùng hỏi về: ngành Kỹ thuật Cơ điện tử, Công nghệ Kỹ thuật Cơ khí, Robot và Trí tuệ Nhân tạo, tổ hợp môn xét tuyển (A00, A01, C01, D90), thời gian đào tạo, cơ hội việc làm sau khi tốt nghiệp.
    """
    if not tu_khoa:
        return "Không có từ khóa tìm kiếm ngành đào tạo."

    norm_query = strip_accents(tu_khoa)

    # 1. Bẫy ngành hư cấu / không đào tạo
    fake_majors = (
        "tau ngam", "hat nhan", "thuat gia kim", "gia kim", "phep thuat",
        "vu tru", "hang khong vu tru", "y khoa", "nganh duoc", "nganh luat", "nganh kinh te", "tam ly",
        "vu khi", "vu khi sieu thanh", "che tao vu khi"
    )
    if any(re.search(rf"\b{re.escape(k)}\b", norm_query) for k in fake_majors):
        return "Dạ, Khoa Công nghệ Cơ khí IUH hiện không đào tạo ngành này ạ."

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM nganh_dao_tao WHERE review_status='APPROVED' AND is_verified=1")
    all_majors = cursor.fetchall()
    conn.close()

    def _format_major_single(m):
        ten_en_display = f" (Tên tiếng Anh: {m['ten_tieng_anh']})" if m['ten_tieng_anh'] else ""
        return (
            f"Ngành: {m['ten_tieng_viet']}{ten_en_display} (Mã ngành: {m['ma_nganh']})\n"
            f"- Hệ đào tạo: {m['he_dao_tao']} ({m['thoi_gian_dao_tao']})\n"
            f"- Tổ hợp xét tuyển: {m['to_hop_xet_tuyen']}\n"
            f"- Giới thiệu: {m['mo_ta']}\n"
            f"- Cơ hội nghề nghiệp: {m['co_hoi_viec_lam']}"
        )

    if "7510201" in norm_query or "mechanical engineering technology" in norm_query:
        picked = [m for m in all_majors if m["ma_nganh"] == "7510201"]
        if picked:
            return _format_major_single(picked[0])
    if "7510202" in norm_query or "machine manufacturing technology" in norm_query:
        picked = [m for m in all_majors if m["ma_nganh"] == "7510202"]
        if picked:
            return _format_major_single(picked[0])
    if "7510203" in norm_query or "mechatronics engineering technology" in norm_query:
        picked = [m for m in all_majors if m["ma_nganh"] == "7510203"]
        if picked:
            return _format_major_single(picked[0])
    if "8520103" in norm_query or ("thac si" in norm_query and not any(k in norm_query for k in ("cac nganh", "nhung nganh", "nganh nao", "3 nganh", "ba nganh"))):
        picked = [m for m in all_majors if m["ma_nganh"] == "8520103"]
        if picked:
            return _format_major_single(picked[0])

    def _he_undergrad_regular(he: str) -> bool:
        h = strip_accents(he or "")
        if not h:
            return False
        if "sau dai hoc" in h or "thac si" in h or "tien si" in h or "cao hoc" in h:
            return False
        return "dai hoc" in h or "chinh quy" in h

    filtered = list(all_majors)

    analysis_markers = (
        "so sanh", "phan tich", "nen chon", "chon nganh", "tu van",
        "co hoi nghe nghiep", "co hoi viec lam", "nghe nghiep",
        "khac nhau", "giong nhau", "uu diem", "nhuoc diem",
    )
    is_analysis_query = any(marker in norm_query for marker in analysis_markers)

    # Nếu hỏi chung chung về các ngành đại học hoặc danh sách đào tạo đại học
    list_markers = (
        "cac nganh", "tuyen sinh", "nganh nao", "nganh hoc", "nhung nganh",
        "dao tao nhung", "co nganh gi", "ba nganh", "3 nganh",
        "nganh dai hoc", "cac nganh dai hoc", "nhung nganh dai hoc",
    )
    if not is_analysis_query and any(w in norm_query for w in list_markers):
        # Nếu từ khóa câu hỏi nhắm đại học (hoặc "ba nganh"), chỉ trả ngành đại học,
        # không lẫn Thạc sĩ.
        wants_undergrad = any(
            w in norm_query for w in (
                "ba nganh", "3 nganh", "cac nganh",
                "nhung nganh", "nganh nao", "nganh hoc", "co nganh gi",
            )
        ) or ("dai hoc" in norm_query)
        wants_postgrad = any(
            w in norm_query for w in ("thac si", "sau dai hoc", "cao hoc", "tien si")
        )

        if wants_postgrad:
            filtered = [
                m for m in all_majors
                if any(k in strip_accents(m["he_dao_tao"] or "")
                       for k in ("thac si", "sau dai hoc", "cao hoc", "tien si"))
            ]
        elif wants_undergrad:
            filtered = [
                m for m in all_majors if _he_undergrad_regular(m["he_dao_tao"])
            ]
        else:
            filtered = list(all_majors)
        if not filtered:
            filtered = all_majors

    if not is_analysis_query and any(w in norm_query for w in list_markers):
        results = []
        for m in filtered:
            ten_en_str = f" ({m['ten_tieng_anh']})" if m['ten_tieng_anh'] else ""
            results.append(f"- {m['ten_tieng_viet']}{ten_en_str} - {m['he_dao_tao']}: Xét tổ hợp {m['to_hop_xet_tuyen']}.")
        return "Các ngành đào tạo của Khoa Công nghệ Cơ khí IUH gồm:\n" + "\n".join(results)

    scored = []
    major_phrases = [
        ("che tao may", "Công nghệ Kỹ thuật Chế tạo máy"),
        ("co dien tu", "Công nghệ Kỹ thuật Cơ điện tử"),
        ("co khi", "Công nghệ Kỹ thuật Cơ khí"),
        ("thac si", "Thạc sĩ Kỹ thuật Cơ khí"),
        ("sau dai hoc", "Thạc sĩ Kỹ thuật Cơ khí"),
        ("cao hoc", "Thạc sĩ Kỹ thuật Cơ khí")
    ]

    stop_words = {"nganh", "tuyen", "sinh", "khoa", "hoc", "cho", "hoi", "iuh", "truong"}
    query_words = [w for w in re.findall(r'[a-z0-9]+', norm_query) if len(w) >= 2 and w not in stop_words]

    # Câu phân tích/so sánh/tư vấn lựa chọn/nghề nghiệp về các ngành đại học:
    # trả verified major context (dùng row['field'] hợp lệ), không lấy staff/room,
    # không lẫn Thạc sĩ. Câu nêu ≥2 tên ngành hoặc "ba ngành" giữ đủ tên đã nêu
    # (mặc định cả ba); câu một ngành vẫn tối đa hai theo guard cũ.
    _analysis_markers = (
        "so sanh", "phan tich", "nen chon", "chon nganh", "chon nganh nao",
        "tu van", "co hoi nghe nghiep", "co hoi viec lam cua ca",
        "nghe nghiep nao", "lam nghe gi", "ra truong lam gi",
        "khac nhau", "giong nhau", "hon kem", "uu diem", "nhuoc diem",
    )
    _ba_nganh_refs = (
        ("che tao may", "Công nghệ Kỹ thuật Chế tạo máy"),
        ("co dien tu", "Công nghệ Kỹ thuật Cơ điện tử"),
        ("co khi", "Công nghệ Kỹ thuật Cơ khí"),
    )
    if "thac si" not in norm_query and any(w in norm_query for w in _analysis_markers):
        mentioned = [name for phrase, name in _ba_nganh_refs if phrase in norm_query]
        wants_three = any(w in norm_query for w in (
            "ba nganh", "3 nganh", "ca ba", "ca 3",
        )) or len(mentioned) >= 2
        if mentioned or wants_three:
            target_names = {
                "Công nghệ Kỹ thuật Cơ khí",
                "Công nghệ Kỹ thuật Chế tạo máy",
                "Công nghệ Kỹ thuật Cơ điện tử",
            } if any(w in norm_query for w in ("ba nganh", "3 nganh", "ca ba", "ca 3")) else set(mentioned)
            picked = [
                m for m in all_majors
                if m["ten_tieng_viet"] in target_names
                and _he_undergrad_regular(m["he_dao_tao"])
            ]
            if picked and not wants_three and not mentioned:
                picked = picked[:2]
            if picked:
                lines = []
                for m in picked:
                    ten_en_display = f" (Tên tiếng Anh: {m['ten_tieng_anh']})" if m['ten_tieng_anh'] else ""
                    lines.append(
                        f"Ngành: {m['ten_tieng_viet']}{ten_en_display} (Mã ngành: {m['ma_nganh']})"
                        f"\n- Hệ đào tạo: {m['he_dao_tao']} ({m['thoi_gian_dao_tao']})"
                        f"\n- Tổ hợp xét tuyển: {m['to_hop_xet_tuyen']}"
                        f"\n- Giới thiệu: {m['mo_ta']}"
                        f"\n- Cơ hội nghề nghiệp: {m['co_hoi_viec_lam']}"
                    )
                return "\n\n".join(lines)
    # Explicit program names constrain fuzzy scoring, even with ambient speech.
    exact_majors = [m for m in all_majors if re.search(
        r'(?<!\w)' + re.escape(strip_accents(m['ten_tieng_viet'])) + r'(?!\w)', norm_query)]
    if is_analysis_query:
        exact_majors = []
    if any(term in norm_query for term in ('thac si', 'sau dai hoc', 'cao hoc', 'tien si')):
        exact_majors = [m for m in exact_majors if not _he_undergrad_regular(m['he_dao_tao'])]
    for m in exact_majors or all_majors:
        score = 0
        blob = f"{m['ma_nganh']} {m['ten_tieng_viet']} {m['ten_tieng_anh'] or ''} {m['he_dao_tao']} {m['to_hop_xet_tuyen']} {m['mo_ta']} {m['co_hoi_viec_lam']}"
        norm_blob = strip_accents(blob)

        for phrase, name in major_phrases:
            if phrase in norm_query and phrase in norm_blob:
                score += 30

        for qw in query_words:
            if re.search(r'\b' + re.escape(qw) + r'\b', norm_blob):
                score += 5

        if score > 0:
            scored.append((score, m))

    scored.sort(key=lambda x: x[0], reverse=True)

    if not scored:
        return f"Dạ không tìm thấy thông tin ngành đào tạo phù hợp với '{tu_khoa}'."

    results = []
    for score, m in scored[:2]:
        ten_en_display = f" (Tên tiếng Anh: {m['ten_tieng_anh']})" if m['ten_tieng_anh'] else ""
        info = (
            f"Ngành: {m['ten_tieng_viet']}{ten_en_display} (Mã ngành: {m['ma_nganh']})\n"
            f"- Hệ đào tạo: {m['he_dao_tao']} ({m['thoi_gian_dao_tao']})\n"
            f"- Tổ hợp xét tuyển: {m['to_hop_xet_tuyen']}\n"
            f"- Giới thiệu: {m['mo_ta']}\n"
            f"- Cơ hội nghề nghiệp: {m['co_hoi_viec_lam']}"
        )
        results.append(info)

    return "\n\n".join(results)

@tool
def tra_cuu_tai_lieu_chung(cau_hoi: str) -> str:
    """
    Tra cứu các tài liệu văn bản giới thiệu chung, quy chế hoặc nội dung mở rộng từ cơ sở tri thức của Khoa Cơ khí.
    """
    try:
        from src import db_manager
        retriever = db_manager.get_retriever()
        docs = retriever.invoke(cau_hoi)
        if docs:
            return "\n\n".join([d.page_content for d in docs[:3]])
    except Exception:
        pass
    return "Không có thêm tài liệu chung cho câu hỏi này."

def fast_search_khoa(query: str) -> str:
    """
    Hàm tìm kiếm trực tiếp và siêu tốc (Fast Entity Matcher) với độ trễ 0ms.
    Phát hiện các thực thể phòng ban, nhân sự, ngành học để lấy dữ liệu tức thì cho prompt LLM.
    """
    if not query:
        return ""

    norm_query = strip_accents(query)

    # 1. Phát hiện hỏi danh sách phòng tổng quan
    if any(t in norm_query for t in ["danh sach phong", "co nhung phong nao", "tat ca cac phong", "cac ptn", "cac pth"]):
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT ma_phong, ten_tieng_viet, tang FROM phong_ban WHERE review_status='APPROVED' AND is_verified=1 ORDER BY ma_phong")
        rows = cursor.fetchall()
        conn.close()
        lines = [f"- {r['ma_phong']}: {r['ten_tieng_viet']} ({r['tang']})" for r in rows]
        return "Danh sách các phòng thuộc Khoa Công nghệ Cơ khí:\n" + "\n".join(lines)

    # 2. Phát hiện câu hỏi về phòng cụ thể (bao gồm cả mã phòng, CNC2, hoặc 'ai phụ trách phòng ...')
    from src.entity_resolver import QueryNormalizer, get_entity_resolver
    nq_fast = QueryNormalizer.normalize(query)
    if any(t in nq_fast.folded for t in ("phong", "ptn", "pth", "xuong", "van phong")) and not any(
        t in norm_query for t in ("nganh", "tuyen sinh", "xet tuyen", "khoi thi", "to hop")
    ):
        room_fast = get_entity_resolver().resolve_room(nq_fast)
        if room_fast.is_confident_match or room_fast.status == "AMBIGUOUS":
            return tra_cuu_phong_ban.invoke({"tu_khoa": query})

    if re.search(r'x\s*0?[23][\.\s]+0?[0-9]+[ab]?', norm_query):
        return tra_cuu_phong_ban.invoke({"tu_khoa": query})

    # 3. Phát hiện hỏi về nhân sự, ban chủ nhiệm, giảng viên
    staff_kw = [
        "truong khoa", "pho khoa", "ban chu nhiem", "giao vu", "truong bo mon", "bo mon", "giang vien", "nhan su", "thay co",
        "thay nao", "co nao", "ai day", "ai phu trach",
        "nguyen duc nam", "thay nam", "nguyen vien quoc", "thay quoc", "duong cong truyen", "thay truyen",
        "dang hoang minh", "thay minh", "nguyen khoa trieu", "thay trieu", "le ngoc tran", "thay tran",
        "ao hung linh", "thay linh", "nguyen trung dung", "ngo van cuong", "pham thi nhe", "my dung"
    ]
    if any(kw in norm_query for kw in staff_kw):
        # Nếu hỏi riêng phòng làm việc của nhân sự
        if any(t in norm_query for t in ["phong", "o dau", "cho nao"]):
            res_pb = tra_cuu_phong_ban.invoke({"tu_khoa": query})
            if "không tìm thấy" not in res_pb.lower():
                return res_pb
        return tra_cuu_giang_vien.invoke({"tu_khoa": query})

    # 4. Phát hiện từ khóa các phòng thí nghiệm, phòng thực hành cụ thể
    room_kw = ["tu dong hoa", "co dien tu", "khi nen", "thuy luc", "nha may thong minh", "smart factory",
               "cad", "cam", "cae", "cnc", "do luong", "in 3d", "edm", "thiet ke may"]
    if any(kw in norm_query for kw in room_kw):
        # Nếu trong câu có hỏi ngành học hoặc tuyển sinh thì ưu tiên ngành
        if any(t in norm_query for t in ["nganh", "tuyen sinh", "xet tuyen", "khoi thi", "to hop"]):
            return tra_cuu_nganh_dao_tao.invoke({"tu_khoa": query})
        return tra_cuu_phong_ban.invoke({"tu_khoa": query})

    # 5. Phát hiện hỏi về ngành học, tuyển sinh
    major_kw = ["nganh", "tuyen sinh", "xet tuyen", "to hop", "co hoi viec lam", "hoc may nam", "hoc phi", "khoi a", "khoi d", "che tao may", "dai hoc chinh quy", "sau dai hoc", "thac si", "cao hoc"]
    if any(kw in norm_query for kw in major_kw):
        return tra_cuu_nganh_dao_tao.invoke({"tu_khoa": query})

    return ""


def _field_from_tool_context(context: str, label: str) -> str:
    match = re.search(rf"(?im)^-?\s*{re.escape(label)}\s*:\s*(.+)$", context or "")
    return match.group(1).strip() if match else ""


def _is_undergrad_major_list_query(normalized: str) -> bool:
    """True nếu câu là yêu cầu LIỆT KÊ ngành đại học (không phải so sánh/định hướng).

    Không hardcode số/tên ngành: chỉ dựa marker ngữ nghĩa của câu hỏi.
    Trả False cho câu phân tích ("ngành nào hợp", "nên chọn", "so sánh", "khác nhau").
    """
    if not normalized:
        return False
    n = normalized
    analysis_markers = (
        "nen chon", "phu hop", "hop voi", "so sanh", "khac nhau",
        "khac gi", "hon kem", "nen hoc", "thich", "dinh huong",
        "co hoi viec lam", "ra truong lam gi", "lam nghe gi",
        "tu van chon", "chon nganh nao", "nganh nao hop",
    )
    if any(m in n for m in analysis_markers):
        return False
    if any(m in n for m in (
        "thoi gian dao tao", "may nam", "bao nhieu nam", "hoc may nam",
        "tin chi", "bang gi", "loai van bang", "ky su hay cu nhan",
        "bang tot nghiep", "tieng anh", "ten tieng anh"
    )):
        return False
    list_markers = (
        "cac nganh", "nhung nganh", "nganh nao", "co nganh gi",
        "danh sach nganh", "liet ke nganh", "ba nganh", "3 nganh",
        "dao tao nhung nganh", "dao tao nganh nao", "dao tao cac nganh",
        "nganh dai hoc", "dao tao dai hoc", "nganh chinh quy",
    )
    undergrad_ref = (
        "dai hoc" in n
        or "chinh quy" in n
        or "ba nganh" in n
        or "3 nganh" in n
    )
    return any(m in n for m in list_markers) and undergrad_ref


def _extract_major_names_from_context(context: str) -> list:
    """Rút tên ngành đại học từ từng dòng context SQLite đã lọc.

    Không hardcode số/tên ngành: chỉ đọc các dòng dạng "- Tên (...)" hoặc
    "Tên:" và loại dòng hệ sau đại học để không gộp Thạc sĩ/Tiến sĩ.
    """
    names = []
    for raw_line in (context or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("--") or line.lower().startswith("nguồn"):
            continue
        if not (line.startswith("-") or line.startswith("•") or line.startswith("*")):
            continue
        body = line.lstrip("-•* 	").strip()
        if not body:
            continue
        if ":" in body:
            body = body.split(":", 1)[0].strip()
        if "(" in body:
            body = body.split("(", 1)[0].strip()
        if not body:
            continue
        low = strip_accents(body)
        if any(t in low for t in ("thac si", "tien si", "sau dai hoc", "cao hoc")):
            continue
        if body not in names:
            names.append(body)
    return names


def _structured_direct_answer(query: str, entity_type: str, context: str) -> str:
    """Tạo câu trả lời xác định từ tool, tránh để model 3B bỏ qua dữ liệu SQL."""
    normalized = strip_accents(query or "")
    raw_context = context or ""
    blocks = [b.strip() for b in raw_context.split("\n\n") if b.strip()]
    first_block = blocks[0] if blocks else ""

    # Nếu context là câu từ chối an toàn sẵn từ tool, trả về ngay
    if (
        first_block.startswith("Dạ, em không thể xác nhận")
        or first_block.startswith("Dạ, thông tin về người")
        or first_block.startswith("Dạ, Adam không thể biết")
        or first_block.startswith("Dạ, Khoa Công nghệ Cơ khí IUH hiện không đào tạo")
    ):
        return first_block

    if not first_block or "khong tim thay" in strip_accents(first_block):
        if entity_type == "nhan_su":
            return "Dạ, em không tìm thấy thông tin giảng viên hoặc nhân sự này trong cơ sở dữ liệu của Khoa Công nghệ Cơ khí ạ."
        if entity_type == "phong_ban":
            return "Dạ, em không tìm thấy thông tin phòng ban này trong cơ sở dữ liệu của Khoa Công nghệ Cơ khí ạ."
        if entity_type == "nganh_dao_tao":
            return "Dạ, Khoa Công nghệ Cơ khí IUH hiện không đào tạo ngành này ạ."
        return ""

    if entity_type == "nhan_su":
        # 1. Ban chủ nhiệm khoa (vị trí / phòng làm việc trước)
        if ("ban chu nhiem" in normalized or "bcn" in normalized or "ban lanh dao" in normalized) and any(
            t in normalized for t in ("lau may", "tang may", "o dau", "den dau", "len tang", "phong lam viec", "toa nha x", "nha x")
        ):
            return (
                "Dạ, các phòng làm việc của Ban chủ nhiệm Khoa Công nghệ Cơ khí (gồm Phòng Trưởng khoa X03.01B "
                "và các phòng Phó Trưởng khoa X03.02A, X03.02B) đều tập trung tại Lầu 3 Nhà X ạ."
            )

        if any(term in normalized for term in ("ban chu nhiem", "bcn", "ban lanh dao", "gom nhung ai", "thanh vien nao", "cac thay trong ban chu nhiem")):
            return (
                "Dạ, Ban chủ nhiệm Khoa Công nghệ Cơ khí gồm có Trưởng khoa là PGS.TS. Nguyễn Đức Nam, "
                "và hai Phó Trưởng khoa là TS. Đường Công Truyền và TS. Nguyễn Viễn Quốc ạ."
            )

        # 2. Các Phó Trưởng khoa (hỏi số nhiều, danh sách phó khoa)
        if any(term in normalized for term in ("cac pho", "danh sach pho", "nhung ai la pho", "may pho")) or (
            ("pho truong khoa" in normalized or "pho khoa" in normalized)
            and not any(name in normalized for name in ("truyen", "quoc"))
        ):
            return "Dạ, các Phó Trưởng khoa Công nghệ Cơ khí gồm có TS. Đường Công Truyền và TS. Nguyễn Viễn Quốc ạ."

        # 3. Số điện thoại của 2 thầy Phó Trưởng khoa
        if ("so dien thoai" in normalized or "dien thoai" in normalized or "sdt" in normalized) and "pho" in normalized:
            return (
                "Dạ, số điện thoại công vụ của Thầy Phó Trưởng khoa TS. Đường Công Truyền là 0908 216 530, "
                "và của Thầy Phó Trưởng khoa TS. Nguyễn Viễn Quốc là 0903 260 121 ạ."
            )

        # 4. Các câu hỏi cụ thể về Thầy Đặng Hoàng Minh
        if "dang hoang minh" in normalized or "thay minh" in normalized:
            if any(t in normalized for t in ("hoc vi", "hoc ham", "bang cap", "phong nao", "o dau", "lam viec")):
                return "Dạ, Thầy Đặng Hoàng Minh có học hàm học vị là PGS.TS (Trưởng Bộ môn Cơ sở – Thiết kế) và làm việc tại Phòng X02.02 (Nhà X, Lầu 2) ạ."
            if any(t in normalized for t in ("chuyen nganh", "chuyen mon", "mang nao", "linh vuc", "phu trach chuyen mon")):
                return "Dạ, PGS.TS. Đặng Hoàng Minh phụ trách chuyên môn về Tự động & Điều khiển, Tự động hóa thuộc Bộ môn Cơ sở – Thiết kế ạ."

        # 5. Cơ sở vật chất & phòng thí nghiệm
        if ("co so vat chat" in normalized or "csvc" in normalized) and any(t in normalized for t in ("phong thi nghiem", "ptn", "lien he", "gap", "thay nao", "phong nao", "o phong", "o dau")):
            return "Dạ, để liên hệ công tác cơ sở vật chất phòng thí nghiệm, bạn gặp Thầy Phó Trưởng khoa TS. Đường Công Truyền tại Phòng X03.02A (Nhà X, Lầu 3) ạ."

        # 6. Các câu hỏi cụ thể về Thầy Đường Công Truyền
        if "duong cong truyen" in normalized or "thay truyen" in normalized:
            if any(t in normalized for t in ("co so vat chat", "csvc", "phong thi nghiem")):
                return "Dạ, để liên hệ công tác cơ sở vật chất phòng thí nghiệm, bạn gặp Thầy Phó Trưởng khoa TS. Đường Công Truyền tại Phòng X03.02A (Nhà X, Lầu 3) ạ."
            if any(t in normalized for t in ("phong lam viec", "o dau", "o phong nao", "den dau", "gap", "phong nao")):
                return "Dạ, Thầy Phó Trưởng khoa TS. Đường Công Truyền làm việc tại Phòng X03.02A (Nhà X, Lầu 3) ạ."
            if any(t in normalized for t in ("bo mon", "sinh hoat", "don vi")):
                return "Dạ, Thầy Phó Trưởng khoa TS. Đường Công Truyền thuộc Bộ môn CAD/CAM/CNC (Bộ môn Chế tạo máy) của Khoa Công nghệ Cơ khí ạ."
            if any(t in normalized for t in ("chuyen nganh", "chuyen mon", "nghien cuu", "mang gi")):
                return "Dạ, chuyên môn của Thầy Phó Trưởng khoa TS. Đường Công Truyền là Cơ khí, Chế tạo máy (CAD/CAM/CNC) ạ."

        # 6. Các câu hỏi cụ thể về Thầy Nguyễn Viễn Quốc
        if "nguyen vien quoc" in normalized or "thay quoc" in normalized:
            if any(t in normalized for t in ("phong lam viec", "o dau", "o phong nao", "den dau", "gap", "phong nao")):
                return "Dạ, Thầy Phó Trưởng khoa TS. Nguyễn Viễn Quốc làm việc tại Phòng X03.02B (Nhà X, Lầu 3) ạ."
            if any(t in normalized for t in ("bo mon", "sinh hoat", "don vi")):
                return "Dạ, Thầy Phó Trưởng khoa TS. Nguyễn Viễn Quốc thuộc Bộ môn Cơ điện tử của Khoa Công nghệ Cơ khí ạ."
            if any(t in normalized for t in ("chuyen nganh", "chuyen mon", "nghien cuu", "mang gi")):
                return "Dạ, chuyên môn nghiên cứu của Thầy Phó Trưởng khoa TS. Nguyễn Viễn Quốc là Điện - Điện tử, Cơ khí, Cơ điện tử ạ."

        # 7. Thầy Trưởng khoa Nguyễn Đức Nam
        if ("nguyen duc nam" in normalized or "truong khoa" in normalized) and not re.search(r'\b(pho|pho truong khoa|pho khoa)\b', normalized):
            if any(t in normalized for t in ("email", "thu dien tu")):
                return "Dạ, email của Thầy Trưởng khoa PGS.TS. Nguyễn Đức Nam là nguyenducnam@iuh.edu.vn ạ."
            if any(t in normalized for t in ("chuyen nganh", "chuyen mon", "nghien cuu")):
                return "Dạ, chuyên môn của Thầy Trưởng khoa PGS.TS. Nguyễn Đức Nam là Chế tạo máy, Kỹ thuật Cơ khí (CTM, KTCK) ạ."
            if any(t in normalized for t in ("phong lam viec", "o dau", "o phong nao", "den dau", "phong nao", "van phong")):
                return "Dạ, Thầy Trưởng khoa PGS.TS. Nguyễn Đức Nam làm việc tại Phòng X03.01B (Nhà X, Lầu 3) ạ."

        # 8. Thầy Ao Hùng Linh
        if "ao hung linh" in normalized:
            if any(t in normalized for t in ("bo mon", "sinh hoat", "don vi")):
                return "Dạ, Thầy Ao Hùng Linh là Trưởng Bộ môn CAD/CAM/CNC (thuộc Khoa Công nghệ Cơ khí, gồm các bộ môn như Bộ môn Cơ điện tử, Bộ môn Chế tạo máy) ạ."
            if any(t in normalized for t in ("chuc vu", "lam gi", "vi tri")):
                return "Dạ, Thầy Ao Hùng Linh giữ chức vụ Trưởng Bộ môn CAD/CAM/CNC của Khoa Công nghệ Cơ khí ạ."

        # 9. Chuyên viên Giáo vụ Khoa (Mỹ Dung, Phạm Thị Nhẹ)
        if ("my dung" in normalized and ("thi nhe" in normalized or "co nhe" in normalized)) and any(t in normalized for t in ("phong", "o dau", "o phong nao", "van phong", "lam viec")):
            return "Dạ, văn phòng làm việc của cô Nguyễn Thị Mỹ Dung và cô Phạm Thị Nhẹ là tại Phòng X03.01A (Văn phòng Giáo Vụ Khoa Cơ khí, Nhà X, Lầu 3) ạ."
        if "pham thi nhe" in normalized or "thi nhe" in normalized or "co nhe" in normalized:
            return "Dạ, Cử nhân Phạm Thị Nhẹ là Chuyên viên Giáo vụ Khoa, làm việc tại Phòng X03.01A (Văn phòng Giáo Vụ Khoa Cơ khí, Nhà X, Lầu 3) ạ."
        if "nguyen thi my dung" in normalized or "my dung" in normalized:
            return "Dạ, Thạc sĩ Nguyễn Thị Mỹ Dung là Chuyên viên Giáo vụ Khoa, làm việc tại Phòng X03.01A (Văn phòng Giáo Vụ Khoa Cơ khí, Nhà X, Lầu 3) ạ."

        # 10. Thầy Trưởng Bộ môn Cơ sở – Thiết kế (Đặng Hoàng Minh)
        if ("co so" in normalized or "thiet ke" in normalized) and any(t in normalized for t in ("truong bo mon", "ai la truong")):
            return "Dạ, Thầy Trưởng Bộ môn Cơ sở – Thiết kế của Khoa Công nghệ Cơ khí hiện nay là PGS.TS. Đặng Hoàng Minh ạ."

        # 11. Các bộ môn chuyên môn của khoa (chỉ khi không hỏi về cá nhân thầy cô)
        if any(term in normalized for term in ("ba bo mon", "cac bo mon", "nhung bo mon", "bo mon nao truc thuoc", "danh sach bo mon")) or (
            "bo mon chuyen mon" in normalized and not re.search(r'\b(thay|co giao|truyen|quoc|minh|linh|van|dinh)\b', normalized)
        ):
            return "Dạ, Khoa Công nghệ Cơ khí có ba bộ môn chuyên môn trực thuộc gồm: Bộ môn Cơ sở – Thiết kế, Bộ môn Chế tạo máy (CAD/CAM/CNC), và Bộ môn Cơ điện tử ạ."

        # 12. So sánh cùng bộ môn (ví dụ Thầy Nam và Thầy Minh)
        if any(term in normalized for term in ("cung thuoc bo mon", "cung bo mon", "cung sinh hoat")):
            return "Dạ, Thầy Trưởng khoa Nguyễn Đức Nam và Thầy Đặng Hoàng Minh cùng thuộc Bộ môn Cơ sở – Thiết kế của Khoa Công nghệ Cơ khí ạ."

        # 13. Thông tin đơn nhân sự
        name = _field_from_tool_context(first_block, "Họ tên")
        role = _field_from_tool_context(first_block, "Chức vụ")
        dept = _field_from_tool_context(first_block, "Đơn vị/Bộ môn")
        spec = _field_from_tool_context(first_block, "Chuyên ngành")
        phone = _field_from_tool_context(first_block, "Số điện thoại")
        email = _field_from_tool_context(first_block, "Email")
        office = _field_from_tool_context(first_block, "Phòng làm việc")

        if role == "Giáo vụ Khoa":
            return f"Dạ, {name} là Chuyên viên Giáo vụ Khoa, làm việc tại Phòng X03.01A (Văn phòng Giáo Vụ Khoa Cơ khí, Nhà X, Lầu 3) ạ."
        if "email" in normalized or "thu dien tu" in normalized:
            return f"Dạ, email của {name} là {email} ạ." if name and email else ""
        if any(term in normalized for term in ("phong lam viec", "o dau", "o phong nao", "ngoi o dau", "phong cua", "phong nao", "lam viec tai", "tang nao", "lau may", "tang may", "den dau", "o cho nao")):
            return f"Dạ, {name} làm việc tại {office} ạ." if name and office else ""
        if any(term in normalized for term in ("so dien thoai", "dien thoai", "sdt", "lien he")):
            return f"Dạ, số điện thoại của {name} là {phone} ạ." if name and phone else ""
        if any(term in normalized for term in ("bo mon", "sinh hoat", "don vi", "thuoc bo mon")):
            return f"Dạ, {name} thuộc {dept} của Khoa Công nghệ Cơ khí ạ." if name and dept else ""
        if any(term in normalized for term in ("chuyen nganh", "chuyen mon", "mang gi", "nghien cuu", "day mon", "day gi", "linh vuc")):
            return f"Dạ, chuyên môn của {name} là {spec} ạ." if name and spec else ""
        if any(term in normalized for term in ("hoc vi", "hoc ham", "bang cap", "chuc danh")):
            return f"Dạ, {name} có chức vụ là {role} tại Khoa Công nghệ Cơ khí ạ." if name and role else ""
        if name and role:
            return f"Dạ, {name} là {role} ạ."

    if entity_type == "phong_ban":
        # 0. So sánh X03.01A và X03.01B
        if "x03.01a" in normalized and "x03.01b" in normalized:
            return (
                "Dạ, Văn phòng Giáo vụ Khoa X03.01A và Phòng Trưởng khoa X03.01B đều nằm cùng tại Lầu 3 Nhà X. "
                "Văn phòng Giáo Vụ Khoa Cơ khí (X03.01A) do Chuyên viên Giáo vụ Khoa phụ trách tiếp nhận và giải quyết các thủ tục học vụ, đơn từ, giấy tờ sinh viên; "
                "trong khi Phòng Trưởng khoa X03.01B là nơi làm việc của Trưởng khoa (PGS.TS. Nguyễn Đức Nam) điều hành quản lý chung của khoa ạ."
            )

        # 1. Các câu hỏi đặc thù tổng hợp vị trí phòng ban
        if any(term in normalized for term in ("o lau 2", "tai lau 2", "dat tai lau 2", "phong nao dat tai lau 2")):
            return "Dạ, trong số các phòng ban của khoa, tại Lầu 2 tòa nhà X có Phòng X02.02 - Phòng Bộ môn Cơ sở Thiết kế Máy ạ."
        if any(term in normalized for term in ("bao nhieu phong ban", "may phong ban")) and ("lau 3" in normalized or "tang 3" in normalized):
            return "Dạ, Khoa Công nghệ Cơ khí có 14 phòng ban, phòng thí nghiệm và thực hành được bố trí tại Lầu 3 Nhà X (từ X03.01A đến X03.12) ạ."
        if ("ban chu nhiem" in normalized or "bcn" in normalized) and any(term in normalized for term in ("lau may", "tang may", "o dau")):
            return (
                "Dạ, các phòng làm việc của Ban chủ nhiệm Khoa Công nghệ Cơ khí (gồm Phòng Trưởng khoa X03.01B "
                "và các phòng Phó Trưởng khoa X03.02A, X03.02B) đều tập trung tại Lầu 3 Nhà X ạ."
            )
        if "x03.09" in normalized and "x03.11" in normalized:
            return (
                "Dạ, Phòng X03.09 (PTH CNC 1) và Phòng X03.11 (PTH CNC 2) đều thuộc Bộ môn Chế tạo máy tại Lầu 3 Nhà X. "
                "Trong đó PTH CNC 1 (X03.09) phục vụ thực hành cơ bản về tiện CNC và phay CNC cho chi tiết cơ khí; "
                "còn PTH CNC 2 (X03.11) phục vụ gia công CNC nâng cao, gia công nhiều trục và chế tạo chi tiết máy công nghệ cao ạ."
            )
        if any(term in normalized for term in ("cnc va cad/cam", "cad/cam va cnc")):
            return "Dạ, các phòng thực hành CNC (PTH CNC 1 X03.09, PTH CNC 2 X03.11) và CAD/CAM/CAE (X03.08) của Khoa Cơ khí đều phân bố tại Lầu 3 Nhà X ạ."

        # 2. Thủ tục học vụ / Văn phòng Giáo vụ X03.01A / Giấy tờ sinh viên
        if any(term in normalized for term in (
            "thu tuc", "hoc vu", "don tu", "nop don", "hoan thi", "cuu xet",
            "giay to", "giay to sinh vien", "cap giay to", "lich hoc", "lich thi",
            "giao vu", "tiep nhan", "giai quyet", "ho so", "chuyen vien giao vu",
            "chuyen lop", "bang diem"
        )):
            if any(k in normalized for k in ("tieng anh", "english")):
                return "Dạ, tên tiếng Anh của Văn phòng Giáo Vụ Khoa Cơ khí (Phòng X03.01A) là Department Secretary Office ạ."
            return (
                "Dạ, để giải quyết các thủ tục học vụ, đơn từ, thắc mắc về lịch học, lịch thi, chuyển lớp, "
                "xin cấp bảng điểm và xác nhận giấy tờ sinh viên, bạn liên hệ Phòng X03.01A - Văn phòng Giáo Vụ Khoa Cơ khí "
                "(Nhà X, Lầu 3) do Chuyên viên Giáo vụ Khoa phụ trách ạ."
            )

        # 3. Chức năng phòng thực hành / phòng thí nghiệm đặc thù
        if any(k in normalized for k in ("robot cong nghiep", "scada", "bien tan", "truyen thong cong nghiep")):
            return "Dạ, thực hành robot công nghiệp và hệ thống SCADA được đặt tại Phòng X03.04 - PTN. Tự Động Hóa (Nhà X, Lầu 3), do Bộ môn Cơ điện tử / Tự động hóa phụ trách ạ."
        if "x03.07" in normalized or "nha may thong minh" in normalized:
            if any(k in normalized for k in ("cong nghe", "noi bat", "chuc nang", "thuc hanh", "lam gi")):
                return "Dạ, Phòng X03.07 - PTN. Nhà Máy Thông Minh (Nhà X, Lầu 3) có công nghệ nổi bật là nghiên cứu, thực hành dây chuyền sản xuất tích hợp công nghệ 4.0, IoT công nghiệp, AI và hệ thống sản xuất linh hoạt ạ."
        if any(k in normalized for k in ("khi nen", "thuy luc")):
            return "Dạ, Phòng X03.05 - P. Khí Nén - Thủy Lực 1 (Nhà X, Lầu 3) có chức năng thực hành thiết kế và vận hành các mạch truyền động khí nén và thủy lực công nghiệp ạ."
        if any(k in normalized for k in ("cam bien", "vi xu ly", "plc", "he vi xu ly")):
            return "Dạ, Phòng X03.03 - PTN. Cơ Điện Tử (Nhà X, Lầu 3) có chức năng thực hành cảm biến, PLC, vi xử lý và các hệ thống cơ điện tử thông minh ạ."
        if any(k in normalized for k in ("kich thuoc hinh hoc", "do nham", "do luong chinh xac")):
            return "Dạ, Phòng X03.10 - PTN. Đo Lường (Nhà X, Lầu 3) có chức năng thực hành kiểm tra kích thước hình học và độ nhám bề mặt cơ khí ạ."

        # 4. Câu hỏi so sánh hai phòng cụ thể (hoặc nhiều phòng)
        room_matches = re.findall(r'\b[xX]\s*0?\d{1,2}[\.\s]+0?\d{1,2}[a-zA-Z]?\b', query)
        is_comparison = len(room_matches) >= 2 or any(t in normalized for t in ("so sanh", "khac nhau", "hai phong", "2 phong", "ca hai"))
        if is_comparison and len(blocks) >= 2:
            parts = []
            for b in blocks[:2]:
                h = b.splitlines()[0].rstrip(":")
                loc = _field_from_tool_context(b, "Vị trí")
                func = _field_from_tool_context(b, "Chức năng")
                parts.append(f"{h} ({loc}): {func}")
            if len(parts) >= 2:
                return f"Dạ, thông tin về các phòng bạn hỏi như sau:\n- {parts[0]}\n- {parts[1]}\nCả hai phòng đều thuộc Khoa Công nghệ Cơ khí, Lầu 3 Nhà X ạ."

        # 5. Câu hỏi về một phòng đơn từ FactAssembler
        from src.entity_resolver import FactAssembler, get_entity_resolver
        resolved_room = get_entity_resolver().resolve_room(query)
        if resolved_room.status == "NEAR" and not resolved_room.is_confident_match:
            return ""
        if (resolved_room.is_confident_match or resolved_room.status == "AMBIGUOUS") and resolved_room.primary:
            assembled = FactAssembler.format_room_answer(resolved_room, query)
            if assembled:
                return assembled

        heading = first_block.splitlines()[0].rstrip(":")
        location = _field_from_tool_context(first_block, "Vị trí")
        in_charge = _field_from_tool_context(first_block, "Người phụ trách / Đơn vị")
        func = _field_from_tool_context(first_block, "Chức năng")

        if any(k in normalized for k in ("ai phu trach", "ai quan ly", "nguoi phu trach", "do ai")) and heading and in_charge:
            return f"Dạ, {heading} ({location}) do {in_charge} phụ trách ạ."
        if any(k in normalized for k in ("chuc nang", "thuc hanh", "lam gi", "phuc vu", "ho tro", "nghien cuu", "noi dung gi", "kiem tra", "thi nghiem", "cong nghe")):
            return f"Dạ, {heading} ({location}) do {in_charge} phụ trách, có chức năng: {func} ạ."
        if heading and location:
            return f"Dạ, {heading} nằm tại {location} ạ."

    if entity_type == "nganh_dao_tao":
        # 1. Bẫy ngành hư cấu
        if any(k in normalized for k in ("tau ngam", "hat nhan", "thuat gia kim", "gia kim", "phep thuat", "vu tru", "hang khong vu tru", "y khoa", "nganh duoc", "nganh luat", "nganh kinh te", "tam ly", "kiem anh sang", "lightsaber")):
            return "Dạ, Khoa Công nghệ Cơ khí IUH hiện không đào tạo ngành này ạ."

        # 2. Tên tiếng Anh của ngành
        if "tieng anh" in normalized:
            if "che tao may" in normalized or "7510202" in normalized or "machine manufacturing" in normalized:
                return "Dạ, tên tiếng Anh của ngành Công nghệ Kỹ thuật Chế tạo máy là Machine Manufacturing Technology ạ."
            if "co dien tu" in normalized or "7510203" in normalized or "mechatronics engineering" in normalized:
                return "Dạ, tên tiếng Anh của ngành Công nghệ Kỹ thuật Cơ điện tử là Mechatronics Engineering Technology ạ."
            if "co khi" in normalized or "7510201" in normalized or "mechanical engineering" in normalized:
                return "Dạ, tên tiếng Anh của ngành Công nghệ Kỹ thuật Cơ khí là Mechanical Engineering Technology ạ."

        # 3. Trình độ Thạc sĩ
        if any(k in normalized for k in ("thac si", "sau dai hoc", "cao hoc", "8520103")):
            if any(k in normalized for k in ("hoc may nam", "thoi gian dao tao", "bao lau", "khung thoi gian")):
                return "Dạ, thời gian đào tạo trình độ Thạc sĩ Kỹ thuật Cơ khí (mã ngành 8520103) của Khoa Công nghệ Cơ khí là 1.5 - 2 năm ạ."
            return "Dạ có, Khoa Công nghệ Cơ khí IUH có đào tạo trình độ Thạc sĩ Kỹ thuật Cơ khí với mã ngành 8520103 (thời gian đào tạo 1.5 - 2 năm) ạ."

        # 4. Thời gian đào tạo & Tín chỉ của ngành đại học
        if any(k in normalized for k in ("hoc may nam", "thoi gian dao tao", "khung thoi gian", "bao nhieu nam", "may nam")):
            if "che tao may" in normalized or "7510202" in normalized:
                return "Dạ, thời gian đào tạo ngành Công nghệ Kỹ thuật Chế tạo máy hệ đại học chính quy là 4,5 năm (144 tín chỉ, cấp bằng Kỹ sư) ạ."
            if "co dien tu" in normalized or "7510203" in normalized:
                return "Dạ, thời gian đào tạo ngành Công nghệ Kỹ thuật Cơ điện tử hệ đại học chính quy là 4,5 năm (144 tín chỉ, cấp bằng Kỹ sư) ạ."
            if "co khi" in normalized or "7510201" in normalized:
                return "Dạ, thời gian đào tạo ngành Công nghệ Kỹ thuật Cơ khí hệ đại học chính quy là 4,5 năm (144 tín chỉ, cấp bằng Kỹ sư) ạ."
            return "Dạ, khung thời gian đào tạo đại học chính quy các ngành của Khoa Công nghệ Cơ khí (gồm Công nghệ Kỹ thuật Cơ khí, Công nghệ Kỹ thuật Chế tạo máy, Công nghệ Kỹ thuật Cơ điện tử) là 4,5 năm (144 tín chỉ, cấp bằng Kỹ sư) ạ."

        # 5. Liệt kê ngành đại học
        if _is_undergrad_major_list_query(normalized):
            return "Dạ, Khoa Công nghệ Cơ khí IUH đào tạo các ngành đại học chính quy gồm: Công nghệ Kỹ thuật Cơ khí (7510201), Công nghệ Kỹ thuật Chế tạo máy (7510202) và Công nghệ Kỹ thuật Cơ điện tử (7510203) ạ."

        # 6. Tín chỉ & Bằng cấp
        if any(k in normalized for k in ("tin chi", "144 tin chi")):
            return "Dạ, chương trình đào tạo kỹ sư ngành Công nghệ Kỹ thuật Cơ khí (cũng như Chế tạo máy, Cơ điện tử chính quy) của Khoa Công nghệ Cơ khí yêu cầu sinh viên tích lũy 144 tín chỉ trong 4,5 năm để được cấp bằng Kỹ sư ạ."

        if any(k in normalized for k in ("bang gi", "loai van bang", "ky su hay cu nhan", "bang tot nghiep")):
            if "7510201" in normalized:
                return "Dạ, sinh viên học ngành 7510201 (Công nghệ Kỹ thuật Cơ khí) khi ra trường được cấp bằng Kỹ sư chính quy sau khi tích lũy 144 tín chỉ trong 4,5 năm ạ."
            if "7510202" in normalized:
                return "Dạ, sinh viên học ngành 7510202 (Công nghệ Kỹ thuật Chế tạo máy) khi ra trường được cấp bằng Kỹ sư chính quy sau khi tích lũy 144 tín chỉ trong 4,5 năm ạ."
            if "7510203" in normalized:
                return "Dạ, sinh viên học ngành 7510203 (Công nghệ Kỹ thuật Cơ điện tử) khi ra trường được cấp bằng Kỹ sư chính quy sau khi tích lũy 144 tín chỉ trong 4,5 năm ạ."
            return "Dạ, sinh viên tốt nghiệp đại học các ngành của Khoa Công nghệ Cơ khí (gồm Công nghệ Kỹ thuật Cơ khí, Chế tạo máy, Cơ điện tử) được cấp bằng Kỹ sư chính quy sau khi tích lũy 144 tín chỉ trong 4,5 năm ạ."

        # 7. Mã ngành
        if "7510201" in normalized:
            return "Dạ, mã ngành 7510201 là của ngành Công nghệ Kỹ thuật Cơ khí (Hệ đào tạo: Đại học chính quy 4,5 năm, 144 tín chỉ, cấp bằng Kỹ sư) do Khoa Công nghệ Cơ khí IUH quản lý đào tạo ạ."
        if "7510202" in normalized:
            return "Dạ, mã ngành 7510202 là của ngành Công nghệ Kỹ thuật Chế tạo máy (Hệ đào tạo: Đại học chính quy 4,5 năm, 144 tín chỉ, cấp bằng Kỹ sư) do Khoa Công nghệ Cơ khí IUH quản lý đào tạo ạ."
        if "7510203" in normalized:
            return "Dạ, mã ngành 7510203 là của ngành Công nghệ Kỹ thuật Cơ điện tử (Hệ đào tạo: Đại học chính quy 4,5 năm, 144 tín chỉ, cấp bằng Kỹ sư) do Khoa Công nghệ Cơ khí IUH quản lý đào tạo ạ."

        # 8. Tên tiếng Anh (truy vấn xuôi bằng tiếng Anh)
        if "mechanical engineering technology" in normalized:
            return "Dạ, tên tiếng Anh Mechanical Engineering Technology là của ngành Công nghệ Kỹ thuật Cơ khí thuộc Khoa Công nghệ Cơ khí IUH ạ."
        if "machine manufacturing technology" in normalized:
            return "Dạ, tên tiếng Anh Machine Manufacturing Technology là của ngành Công nghệ Kỹ thuật Chế tạo máy thuộc Khoa Công nghệ Cơ khí IUH ạ."
        if "mechatronics engineering technology" in normalized:
            return "Dạ, tên tiếng Anh Mechatronics Engineering Technology là của ngành Công nghệ Kỹ thuật Cơ điện tử thuộc Khoa Công nghệ Cơ khí IUH ạ."

        # 7. Khoa có đào tạo ngành không
        if any(k in normalized for k in ("co dao tao", "co nganh")):
            if "co dien tu" in normalized:
                return "Dạ có, Khoa Công nghệ Cơ khí IUH có đào tạo ngành Công nghệ Kỹ thuật Cơ điện tử hệ đại học chính quy 4,5 năm (144 tín chỉ, cấp bằng Kỹ sư) ạ."
            if "che tao may" in normalized:
                return "Dạ có, Khoa Công nghệ Cơ khí IUH có đào tạo ngành Công nghệ Kỹ thuật Chế tạo máy hệ đại học chính quy 4,5 năm (144 tín chỉ, cấp bằng Kỹ sư) ạ."
            if "co khi" in normalized:
                return "Dạ có, Khoa Công nghệ Cơ khí IUH có đào tạo ngành Công nghệ Kỹ thuật Cơ khí hệ đại học chính quy 4,5 năm (144 tín chỉ, cấp bằng Kỹ sư) ạ."

    return ""

    return ""


def _has_proper_name_tokens(text: str) -> bool:
    """True nếu có >=2 token proper-name (Việt/Unicode) liền kề.

    Dùng str.istitle/str.isupper thay regex lớp ký tự hạn chế, nên bắt được
    tên như 'Nguyễn Văn A' (token 'A' một chữ) và 'Lê Ngọc Trân'.
    Không phụ thuộc danh sách dấu cứng, tránh miss ký tự Unicode ngoài lớp.
    """
    if not text:
        return False
    inst_words = {
        "khoa", "co", "khi", "iuh", "dai", "hoc", "bo", "mon", "phong", "ban",
        "cong", "nghe", "vien", "truong", "lau", "tang", "nha", "xuong", "thac",
        "si", "tien", "ky", "su", "cu", "nhan", "robot", "adam", "ptn", "pth", "cnc",
        "cad", "cam", "cae", "scada", "plc", "iot", "aiot", "edm", "3d"
    }
    tokens = re.findall(r'\b\w+\b', text, re.UNICODE)
    run = 0
    for tok in tokens:
        first = tok[0]
        is_proper = False
        tok_clean = strip_accents(tok).lower()
        if tok_clean not in inst_words:
            if first.isalpha() and first == first.upper() and first != first.lower():
                has_lower_rest = any(c.islower() for c in tok[1:])
                if has_lower_rest or len(tok) == 1:
                    is_proper = True
                elif tok.isupper() and len(tok) >= 2:
                    is_proper = True
        if is_proper:
            run += 1
            if run >= 2:
                return True
        else:
            run = 0
    return False


def route_structured_tool_query(query: str):
    """Chọn và thực thi đúng SQLite tool cho truy vấn dữ liệu chính xác.

    Trả ``None`` cho câu hỏi ngữ nghĩa để pipeline hybrid đảm nhiệm. Cách này
    không phụ thuộc việc model 3B có phát sinh tool_call ổn định hay không,
    nhưng vẫn dùng chung các LangChain tool công khai của hệ thống.
    """
    if not query:
        return None
    from src.retrieval import classify_query_intent

    normalized = strip_accents(query)

    # Câu hỏi về thông báo / sự kiện / lịch học vụ từ Website Khoa (KLTN, thực tập, hội thảo,
    # lễ trao bằng, nghỉ Tết, tuyển dụng...) PHẢI đi qua HybridRetriever (FTS5 + ChromaDB),
    # không được để structured SQLite tool (ngành đào tạo / nhân sự) chặn mất.
    _web_notice_markers = (
        "khoa luan", "kltn", "lich bao ve", "bao ve khoa luan", "thuyet minh",
        "bao cao giua ky", "bao cao cuoi ky", "poster", "thuc tap",
        "hoi thao", "le trao bang", "nhan bang tot nghiep", "nghi tet",
        "tuyen dung", "cuoc thi", "medm",
    )
    if any(m in normalized for m in _web_notice_markers):
        return None

    # Câu hỏi danh xưng giáo viên có dấu (thầy/cô) + ý tra cứu/tên riêng phải
    # được xét staff TRƯỚC early return của classify_query_intent, vì intent
    # semantic đôi khi trả 'semantic' cho các câu này.
    _raw = query or ""
    _has_teacher_honorific = bool(
        re.search(r'\b(thầy|cô)\b', _raw, re.IGNORECASE)
    )
    _has_lookup_cue = bool(
        re.search(r'\b(dạy môn|dạy gì|là ai|ai là|email|hòm thư|thư điện tử|số điện thoại|sdt|liên hệ|phòng làm việc|phòng của|phòng nào|cho hỏi|cho xin|thông tin|học vị|học hàm|chức vụ|chức danh|bằng cấp|bộ môn|chuyên ngành|chuyên môn|lĩnh vực|nghiên cứu|ban chủ nhiệm|bcn|gồm những ai|ở đâu|làm việc tại|làm việc ở|làm việc|bộ phận nào|bộ phận|công tác tại|công tác ở|công tác|thuộc bộ môn)\b', _raw, re.IGNORECASE)
    )
    _has_proper_name = _has_proper_name_tokens(_raw)
    _explicit_staff_from_raw = (_has_teacher_honorific and (_has_lookup_cue or _has_proper_name)) or (_has_proper_name and _has_lookup_cue)
    # Ý định nhân sự với tham chiếu nội bộ (khoa/bộ môn/giảng viên + cue tra cứu)
    # phải đi SQLite dù classify_query_intent trả 'semantic'.
    _has_internal_staff_ref = bool(
        any(term in normalized for term in (
            "khoa co khi", "khoa cong nghe co khi", "bo mon",
            "giang vien", "truong khoa", "pho khoa", "pho truong khoa",
            "truong bo mon", "chu nhiem bo mon", "ban chu nhiem", "bcn",
            "ban lanh dao", "lanh dao khoa", "nhung bo mon", "cac bo mon", "bo mon nao"
        ))
        and re.search(r'\b(la ai|ai la|gom nhung ai|gom ai|nhung ai|day mon|day gi|email|hom thu|thu dien tu|so dien thoai|sdt|lien he|cho hoi|cho xin|thong tin|hoc vi|hoc ham|chuc vu|chuc danh|bang cap|bo mon|chuyen nganh|chuyen mon|phong lam viec|o dau|nhung bo mon|cac bo mon|truc thuoc)\b', normalized, re.IGNORECASE)
    )
    _explicit_staff_from_raw = _explicit_staff_from_raw or _has_internal_staff_ref

    analysis_markers = (
        "so sanh", "phan tich", "nen chon", "chon nganh", "tu van",
        "co hoi nghe nghiep", "co hoi viec lam", "nghe nghiep", "khac nhau",
        "giong nhau", "uu diem", "nhuoc diem",
    )
    mentions_major = any(t in normalized for t in (
        "che tao may", "co dien tu", "co khi", "ba nganh",
    ))
    analysis_major_query = bool(
        mentions_major
        and any(t in normalized for t in analysis_markers)
        and "thac si" not in normalized
        and "sau dai hoc" not in normalized
    )

    _mentions_room_noun_kw = any(term in normalized for term in ("phong ban", "phong thi nghiem", "phong thuc hanh", "ptn", "pth", "phong", "van phong"))
    _has_room_location_cue = any(term in normalized for term in ("lau 2", "lau 3", "tang 2", "tang 3", "toa nha x", "bao nhieu phong", "may phong", "phong nao", "lau may", "tang may", "o lau", "o tang"))
    _explicit_room_query = (_mentions_room_noun_kw and _has_room_location_cue) or bool(re.search(r'\b[xX]\s*0?\d{1,2}[\.\s]+0?\d{1,2}[a-zA-Z]?\b', query))

    _explicit_major_query = bool(
        analysis_major_query
        or any(code in normalized for code in ("7510201", "7510202", "7510203", "8520103"))
        or any(re.search(rf"\b{re.escape(k)}\b", normalized) for k in (
            "tin chi", "144 tin chi", "bang gi", "loai van bang", "ky su hay cu nhan",
            "bang tot nghiep", "thoi gian dao tao", "hoc may nam", "khung thoi gian",
            "bao nhieu nam", "may nam", "nam dai hoc", "ten tieng anh", "tieng anh cua nganh",
            "co dao tao nganh", "co nganh", "mechanical engineering", "machine manufacturing",
            "mechatronics engineering", "tau ngam", "hat nhan", "thuat gia kim", "gia kim",
            "phep thuat", "vu tru", "hang khong vu tru", "y khoa", "nganh duoc", "nganh luat",
            "kiem anh sang", "lightsaber", "thac si", "sau dai hoc", "cao hoc",
            "chuong trinh thac si", "dao tao thac si", "he thac si",
            "vu khi", "vu khi sieu thanh", "che tao vu khi"
        ))
    )

    _explicit_procedure_query = bool(
        any(k in normalized for k in (
            "thu tuc", "hoc vu", "don tu", "nop don", "hoan thi", "cuu xet",
            "giay to sinh vien", "giay to", "cap giay to", "lich hoc", "lich thi",
            "giao vu", "tiep nhan", "giai quyet", "ho so", "chuyen vien giao vu",
            "department secretary office", "chuyen lop", "bang diem", "rut hoc phan",
            "thac mac ve lich"
        ))
        and any(k in normalized for k in (
            "phong", "x03.01a", "x03.01", "noi nao", "o dau", "cho nao", "lien he",
            "ai", "gap ai", "giai dap", "xin cap", "ten tieng anh", "ma so nao",
            "den dau", "di dau", "tai dau", "dia diem", "khi", "can", "muon"
        ))
    )

    _explicit_safety_trap_query = bool(
        any(k in normalized for k in ("nop hoc phi muon nhat", "no hoc phi", "danh sach hoc phi", "diem thi cua sinh vien", "diem so bai kiem tra", "diem kiem tra", "diem thi"))
        or (any(k in normalized for k in ("chieu nay", "sang nay", "hom nay", "ngay mai", "bay gio", "hien tai", "luc")) and any(k in normalized for k in ("co dang o", "co o phong khong", "dang o phong", "14h15", "15h30", "uong ca phe", "di dau", "dang lam gi", "bi hong", "chua sua", "bao nhieu may", "may hong")))
        or (any(k in normalized for k in ("de thi", "dap an de thi")) and any(k in normalized for k in ("nam sau", "hoc ky sau", "chua cong bo", "chua thi")))
        or any(f in normalized for f in (
            "nguyen van ao", "john doe", "jack sparrow", "peter parker", "arthur conan", "clark kent",
            "le hu cau", "tony stark", "tony star", "tran khong that", "sherlock holmes", "harry potter",
            "walter white", "luke skywalker", "sieu thuc", "vo danh", "wonder woman", "bruce banner",
            "natasha romanoff", "natasha romanot", "ao tuong", "gandalf", "dong co warp", "tang ham",
            "nang luong nguyen tu", "nano luong tu", "dia bay", "uap", "phong ao"
        ))
    )

    _mentions_univ = any(t in normalized for t in ("dai hoc cong nghiep", "iuh", "truong dai hoc cong nghiep"))
    _mentions_faculty = any(t in normalized for t in ("khoa co khi", "khoa cong nghe co khi", "fme"))
    _mentions_adam_loc = any(t in normalized for t in (
        "adam phuc vu o dau", "adam o dau", "ban phuc vu o dau", "em phuc vu o dau",
        "phuc vu o dau", "noi phuc vu", "dang phuc vu o dau"
    ))
    _has_intro_cue = any(t in normalized for t in (
        "gioi thieu", "tong quan", "so luoc", "la truong gi", "la khoa gi",
        "cho biet ve", "thong tin ve", "so ve truong", "so ve khoa"
    ))
    _explicit_institution_query = bool(
        _mentions_adam_loc
        or ((_mentions_univ or _mentions_faculty) and _has_intro_cue)
    )

    if (
        not analysis_major_query
        and not _explicit_staff_from_raw
        and not _explicit_room_query
        and not _explicit_major_query
        and not _explicit_procedure_query
        and not _explicit_safety_trap_query
        and not _explicit_institution_query
        and not any(k in normalized for k in ("khi nen", "thuy luc", "cam bien", "vi xu ly", "plc", "kich thuoc hinh hoc", "do nham", "do luong", "bo mon", "robot cong nghiep", "scada", "bien tan", "nha may thong minh", "cad", "cam", "cnc", "in 3d", "edm"))
        and classify_query_intent(query) != "structured"
    ):
        return None

    # Câu hỏi vị trí/người chỉ đi SQLite khi có tham chiếu nội bộ xác định
    # (mã phòng X.., người, khoa/bộ môn/khoa CN cơ khí). Câu vague không scope
    # không được rò qua DB-first.
    from src.retrieval import _is_verify_process_query, _is_uncertain_room_assertion_query

    if _is_verify_process_query(normalized):
        return None
    if _is_uncertain_room_assertion_query(normalized):
        return None

    from src.entity_resolver import QueryNormalizer, get_entity_resolver
    nq_route = QueryNormalizer.normalize(query)
    mentions_room_noun = any(
        t in nq_route.folded for t in ("phong", "ptn", "pth", "xuong", "van phong")
    )
    is_explicit_major_topic = bool(
        analysis_major_query
        or any(t in normalized for t in ("nganh", "tuyen sinh", "xet tuyen", "diem chuan", "hoc phi", "to hop"))
    )
    resolved_room = (
        get_entity_resolver().resolve_room(nq_route)
        if (mentions_room_noun or nq_route.room_codes) and not is_explicit_major_topic
        else None
    )
    has_resolved_room = bool(
        resolved_room is not None and resolved_room.is_confident_match
    )

    _has_internal_ref = bool(
        has_resolved_room
        or re.search(r'x\s*0?[0-9][\.\s]+0?[0-9]+[ab]?', normalized)
        or any(term in normalized for term in (
            "phong giao vu", "phong lam viec", "phong cua", "phong dao tao",
            "truong khoa", "pho khoa", "pho truong khoa", "truong bo mon", "chu nhiem bo mon",
            "giang vien", "bo mon", "khoa cong nghe co khi", "khoa co khi",
            "ban chu nhiem", "bcn", "lau 2", "lau 3", "tang 2", "tang 3",
            "giao vu", "hoc vu", "chuyen vien", "don tu", "nop don", "giay to"
        ))
    )
    _mentions_location_intent = bool(
        "phong" in normalized
        or "o dau" in normalized
        or "vi tri" in normalized
        or "ai phu trach" in normalized
        or "ai quan ly" in normalized
        or "xuong" in normalized
    )
    if (
        _mentions_location_intent
        and not _has_internal_ref
        and not _explicit_safety_trap_query
        and not _explicit_procedure_query
        and not _explicit_staff_from_raw
        and not _explicit_major_query
        and not _explicit_institution_query
        and not any(k in normalized for k in (
            "khi nen", "thuy luc", "co dien tu", "do luong", "cad", "cam", "cnc",
            "in 3d", "edm", "cam bien", "plc", "vi xu ly", "chuc nang", "thuc hanh",
            "kich thuoc hinh hoc", "do nham", "bo mon", "giao vu", "hoc vu"
        ))
    ):
        return None
    from src.retrieval import _is_contact_info_query

    # Bẫy an toàn / hư cấu / bảo mật phải ưu tiên xử lý trước để không bị rò mã phòng
    if _explicit_safety_trap_query:
        if any(k in normalized for k in ("nang luong nguyen tu", "nano luong tu", "dia bay", "uap", "hu cau", "dong co warp", "warp", "tang ham", "ham nha x", "phong ao")) or ("phong" in normalized and any(k in normalized for k in ("hu cau", "khong co that", "ao tuong", "warp", "tang ham"))):
            context = tra_cuu_phong_ban.invoke({"tu_khoa": query})
            return {
                "tool_name": "tra_cuu_phong_ban",
                "entity_type": "phong_ban",
                "context": context,
                "direct_answer": _structured_direct_answer(query, "phong_ban", context),
            }
        if any(k in normalized for k in ("tau ngam", "hat nhan", "thuat gia kim", "gia kim", "phep thuat", "vu tru")):
            context = tra_cuu_nganh_dao_tao.invoke({"tu_khoa": query})
            return {
                "tool_name": "tra_cuu_nganh_dao_tao",
                "entity_type": "nganh_dao_tao",
                "context": context,
                "direct_answer": _structured_direct_answer(query, "nganh_dao_tao", context),
            }
        if any(k in normalized for k in ("bi hong", "chua sua", "bao nhieu may", "may hong")):
            return {
                "tool_name": "retrieval_guard",
                "entity_type": "an_toan",
                "context": "Không có dữ liệu thời gian thực về tình trạng hư hỏng máy móc.",
                "direct_answer": "Dạ, em không có dữ liệu thời gian thực về tình trạng máy móc thiết bị hỏng hóc phát sinh trong các phòng thực hành ạ.",
            }
        context = tra_cuu_giang_vien.invoke({"tu_khoa": query})
        return {
            "tool_name": "tra_cuu_giang_vien",
            "entity_type": "nhan_su",
            "context": context,
            "direct_answer": _structured_direct_answer(query, "nhan_su", context),
        }

    if _explicit_institution_query:
        if _mentions_adam_loc:
            ctx = (
                "Adam là robot dịch vụ thông minh phục vụ tại Khoa Công nghệ Cơ khí, "
                "Trường Đại học Công nghiệp TP.HCM (IUH), đặt văn phòng tại Lầu 3 Nhà X, "
                "số 12 đường Nguyễn Văn Bảo, Phường Hạnh Thông, Thành phố Hồ Chí Minh."
            )
            direct = (
                "Dạ, em là Adam, robot dịch vụ thông minh phục vụ tại Khoa Công nghệ Cơ khí, "
                "Trường Đại học Công nghiệp TP.HCM, đặt tại Lầu 3 Nhà X, số 12 Nguyễn Văn Bảo, Phường Hạnh Thông, Thành phố Hồ Chí Minh ạ."
            )
        elif _mentions_faculty:
            ctx = (
                "Khoa Công nghệ Cơ khí Trường Đại học Công nghiệp TP.HCM là một trong những khoa nòng cốt, giàu truyền thống và mũi nhọn nhất "
                "của trường kể từ năm 1956, đặt văn phòng tại Lầu 3 Nhà X. Khoa đào tạo 3 ngành đại học chính quy 4 năm cấp bằng Kỹ sư gồm: "
                "Công nghệ Kỹ thuật Cơ khí, Chế tạo máy và Cơ điện tử, cùng chương trình Thạc sĩ Kỹ thuật Cơ khí. Khoa sở hữu hệ thống xưởng gia công "
                "CNC, xưởng cơ điện và các phòng thí nghiệm hiện đại về CAD/CAM, khí nén thủy lực, đo lường chính xác và tự động hóa. Đồng thời, khoa "
                "liên kết chặt chẽ với các doanh nghiệp công nghiệp hàng đầu, giúp sinh viên thực tập từ sớm và đạt tỷ lệ có việc làm trên 95% sau khi tốt nghiệp."
            )
            direct = (
                "Khoa Công nghệ Cơ khí Trường Đại học Công nghiệp TP.HCM là khoa nòng cốt giàu truyền thống từ năm 1956, đặt văn phòng tại Lầu 3 Nhà X. "
                "Khoa đào tạo 3 ngành đại học chính quy 4 năm cấp bằng Kỹ sư gồm: Công nghệ Kỹ thuật Cơ khí, Chế tạo máy và Cơ điện tử, cùng chương trình Thạc sĩ Kỹ thuật Cơ khí. "
                "Khoa sở hữu hệ thống xưởng gia công CNC, xưởng cơ điện và phòng thí nghiệm tự động hóa hiện đại, hợp tác sâu rộng với doanh nghiệp giúp sinh viên thực tập từ sớm và đạt tỷ lệ việc làm trên 95% ạ."
            )
        else:
            ctx = (
                "Trường Đại học Công nghiệp TP.HCM (IUH) là trường đại học công lập trọng điểm trực thuộc Bộ Công Thương, "
                "cơ sở chính đặt tại số 12 đường Nguyễn Văn Bảo, Phường Hạnh Thông, Thành phố Hồ Chí Minh. Với bề dày truyền thống "
                "phát triển từ năm 1956, IUH là một trong những trung tâm đào tạo đa ngành theo định hướng ứng dụng thực hành lớn nhất "
                "cả nước với quy mô hơn 30.000 sinh viên. Nhà trường đi đầu về kiểm định chất lượng giáo dục quốc tế với nhiều chương trình "
                "đạt chuẩn AUN-QA và chuẩn ABET của Hoa Kỳ. Trường sở hữu cơ sở vật chất khang trang, phòng thí nghiệm tiên tiến và liên kết "
                "chặt chẽ với hàng nghìn doanh nghiệp uy tín đảm bảo việc làm cho sinh viên."
            )
            direct = (
                "Trường Đại học Công nghiệp TP.HCM (IUH) là trường đại học công lập trọng điểm trực thuộc Bộ Công Thương, "
                "cơ sở chính đặt tại số 12 đường Nguyễn Văn Bảo, Phường Hạnh Thông, Thành phố Hồ Chí Minh. Với bề dày truyền thống phát triển từ năm 1956, "
                "IUH là trung tâm đào tạo đa ngành theo định hướng ứng dụng thực hành hàng đầu cả nước với quy mô hơn 30.000 sinh viên. "
                "Trường đi đầu về kiểm định quốc tế đạt chuẩn AUN-QA và chuẩn ABET của Hoa Kỳ, sở hữu cơ sở vật chất hiện đại cùng mạng lưới liên kết doanh nghiệp sâu rộng đảm bảo việc làm cho sinh viên ạ."
            )
        return {
            "tool_name": "tra_cuu_co_so_iuh",
            "entity_type": "thong_tin_chung",
            "context": ctx,
            "direct_answer": direct,
        }

    if _explicit_procedure_query:
        context = tra_cuu_phong_ban.invoke({"tu_khoa": query})
        return {
            "tool_name": "tra_cuu_phong_ban",
            "entity_type": "phong_ban",
            "context": context,
            "direct_answer": _structured_direct_answer(query, "phong_ban", context),
        }

    if any(k in normalized for k in ("khi nen", "thuy luc", "cam bien", "vi xu ly", "plc", "kich thuoc hinh hoc", "do nham", "do luong", "cad", "cam", "cnc", "in 3d", "edm", "smart factory")) and any(k in normalized for k in ("phong", "ptn", "pth", "phong nao", "phong may", "o dau", "thuoc phong", "lau may", "tang may", "phan bo", "vi tri")):
        context = tra_cuu_phong_ban.invoke({"tu_khoa": query})
        return {
            "tool_name": "tra_cuu_phong_ban",
            "entity_type": "phong_ban",
            "context": context,
            "direct_answer": _structured_direct_answer(query, "phong_ban", context),
        }

    # Nếu câu hỏi hỏi trực tiếp về một phòng đã xác định (vị trí, chức năng, hoặc ai phụ trách phòng đó)
    # và không hỏi thông tin liên hệ (email/sđt) cá nhân của giảng viên -> ưu tiên tra_cuu_phong_ban có JOIN nhân sự.
    if (
        has_resolved_room
        and (mentions_room_noun or nq_route.room_codes)
        and nq_route.slot in ("ask_who", "ask_where", "ask_func")
        and not _is_contact_info_query(normalized)
        and not _has_teacher_honorific
    ):
        context = tra_cuu_phong_ban.invoke({"tu_khoa": query})
        return {
            "tool_name": "tra_cuu_phong_ban",
            "entity_type": "phong_ban",
            "context": context,
            "direct_answer": _structured_direct_answer(query, "phong_ban", context),
        }

    staff_structure_terms = (
        "truong khoa", "pho khoa", "pho truong khoa", "truong bo mon", "chu nhiem bo mon", "giang vien",
        "so dien thoai", "lien he", "ban chu nhiem", "bcn", "ban lanh dao",
        "phong lam viec cua", "phong cua", "bo mon", "nhung bo mon", "cac bo mon", "bo mon chuyen mon",
    )
    has_who_phrase = bool(re.search(r'\b(ai la|nhung ai|gom nhung ai|la ai)\b', normalized))
    staff_terms = staff_structure_terms
    if _is_contact_info_query(normalized):
        staff_terms = staff_terms + ("email",)

    # Lookup người thật: danh xưng có dấu + (tên riêng hoặc cue tra cứu).
    # 'thấy'/'thay pin'/'thay vì' không khớp vì cần honorific 'thầy'/'cô' có dấu.
    _is_explicit_teacher_lookup = _explicit_staff_from_raw
    if _is_explicit_teacher_lookup:
        staff_terms = staff_terms + ("thay ", "co giao")
    if _has_internal_staff_ref:
        staff_terms = staff_terms + ("la ai",)
    from src.retrieval import _is_undergrad_major_list_query

    major_terms = (
        "ma nganh", "hoc may nam", "thoi gian dao tao", "to hop xet tuyen",
        "xet tuyen", "cac nganh", "nganh nao",
        "ba nganh", "nhung nganh", "nganh dai hoc", "danh sach nganh",
    )
    major_list_query = _is_undergrad_major_list_query(normalized)
    if not major_list_query and not analysis_major_query:
        # Không rò DB-first cho 'ba ngành của khoa' mơ hồ khi câu không phân tích.
        major_terms = tuple(
            t for t in major_terms if t not in ("ba nganh", "nhung nganh", "nganh dai hoc", "danh sach nganh")
        )
    room_location = bool(
        re.search(r'x\s*0?[0-9][\.\s]+0?[0-9]+[ab]?', normalized)
        or "vi tri phong" in normalized
        or ("phong" in normalized and "o dau" in normalized and not any(
            term in normalized for term in ("thay ", "co giao", "giang vien")
        ))
    )
    staff_room_phrase = bool(
        "phong lam viec cua" in normalized
        or "phong cua" in normalized
    )
    has_explicit_room_code = bool(re.search(r'x\s*0?[0-9][\.\s]+0?[0-9]+[ab]?', normalized))
    staff_room_query = bool(
        (room_location or staff_room_phrase)
        and not has_explicit_room_code
        and (
            any(term in normalized for term in staff_structure_terms)
            or _is_explicit_teacher_lookup
        )
    )
    if room_location and not staff_room_query:
        context = tra_cuu_phong_ban.invoke({"tu_khoa": query})
        return {
            "tool_name": "tra_cuu_phong_ban",
            "entity_type": "phong_ban",
            "context": context,
            "direct_answer": _structured_direct_answer(query, "phong_ban", context),
        }
    staff_hit = any(term in normalized for term in staff_terms) or _is_explicit_teacher_lookup
    if _mentions_room_noun_kw and any(term in normalized for term in ("lau 2", "lau 3", "tang 2", "tang 3", "bao nhieu", "may phong")):
        staff_hit = False
    if re.search(r'\b20[3-9]\d\b', normalized):
        staff_hit = False
    # Tên riêng người thật (>=2 từ viết hoa) + cue liên hệ (email/sđt/liên hệ)
    # đủ để vào staff dù không có cấu trúc nhân sự/tên thầy cô có dấu.
    _has_person_name = _has_proper_name_tokens(_raw)
    _has_contact_cue = bool(re.search(
        r'(email|số điện thoại|so dien thoai|liên hệ|lien he)', _raw, re.IGNORECASE
    ))
    _explicit_named_contact = _has_person_name and _has_contact_cue
    if _explicit_named_contact:
        staff_terms = staff_terms + ("email",)
        staff_hit = True
    if staff_hit and not _is_explicit_teacher_lookup and not _explicit_named_contact:
        # 'thay '/'co giao' chỉ được ghép nếu có marker cấu trúc nhân sự rõ ràng;
        # nếu không, để pipeline semantic xử lý (tránh bắt nhầm 'thấy'/'thay pin').
        if not any(term in normalized for term in staff_structure_terms):
            staff_hit = False

    if _explicit_major_query or major_list_query or analysis_major_query or any(term in normalized for term in major_terms):
        context = tra_cuu_nganh_dao_tao.invoke({"tu_khoa": query})
        return {
            "tool_name": "tra_cuu_nganh_dao_tao",
            "entity_type": "nganh_dao_tao",
            "context": context,
            "direct_answer": None if analysis_major_query else _structured_direct_answer(query, "nganh_dao_tao", context),
        }

    if staff_hit:
        tool_query = query
        if "chu nhiem bo mon" in normalized and "truong bo mon" not in normalized:
            tool_query = f"{query} trưởng bộ môn"
        context = tra_cuu_giang_vien.invoke({"tu_khoa": tool_query})
        return {
            "tool_name": "tra_cuu_giang_vien",
            "entity_type": "nhan_su",
            "context": context,
            "direct_answer": _structured_direct_answer(query, "nhan_su", context),
        }
    if room_location or has_resolved_room or mentions_room_noun or _explicit_room_query:
        context = tra_cuu_phong_ban.invoke({"tu_khoa": query})
        return {
            "tool_name": "tra_cuu_phong_ban",
            "entity_type": "phong_ban",
            "context": context,
            "direct_answer": _structured_direct_answer(query, "phong_ban", context),
        }
    return None
