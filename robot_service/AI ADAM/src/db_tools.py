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
    from src.entity_resolver import ENTITY_STOP_WORDS, QueryNormalizer, get_entity_resolver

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

    norm_query = QueryNormalizer.fold_text(raw_query)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM phong_ban WHERE review_status='APPROVED' AND is_verified=1")
    all_rooms = [dict(r) for r in cursor.fetchall()]
    conn.close()

    phrases = [
        "tu dong hoa", "co dien tu", "khi nen", "thuy luc", "nha may thong minh",
        "smart factory", "cad/cam", "cad cam", "cae", "cnc 1", "cnc 2", "cnc",
        "do luong", "in 3d", "in 3 d", "edm", "giao vu", "truong khoa", "pho khoa",
        "thiet ke may", "truong bo mon"
    ]

    scored = []
    stop_words = set(ENTITY_STOP_WORDS) | {"phong", "khoa", "biet", "dau", "cho", "hoi", "tim", "ptn", "pth", "o", "la", "gi"}
    query_words = [w for w in re.findall(r'[a-z0-9]+', norm_query) if (len(w) >= 2 or w.isdigit()) and w not in stop_words]

    for r in all_rooms:
        score = 0
        r_ma = r["ma_phong"]
        # Match strictly on identity fields first; never let 'ai' or 'minh' match free-text description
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

    if not scored:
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

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM nhan_su WHERE review_status='APPROVED' AND is_verified=1")
    all_staff = cursor.fetchall()
    conn.close()

    scored = []
    stop_words = {"thay", "co", "ai", "la", "cho", "hoi", "khoa", "thong", "tin", "ong", "ba", "ve", "cua"}
    query_words = [w for w in re.findall(r'[a-z0-9]+', norm_query) if len(w) >= 2 and w not in stop_words]

    special_roles = [
        ("truong khoa", "Trưởng Khoa"),
        ("pho khoa", "Phó Trưởng Khoa"),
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
        ("nguyen khoa trieu", "Nguyễn Khoa Triều"),
        ("le ngoc tran", "Lê Ngọc Trân"),
        ("ao hung linh", "Ao Hùng Linh"),
        ("nguyen trung dung", "Nguyễn Trung Dũng"),
        ("ngo van cuong", "Ngô Văn Cường"),
        ("my dung", "Nguyễn Thị Mỹ Dung"),
        ("pham thi nhe", "Phạm Thị Nhẹ")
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

        # 1. Trùng khớp tên đầy đủ hoặc tên riêng
        if norm_name in norm_query:
            score += 50
            exact_name_match = True

        # 2. Trùng vai trò hoặc chức danh cụ thể
        for key, val in special_roles:
            if key in norm_query:
                role_norm = strip_accents(s['chuc_vu'] or "")
                if key == "truong khoa":
                    role_match = role_norm == "truong khoa"
                elif key == "pho khoa":
                    role_match = role_norm == "pho truong khoa"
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
    if exact_matches:
        selected = exact_matches[:1]
    elif "truong khoa" in norm_query and "pho" not in norm_query:
        selected = [entry for entry in scored if strip_accents(entry[1]["chuc_vu"] or "") == "truong khoa"][:1]
    elif "pho khoa" in norm_query or "pho truong khoa" in norm_query:
        selected = [entry for entry in scored if strip_accents(entry[1]["chuc_vu"] or "") == "pho truong khoa"][:2]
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

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM nganh_dao_tao WHERE review_status='APPROVED' AND is_verified=1")
    all_majors = cursor.fetchall()
    conn.close()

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
    normalized = strip_accents(query)
    first_block = (context or "").split("\n\n", 1)[0].strip()
    if not first_block or "không tìm thấy" in strip_accents(first_block):
        return ""

    if entity_type == "nhan_su":
        name = _field_from_tool_context(first_block, "Họ tên")
        role = _field_from_tool_context(first_block, "Chức vụ")
        if "email" in normalized:
            email = _field_from_tool_context(first_block, "Email")
            return f"Dạ, email của {name} là {email} ạ." if name and email else ""
        if "so dien thoai" in normalized or "dien thoai" in normalized:
            phone = _field_from_tool_context(first_block, "Số điện thoại")
            return f"Dạ, số điện thoại của {name} là {phone} ạ." if name and phone else ""
        if any(term in normalized for term in ("phong lam viec", "o dau", "o phong nao")):
            office = _field_from_tool_context(first_block, "Phòng làm việc")
            return f"Dạ, {name} làm việc tại {office} ạ." if name and office else ""
        if name and role:
            return f"Dạ, {name} là {role} ạ."

    if entity_type == "phong_ban":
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
        if any(k in normalized for k in ("ai phu trach", "ai quan ly", "nguoi phu trach", "do ai")) and heading and in_charge:
            return f"Dạ, {heading} ({location}) do {in_charge} phụ trách ạ."
        if heading and location:
            return f"Dạ, {heading} nằm tại {location} ạ."

    if entity_type == "nganh_dao_tao":
        if _is_undergrad_major_list_query(normalized):
            names = _extract_major_names_from_context(context)
            if names:
                joined = "; ".join(names)
                last_sep = joined.rfind("; ")
                if last_sep > 0:
                    joined = joined[:last_sep] + " và " + joined[last_sep + 2:]
                return (
                    "Dạ, Khoa Công nghệ Cơ khí IUH đào tạo "
                    f"các ngành đại học: {joined} ạ."
                )
            return ""
        heading = first_block.splitlines()[0]
        major_match = re.search(r"Ngành:\s*(.+?)\s*\(Tên tiếng Anh:", heading)
        code_match = re.search(r"Mã ngành:\s*([0-9]+)", heading)
        major_name = major_match.group(1).strip() if major_match else "ngành này"
        if "ma nganh" in normalized and code_match:
            return f"Dạ, mã ngành {major_name} là {code_match.group(1)} ạ."
        if "hoc may nam" in normalized or "thoi gian dao tao" in normalized:
            training = _field_from_tool_context(first_block, "Hệ đào tạo")
            return f"Dạ, {major_name} có thời gian đào tạo {training} ạ." if training else ""
        # Liệt kê ngành: chỉ trả khi câu là yêu cầu danh sách đại học,
        # và mỗi dòng context phải là ngành đại học chính quy (loại Thạc sĩ).
        if _is_undergrad_major_list_query(normalized):
            science_terms = (
                "thac si", "sau dai hoc", "cao hoc", "tien si",
                "thac sI", "thạc sĩ",
            )
            names = []
            for line in (context or "").splitlines():
                line = line.strip()
                if not line.startswith("Ngành:"):
                    continue
                m = re.search(r"Ngành:\s*(.+?)\s*\(Tên tiếng Anh:", line)
                if not m:
                    continue
                name = m.group(1).strip()
                he = _field_from_tool_context(
                    (context or "").split(line, 1)[1] if line else "", "Hệ đào tạo"
                )
                he_norm = strip_accents(he or "")
                if any(t in strip_accents(name) for t in science_terms):
                    continue
                if he_norm and any(t in he_norm for t in science_terms):
                    continue
                if he_norm and "dai hoc" not in he_norm and "chinh quy" not in he_norm:
                    continue
                if name and name not in names:
                    names.append(name)
            if names:
                joined = "; ".join(names)
                last_sep = joined.rfind("; ")
                if last_sep > 0:
                    joined = joined[:last_sep] + " và " + joined[last_sep + 2:]
                return f"Dạ, Khoa Công nghệ Cơ khí IUH đào tạo các ngành đại học: {joined} ạ."
    return ""


def _has_proper_name_tokens(text: str) -> bool:
    """True nếu có >=2 token proper-name (Việt/Unicode) liền kề.

    Dùng str.istitle/str.isupper thay regex lớp ký tự hạn chế, nên bắt được
    tên như 'Nguyễn Văn A' (token 'A' một chữ) và 'Lê Ngọc Trân'.
    Không phụ thuộc danh sách dấu cứng, tránh miss ký tự Unicode ngoài lớp.
    """
    if not text:
        return False
    tokens = re.findall(r'\b\w+\b', text, re.UNICODE)
    run = 0
    for tok in tokens:
        # Proper-name token: viết hoa đầu VÀ có chữ cái, hoặc ALL-CAPS >=1 ký tự.
        first = tok[0]
        is_proper = False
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

    # Câu hỏi danh xưng giáo viên có dấu (thầy/cô) + ý tra cứu/tên riêng phải
    # được xét staff TRƯỚC early return của classify_query_intent, vì intent
    # semantic đôi khi trả 'semantic' cho các câu này.
    _raw = query or ""
    _has_teacher_honorific = bool(
        re.search(r'\b(thầy|cô)\b', _raw, re.IGNORECASE)
    )
    _has_lookup_cue = bool(
        re.search(r'(dạy môn|dạy gì|là ai|email|số điện thoại|liên hệ|phòng làm việc|cho hỏi|cho xin|thông tin)', _raw, re.IGNORECASE)
        or re.search(r'\b[A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝĐ][a-zàáâãèéêìíòóôõùúýđ]+(\s+[A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝĐ][a-zàáâãèéêìíòóôõùúýđ]+)+', _raw)
    )
    _explicit_staff_from_raw = _has_teacher_honorific and _has_lookup_cue
    # Ý định nhân sự với tham chiếu nội bộ (khoa/bộ môn/giảng viên + cue tra cứu)
    # phải đi SQLite dù classify_query_intent trả 'semantic'.
    _has_internal_staff_ref = bool(
        any(term in normalized for term in (
            "khoa co khi", "khoa cong nghe co khi", "bo mon",
            "giang vien", "truong khoa", "pho khoa", "truong bo mon",
            "chu nhiem bo mon",
        ))
        and re.search(r'(la ai|dạy môn|dạy gì|email|số điện thoại|liên hệ|cho hỏi|cho xin|thông tin)', normalized, re.IGNORECASE)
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

    if not analysis_major_query and not _explicit_staff_from_raw and classify_query_intent(query) != "structured":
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
            "truong khoa", "pho khoa", "truong bo mon", "chu nhiem bo mon",
            "giang vien", "bo mon", "khoa cong nghe co khi", "khoa co khi",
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
    if _mentions_location_intent and not _has_internal_ref:
        # Phòng/ai đó không có entity cụ thể -> để pipeline hybrid/semantic,
        # không lấy phòng giáo vụ làm đáp án mặc định.
        return None
    from src.retrieval import _is_contact_info_query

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
        "truong khoa", "pho khoa", "truong bo mon", "chu nhiem bo mon", "giang vien",
        "so dien thoai", "lien he",
        "phong lam viec cua", "phong cua",
    )
    staff_terms = ("ai la",) + staff_structure_terms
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
    staff_room_query = bool(
        (room_location or staff_room_phrase)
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
    staff_hit = any(term in normalized for term in staff_terms)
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
    if major_list_query or analysis_major_query or any(term in normalized for term in major_terms):
        context = tra_cuu_nganh_dao_tao.invoke({"tu_khoa": query})
        # Câu phân tích/so sánh/tư vấn/chọn nghề: không trả direct_answer liệt kê,
        # chỉ cung cấp context verified để pipeline phân tích.
        return {
            "tool_name": "tra_cuu_nganh_dao_tao",
            "entity_type": "nganh_dao_tao",
            "context": context,
            "direct_answer": None if analysis_major_query else _structured_direct_answer(query, "nganh_dao_tao", context),
        }
    context = tra_cuu_phong_ban.invoke({"tu_khoa": query})
    return {
        "tool_name": "tra_cuu_phong_ban",
        "entity_type": "phong_ban",
        "context": context,
        "direct_answer": _structured_direct_answer(query, "phong_ban", context),
    }
