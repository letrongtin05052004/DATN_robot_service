"""
Khởi tạo và nạp dữ liệu vào Cơ sở dữ liệu SQLite cho Khoa Công nghệ Cơ khí - IUH
Database: AI ADAM/data/khoa_co_khi.db
"""

import os
import sys
import sqlite3
import pandas as pd

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

# Thêm đường dẫn thư mục gốc dự án vào sys.path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from src import config
from src.database_schema import ensure_schema

def init_db(db_path=config.SQLITE_DB_PATH, force_recreate=True):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    
    if force_recreate and os.path.exists(db_path):
        try:
            os.remove(db_path)
            print(f"[DB] Đã xóa CSDL cũ để tạo mới: {db_path}")
        except Exception as e:
            print(f"[DB Warning] Không thể xóa CSDL cũ: {e}")

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # 1. Bảng phòng ban (phong_ban)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS phong_ban (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ma_phong TEXT UNIQUE NOT NULL,
            ten_tieng_viet TEXT NOT NULL,
            ten_tieng_anh TEXT,
            toa_nha TEXT DEFAULT 'Nhà X',
            tang TEXT DEFAULT 'Lầu 3',
            chuc_nang TEXT,
            nguoi_phu_trach TEXT,
            aliases TEXT
        )
    """)

    # 2. Bảng nhân sự giảng viên (nhan_su)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS nhan_su (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ho_ten TEXT NOT NULL,
            hoc_ham_hoc_vi TEXT,
            chuc_vu TEXT NOT NULL,
            bo_mon TEXT,
            chuyen_nganh TEXT,
            so_dien_thoai TEXT,
            email TEXT,
            phong_lam_viec TEXT,
            mo_ta TEXT
        )
    """)

    # 3. Bảng ngành đào tạo (nganh_dao_tao)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS nganh_dao_tao (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ma_nganh TEXT NOT NULL,
            ten_tieng_viet TEXT NOT NULL,
            ten_tieng_anh TEXT,
            he_dao_tao TEXT DEFAULT 'Đại học chính quy',
            to_hop_xet_tuyen TEXT,
            thoi_gian_dao_tao TEXT DEFAULT '4 năm',
            mo_ta TEXT,
            co_hoi_viec_lam TEXT
        )
    """)

    conn.commit()
    print("[DB] Đã tạo thành công cấu trúc các bảng: phong_ban, nhan_su, nganh_dao_tao.")
    return conn

def populate_phong_ban(conn):
    cursor = conn.cursor()
    
    # Dữ liệu phòng ban tiêu chuẩn từ Danh_sach_phong (1).xlsx và thực tế Nhà X
    phong_ban_data = [
        {
            "ma_phong": "X03.01A",
            "ten_tieng_viet": "Văn phòng Giáo Vụ Khoa Cơ khí",
            "ten_tieng_anh": "Department Secretary Office",
            "toa_nha": "Nhà X",
            "tang": "Lầu 3",
            "chuc_nang": "Tiếp nhận và giải quyết các thủ tục học vụ, đơn từ, lịch học, lịch thi, cấp giấy tờ sinh viên khoa Cơ khí.",
            "nguoi_phu_trach": "Chuyên viên Giáo vụ Khoa",
            "aliases": "x3.1, x3.1a, x03.1, x03.01a, van phong khoa, giao vu khoa, phong giao vu, hoc vu"
        },
        {
            "ma_phong": "X03.01B",
            "ten_tieng_viet": "Phòng Trưởng Khoa Công nghệ Cơ khí",
            "ten_tieng_anh": "Dean Office",
            "toa_nha": "Nhà X",
            "tang": "Lầu 3",
            "chuc_nang": "Văn phòng làm việc và tiếp khách của Trưởng khoa Công nghệ Cơ khí.",
            "nguoi_phu_trach": "PGS.TS. Nguyễn Đức Nam (Trưởng khoa)",
            "aliases": "x3.1b, x03.1b, x3.2, truong khoa, phong truong khoa, thay nguyen duc nam, thay nam"
        },
        {
            "ma_phong": "X03.02A",
            "ten_tieng_viet": "Phòng Phó Trưởng Khoa Công nghệ Cơ khí",
            "ten_tieng_anh": "Vice Dean Office",
            "toa_nha": "Nhà X",
            "tang": "Lầu 3",
            "chuc_nang": "Văn phòng làm việc của Phó Trưởng khoa, phụ trách cơ sở vật chất, thí nghiệm và công tác sinh viên.",
            "nguoi_phu_trach": "TS. Dương Công Truyền (Phó Trưởng khoa)",
            "aliases": "x3.2a, x03.2a, x3.3, pho truong khoa, pho khoa, pho truong khoa a, pho khoa a, thay duong cong truyen, thay truyen"
        },
        {
            "ma_phong": "X03.02B",
            "ten_tieng_viet": "Phòng Phó Trưởng Khoa Công nghệ Cơ khí",
            "ten_tieng_anh": "Vice Dean Office",
            "toa_nha": "Nhà X",
            "tang": "Lầu 3",
            "chuc_nang": "Văn phòng làm việc của Phó Trưởng khoa, phụ trách nghiên cứu khoa học, đào tạo và hợp tác doanh nghiệp.",
            "nguoi_phu_trach": "TS. Nguyễn Viễn Quốc (Phó Trưởng khoa)",
            "aliases": "x3.2b, x03.2b, x3.4, pho truong khoa, pho khoa, pho truong khoa b, pho khoa b, thay nguyen vien quoc, thay quoc"
        },
        {
            "ma_phong": "X03.03",
            "ten_tieng_viet": "PTN. Cơ Điện Tử",
            "ten_tieng_anh": "Mechatronic Lab",
            "toa_nha": "Nhà X",
            "tang": "Lầu 3",
            "chuc_nang": "Thí nghiệm, thực hành các hệ thống cơ điện tử, cảm biến, hệ vi xử lý, PLC và cơ cấu chấp hành thông minh.",
            "nguoi_phu_trach": "Bộ môn Cơ điện tử",
            "aliases": "x3.3, x3.03, ptn co dien tu, phong co dien tu, thuc hanh co dien tu, mechatronic lab"
        },
        {
            "ma_phong": "X03.04",
            "ten_tieng_viet": "PTN. Tự Động Hóa",
            "ten_tieng_anh": "Automation Lab",
            "toa_nha": "Nhà X",
            "tang": "Lầu 3",
            "chuc_nang": "Thí nghiệm, thực hành hệ thống điều khiển tự động hóa, robot công nghiệp, biến tần, SCADA và mạng truyền thông công nghiệp.",
            "nguoi_phu_trach": "Bộ môn Cơ điện tử / Tự động hóa",
            "aliases": "x3.4, x3.04, ptn tu dong hoa, phong tu dong hoa, thuc hanh tu dong hoa, automation lab"
        },
        {
            "ma_phong": "X03.05",
            "ten_tieng_viet": "P. Khí Nén - Thủy Lực 1",
            "ten_tieng_anh": "Pneumatic - Hydraulic Lab 1",
            "toa_nha": "Nhà X",
            "tang": "Lầu 3",
            "chuc_nang": "Thực hành thiết kế và vận hành các mạch truyền động khí nén, điện khí nén, hệ thống thủy lực công nghiệp.",
            "nguoi_phu_trach": "Bộ môn Cơ sở thiết kế máy",
            "aliases": "x3.5, x3.05, p khi nen thuy luc 1, phong khi nen, phong thuy luc, pneumatic hydraulic lab"
        },
        {
            "ma_phong": "X03.06",
            "ten_tieng_viet": "Phòng Trưởng bộ môn Cơ điện tử",
            "ten_tieng_anh": "Head of Mechatronics Department Office",
            "toa_nha": "Nhà X",
            "tang": "Lầu 3",
            "chuc_nang": "Văn phòng làm việc và quản lý chuyên môn Bộ môn Cơ điện tử.",
            "nguoi_phu_trach": "Trưởng bộ môn Cơ điện tử",
            "aliases": "x3.6, x3.06, phong truong bo mon co dien tu, truong bo mon co dien tu, van phong bo mon co dien tu, phong bo mon co dien tu, tbm co dien tu"
        },
        {
            "ma_phong": "X03.07",
            "ten_tieng_viet": "PTN. Nhà Máy Thông Minh",
            "ten_tieng_anh": "Smart Factory Lab",
            "toa_nha": "Nhà X",
            "tang": "Lầu 3",
            "chuc_nang": "Nghiên cứu, thực hành dây chuyền sản xuất tích hợp công nghệ 4.0, IoT công nghiệp, AI và hệ thống sản xuất linh hoạt.",
            "nguoi_phu_trach": "Bộ môn Cơ điện tử",
            "aliases": "x3.7, x3.07, ptn nha may thong minh, smart factory, smart factory lab, phong 4.0"
        },
        {
            "ma_phong": "X03.08",
            "ten_tieng_viet": "PTH. CAD/CAM/CAE",
            "ten_tieng_anh": "CAD/CAM/CAE Lab",
            "toa_nha": "Nhà X",
            "tang": "Lầu 3",
            "chuc_nang": "Thực hành thiết kế kỹ thuật 3D, mô phỏng lực học, động lực học và lập trình đường chạy dao gia công cơ khí CNC trên máy tính.",
            "nguoi_phu_trach": "Bộ môn Chế tạo máy",
            "aliases": "x3.8, x3.08, pth cad cam cae, phong cad cam, phong may tinh cad cam, cad cam cae lab"
        },
        {
            "ma_phong": "X03.09",
            "ten_tieng_viet": "PTH. CNC 1",
            "ten_tieng_anh": "CNC Lab 1",
            "toa_nha": "Nhà X",
            "tang": "Lầu 3",
            "chuc_nang": "Thực hành vận hành máy phay CNC, máy tiện CNC gia công chi tiết cơ khí chính xác.",
            "nguoi_phu_trach": "Bộ môn Chế tạo máy",
            "aliases": "x3.9, x3.09, pth cnc 1, pth cnc1, phong cnc 1, phong cnc1, phong thuc hanh cnc 1, phong thuc hanh cnc1, xuong cnc 1, cnc 1, cnc1, cnc lab 1"
        },
        {
            "ma_phong": "X03.10",
            "ten_tieng_viet": "PTN. Đo Lường",
            "ten_tieng_anh": "Metrology Lab",
            "toa_nha": "Nhà X",
            "tang": "Lầu 3",
            "chuc_nang": "Thực hành kiểm tra kích thước hình học, độ nhám bề mặt, đo lường chính xác cơ khí.",
            "nguoi_phu_trach": "Bộ môn Cơ điện tử & Chế tạo máy",
            "aliases": "x3.10, x03.10, ptn do luong, phong thi nghiem do luong, phong do luong, do luong, metrology lab"
        },
        {
            "ma_phong": "X03.11",
            "ten_tieng_viet": "PTH. CNC 2",
            "ten_tieng_anh": "CNC Lab 2",
            "toa_nha": "Nhà X",
            "tang": "Lầu 3",
            "chuc_nang": "Thực hành gia công CNC nâng cao, gia công nhiều trục và chế tạo chi tiết máy công nghệ cao.",
            "nguoi_phu_trach": "Bộ môn Chế tạo máy",
            "aliases": "x3.11, x03.11, pth cnc 2, pth cnc2, ptn cnc 2, ptn cnc2, phong cnc 2, phong cnc2, phong thuc hanh cnc 2, phong thuc hanh cnc2, xuong cnc 2, cnc 2, cnc2, cnc lab 2"
        },
        {
            "ma_phong": "X03.12",
            "ten_tieng_viet": "PTN. IN 3D/EDM",
            "ten_tieng_anh": "3D Printing Laboratory / EDM",
            "toa_nha": "Nhà X",
            "tang": "Lầu 3",
            "chuc_nang": "Tạo mẫu nhanh bằng công nghệ in 3D và gia công vật liệu siêu cứng bằng máy xung/cắt dây tia lửa điện EDM.",
            "nguoi_phu_trach": "Bộ môn Chế tạo máy",
            "aliases": "x3.12, x03.12, ptn in 3d edm, phong in 3d, gia cong edm, 3d printing, edm"
        },
        {
            "ma_phong": "X02.02",
            "ten_tieng_viet": "Phòng Bộ môn Cơ sở Thiết kế Máy",
            "ten_tieng_anh": "Department of Mechanical Design Fundamentals",
            "toa_nha": "Nhà X",
            "tang": "Lầu 2",
            "chuc_nang": "Văn phòng làm việc, trao đổi học thuật và hướng dẫn đồ án của các giảng viên Bộ môn Cơ sở thiết kế máy.",
            "nguoi_phu_trach": "Trưởng bộ môn Cơ sở thiết kế máy",
            "aliases": "x2.2, x02.2, x02.02, phong bo mon co so thiet ke may, bo mon thiet ke may, co so thiet ke may"
        }
    ]

    for item in phong_ban_data:
        cursor.execute("""
            INSERT OR REPLACE INTO phong_ban 
            (ma_phong, ten_tieng_viet, ten_tieng_anh, toa_nha, tang, chuc_nang, nguoi_phu_trach, aliases)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            item["ma_phong"], item["ten_tieng_viet"], item["ten_tieng_anh"],
            item["toa_nha"], item["tang"], item["chuc_nang"],
            item["nguoi_phu_trach"], item["aliases"]
        ))

    conn.commit()
    print(f"[DB] Đã nạp thành công {len(phong_ban_data)} phòng ban vào bảng phong_ban.")

def populate_nhan_su(conn):
    cursor = conn.cursor()
    cursor.execute("DELETE FROM nhan_su")

    # Danh sách 86 giảng viên và cán bộ cơ hữu Khoa Cơ khí IUH
    nhan_su_data = [
        {
            "ho_ten": "Đặng Hoàng Minh",
            "hoc_ham_hoc_vi": "PGS.TS",
            "chuc_vu": "Trưởng Bộ môn",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "Tự động & Điều khiển, Tự động hóa",
            "so_dien_thoai": "0816 399 799",
            "email": "danghoangminh@iuh.edu.vn",
            "phong_lam_viec": "Phòng X02.02 (Nhà X, Lầu 2)",
            "mo_ta": "Trưởng Bộ môn thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: Tự động & Điều khiển, Tự động hóa"
        },
        {
            "ho_ten": "Nguyễn Đức Nam",
            "hoc_ham_hoc_vi": "PGS.TS",
            "chuc_vu": "Trưởng Khoa",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "CTM, KTCK",
            "so_dien_thoai": "0937 125 588",
            "email": "nguyenducnam@iuh.edu.vn",
            "phong_lam_viec": "Phòng X03.01B (Nhà X, Lầu 3)",
            "mo_ta": "Trưởng Khoa thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: CTM, KTCK"
        },
        {
            "ho_ten": "Nguyễn Thanh Nam",
            "hoc_ham_hoc_vi": "GS.TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "KTCK, Cơ học chất lỏng",
            "so_dien_thoai": "0908 150 134",
            "email": "nguyenthanhnam@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: KTCK, Cơ học chất lỏng"
        },
        {
            "ho_ten": "Trần Thế Văn",
            "hoc_ham_hoc_vi": "PGS.TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "KTCK, Cơ kỹ thuật",
            "so_dien_thoai": "0982 233 926",
            "email": "tranthevan@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: KTCK, Cơ kỹ thuật"
        },
        {
            "ho_ten": "Châu Ngọc Lê",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "Thiết kế máy, KTCK",
            "so_dien_thoai": "0967 342 235",
            "email": "chaungocle@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: Thiết kế máy, KTCK"
        },
        {
            "ho_ten": "Trần Quang Thịnh",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "CK, CTM",
            "so_dien_thoai": "0937 966 214",
            "email": "tranquangthinh@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: CK, CTM"
        },
        {
            "ho_ten": "Trần Trọng Nhân",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "CK",
            "so_dien_thoai": "0902 951 588",
            "email": "trantrongnhan@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: CK"
        },
        {
            "ho_ten": "Trần Minh Hiến",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "Vật lý -Toán",
            "so_dien_thoai": "0908 661 520",
            "email": "tranminhhien@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: Vật lý -Toán"
        },
        {
            "ho_ten": "Nguyễn Văn Thanh Tiến",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "CTM",
            "so_dien_thoai": "0868 611 368",
            "email": "nguyenvanthanhtien@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: CTM"
        },
        {
            "ho_ten": "Mai Tiến Hậu",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "Thiết kế máy, Cơ kỹ thuật",
            "so_dien_thoai": "",
            "email": "maitienhau@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: Thiết kế máy, Cơ kỹ thuật"
        },
        {
            "ho_ten": "Dương Đề Tài",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "Toán Lý Ứng dụng, Cơ học",
            "so_dien_thoai": "0395 995 279",
            "email": "duongdetai@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: Toán Lý Ứng dụng, Cơ học"
        },
        {
            "ho_ten": "Lê Thúc Định",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "CK, Cơ học vật rắn",
            "so_dien_thoai": "0982 140 506",
            "email": "lethucdinh@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: CK, Cơ học vật rắn"
        },
        {
            "ho_ten": "Võ Quốc Thắng",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "CK",
            "so_dien_thoai": "0783 887 167",
            "email": "voquocthang@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: CK"
        },
        {
            "ho_ten": "Ngô Tiến Hoàng",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "CK CTM, Kỹ Thuật chính xác",
            "so_dien_thoai": "0982 063 301",
            "email": "ngotienhoang@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: CK CTM, Kỹ Thuật chính xác"
        },
        {
            "ho_ten": "Nguyễn T. Thúy Nga",
            "hoc_ham_hoc_vi": "GVC.ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "CTM",
            "so_dien_thoai": "0913 8877 98",
            "email": "nguyenthithuynga@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: CTM"
        },
        {
            "ho_ten": "Nguyễn T. Mỹ Hạnh",
            "hoc_ham_hoc_vi": "NCS.ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "SP Vật lý-Tin, Vật lý",
            "so_dien_thoai": "0918 799 188",
            "email": "nguyenthimyhanh@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: SP Vật lý-Tin, Vật lý"
        },
        {
            "ho_ten": "Hồ Thị Bạch Phương",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "Vật lý",
            "so_dien_thoai": "0908 692 072",
            "email": "hothibachphuong@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: Vật lý"
        },
        {
            "ho_ten": "Đinh Văn Bằng",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "Kỹ thuật điều khiển tự động, CTM",
            "so_dien_thoai": "0908 792 664",
            "email": "dinhvanbang@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: Kỹ thuật điều khiển tự động, CTM"
        },
        {
            "ho_ten": "Phạm Thanh Tuấn",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "CK, CTM",
            "so_dien_thoai": "0963 851 386",
            "email": "phamthanhtuan@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: CK, CTM"
        },
        {
            "ho_ten": "Đặng Văn Ánh",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ sở – Thiết kế",
            "chuyen_nganh": "Thiết kế máy, KTCK",
            "so_dien_thoai": "0936 360 463",
            "email": "dangvananh@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ sở – Thiết kế, chuyên môn: Thiết kế máy, KTCK"
        },
        {
            "ho_ten": "Nguyễn Khoa Triều",
            "hoc_ham_hoc_vi": "PGS.TS",
            "chuc_vu": "Trưởng Bộ môn",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "CK, KTCK",
            "so_dien_thoai": "0366 476 386",
            "email": "nguyenkhoatrieu@iuh.edu.vn",
            "phong_lam_viec": "Phòng X03.08 (Nhà X, Lầu 3)",
            "mo_ta": "Trưởng Bộ môn thuộc Bộ môn Chế tạo máy, chuyên môn: CK, KTCK"
        },
        {
            "ho_ten": "LEE BONG KEE",
            "hoc_ham_hoc_vi": "GS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "",
            "so_dien_thoai": "",
            "email": "Giáo sư thỉnh giảng",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Chế tạo máy"
        },
        {
            "ho_ten": "MOHD FAIRUSHAM GHAZALI",
            "hoc_ham_hoc_vi": "GS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "",
            "so_dien_thoai": "",
            "email": "Giáo sư thỉnh giảng",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Chế tạo máy"
        },
        {
            "ho_ten": "Phan Chí Chính",
            "hoc_ham_hoc_vi": "PGS.TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "CK CTM",
            "so_dien_thoai": "0963 652 109",
            "email": "phanchichinh@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Chế tạo máy, chuyên môn: CK CTM"
        },
        {
            "ho_ten": "Huỳnh Xuân Khoa",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "Luyện kim & Vật liệu, Khoa học & KT Vật liệu",
            "so_dien_thoai": "0902 596 703",
            "email": "huynhxuankhoa@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Chế tạo máy, chuyên môn: Luyện kim & Vật liệu, Khoa học & KT Vật liệu"
        },
        {
            "ho_ten": "Phạm Hữu Lộc",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "",
            "so_dien_thoai": "",
            "email": "phamhuuloc@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Chế tạo máy"
        },
        {
            "ho_ten": "Võ Ngọc Yến Phương",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "KT Công nghiệp, CTM",
            "so_dien_thoai": "0931 552 478",
            "email": "vongocyenphuong@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Chế tạo máy, chuyên môn: KT Công nghiệp, CTM"
        },
        {
            "ho_ten": "Nguyễn Văn Nam",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "Cơ tin kỹ thuật, KTCK",
            "so_dien_thoai": "",
            "email": "",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Chế tạo máy, chuyên môn: Cơ tin kỹ thuật, KTCK"
        },
        {
            "ho_ten": "Hoàng Văn Quý",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "",
            "so_dien_thoai": "",
            "email": "",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Chế tạo máy"
        },
        {
            "ho_ten": "Lưu Tuấn Anh",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "Máy móc và thiết bị kỹ thuật, Cơ học vật rắn biến dạng",
            "so_dien_thoai": "0939 530 578",
            "email": "luutuananh@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Chế tạo máy, chuyên môn: Máy móc và thiết bị kỹ thuật, Cơ học vật rắn biến dạng"
        },
        {
            "ho_ten": "Trương Văn Chính",
            "hoc_ham_hoc_vi": "GVC.ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "Kỹ sư Công nghiệp, Giáo dục học",
            "so_dien_thoai": "0908 102 178",
            "email": "truongvanchinh@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Chế tạo máy, chuyên môn: Kỹ sư Công nghiệp, Giáo dục học"
        },
        {
            "ho_ten": "Lê Vũ Hải",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "CTM",
            "so_dien_thoai": "0903 987 336",
            "email": "levuhai@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Chế tạo máy, chuyên môn: CTM"
        },
        {
            "ho_ten": "Nguyễn Thị Niên",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "KTCK",
            "so_dien_thoai": "0917 881 433",
            "email": "nguyenthinien@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Chế tạo máy, chuyên môn: KTCK"
        },
        {
            "ho_ten": "Trần Ngọc Thoại",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "Công nghệ CTM",
            "so_dien_thoai": "0932 908 511",
            "email": "tranngocthoai@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Chế tạo máy, chuyên môn: Công nghệ CTM"
        },
        {
            "ho_ten": "Tôn Thất Nguyên Thy",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "KTCK",
            "so_dien_thoai": "0389 607 971",
            "email": "tonthatnguyenthy@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Chế tạo máy, chuyên môn: KTCK"
        },
        {
            "ho_ten": "Nguyễn Minh Tuấn",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Chế tạo máy",
            "chuyen_nganh": "CK CTM",
            "so_dien_thoai": "0938 280 677",
            "email": "nguyenminhtuan@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Chế tạo máy, chuyên môn: CK CTM"
        },
        {
            "ho_ten": "Lê Ngọc Trân",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Trưởng Bộ môn",
            "bo_mon": "Bộ môn Cơ điện tử",
            "chuyen_nganh": "CK tàu thủy, CK Tự động hóa",
            "so_dien_thoai": "0909 853 456",
            "email": "lengoctran@iuh.edu.vn",
            "phong_lam_viec": "Phòng X03.06 (Nhà X, Lầu 3)",
            "mo_ta": "Trưởng Bộ môn thuộc Bộ môn Cơ điện tử, chuyên môn: CK tàu thủy, CK Tự động hóa"
        },
        {
            "ho_ten": "Nguyễn Viễn Quốc",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Phó Trưởng Khoa",
            "bo_mon": "Bộ môn Cơ điện tử",
            "chuyen_nganh": "Điện-điện tử, CK",
            "so_dien_thoai": "0903 260 121",
            "email": "nguyenvienquoc@iuh.edu.vn",
            "phong_lam_viec": "Phòng X03.02B (Nhà X, Lầu 3)",
            "mo_ta": "Phó Trưởng Khoa thuộc Bộ môn Cơ điện tử, chuyên môn: Điện-điện tử, CK"
        },
        {
            "ho_ten": "Nguyễn Quốc Hưng",
            "hoc_ham_hoc_vi": "GS.TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ điện tử",
            "chuyen_nganh": "CK Tự động hóa, Cơ học vật rắn và CTM",
            "so_dien_thoai": "0938 485 812",
            "email": "nguyenquochung@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ điện tử, chuyên môn: CK Tự động hóa, Cơ học vật rắn và CTM"
        },
        {
            "ho_ten": "SEUNG BOK CHOI",
            "hoc_ham_hoc_vi": "GS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ điện tử",
            "chuyen_nganh": "",
            "so_dien_thoai": "",
            "email": "Giáo sư thỉnh giảng",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ điện tử"
        },
        {
            "ho_ten": "DUNG AN WANG",
            "hoc_ham_hoc_vi": "GS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ điện tử",
            "chuyen_nganh": "",
            "so_dien_thoai": "",
            "email": "Giáo sư thỉnh giảng",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ điện tử"
        },
        {
            "ho_ten": "Nguyễn Phương Bắc",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ điện tử",
            "chuyen_nganh": "CK hàng không, CK CTM, Chế tạo vật rắn",
            "so_dien_thoai": "0908 844 944",
            "email": "nguyenphuongbac@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ điện tử, chuyên môn: CK hàng không, CK CTM, Chế tạo vật rắn"
        },
        {
            "ho_ten": "Trần Ngọc Đăng Khoa",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ điện tử",
            "chuyen_nganh": "Kỹ thuật CN, KTCK, Kỹ thuật chính xác",
            "so_dien_thoai": "0908 853 050",
            "email": "tranngocdangkhoa@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ điện tử, chuyên môn: Kỹ thuật CN, KTCK, Kỹ thuật chính xác"
        },
        {
            "ho_ten": "Lăng Văn Thắng",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ điện tử",
            "chuyen_nganh": "KTCK",
            "so_dien_thoai": "",
            "email": "langvanthang@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ điện tử, chuyên môn: KTCK"
        },
        {
            "ho_ten": "Trần Trọng Tài",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ điện tử",
            "chuyen_nganh": "",
            "so_dien_thoai": "",
            "email": "trantrongtai@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ điện tử"
        },
        {
            "ho_ten": "Nguyễn Ngọc Điệp",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ điện tử",
            "chuyen_nganh": "CK, KTCK",
            "so_dien_thoai": "0918 359 173",
            "email": "nguyenngocdiep@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ điện tử, chuyên môn: CK, KTCK"
        },
        {
            "ho_ten": "Huỳnh Công Hảo",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ điện tử",
            "chuyen_nganh": "KT điện- điện tử, Tự động hóa",
            "so_dien_thoai": "0903 154 643",
            "email": "huynhconghao@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ điện tử, chuyên môn: KT điện- điện tử, Tự động hóa"
        },
        {
            "ho_ten": "Lê Duy Tuấn",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ điện tử",
            "chuyen_nganh": "KTCK",
            "so_dien_thoai": "0937 747 171",
            "email": "leduytuan@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ điện tử, chuyên môn: KTCK"
        },
        {
            "ho_ten": "Nguyễn Ngọc Tuyến",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ điện tử",
            "chuyen_nganh": "KTCK",
            "so_dien_thoai": "0973 128 789",
            "email": "nguyenngoctuyen@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ điện tử, chuyên môn: KTCK"
        },
        {
            "ho_ten": "Hoàng Văn Vinh",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn Cơ điện tử",
            "chuyen_nganh": "Tự động hóa, CK Tự động hóa",
            "so_dien_thoai": "0943 809 774",
            "email": "hoangvanvinh@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn Cơ điện tử, chuyên môn: Tự động hóa, CK Tự động hóa"
        },
        {
            "ho_ten": "Ao Hùng Linh",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Trưởng Bộ môn",
            "bo_mon": "Bộ môn CAD/CAM/CNC",
            "chuyen_nganh": "CK động lực, CK",
            "so_dien_thoai": "0939 894 095",
            "email": "aohunglinh@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Bộ môn (Nhà X)",
            "mo_ta": "Trưởng Bộ môn thuộc Bộ môn CAD/CAM/CNC, chuyên môn: CK động lực, CK"
        },
        {
            "ho_ten": "Đường Công Truyền",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Phó Trưởng Khoa",
            "bo_mon": "Bộ môn CAD/CAM/CNC",
            "chuyen_nganh": "CK",
            "so_dien_thoai": "0908 216 530",
            "email": "duongcongtruyen@iuh.edu.vn",
            "phong_lam_viec": "Phòng X03.02A (Nhà X, Lầu 3)",
            "mo_ta": "Phó Trưởng Khoa thuộc Bộ môn CAD/CAM/CNC, chuyên môn: CK"
        },
        {
            "ho_ten": "Diệp Bảo Trí",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn CAD/CAM/CNC",
            "chuyen_nganh": "CK CTM",
            "so_dien_thoai": "0907 607 575",
            "email": "diepbaotri@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn CAD/CAM/CNC, chuyên môn: CK CTM"
        },
        {
            "ho_ten": "Bùi Quốc Duy",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn CAD/CAM/CNC",
            "chuyen_nganh": "CK CTM",
            "so_dien_thoai": "0984 297 286",
            "email": "buiquocduy@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn CAD/CAM/CNC, chuyên môn: CK CTM"
        },
        {
            "ho_ten": "Đoàn Bảo Quốc",
            "hoc_ham_hoc_vi": "TS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn CAD/CAM/CNC",
            "chuyen_nganh": "CK",
            "so_dien_thoai": "0776 115 686",
            "email": "doanbaoquoc@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn CAD/CAM/CNC, chuyên môn: CK"
        },
        {
            "ho_ten": "Võ Văn Cương",
            "hoc_ham_hoc_vi": "NCS.ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn CAD/CAM/CNC",
            "chuyen_nganh": "CK CTM",
            "so_dien_thoai": "0902 432 798",
            "email": "vovancuong@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn CAD/CAM/CNC, chuyên môn: CK CTM"
        },
        {
            "ho_ten": "Hoàng Long Vương",
            "hoc_ham_hoc_vi": "NCS.ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn CAD/CAM/CNC",
            "chuyen_nganh": "CTM, CN CTM",
            "so_dien_thoai": "0913 833 343",
            "email": "hoanglongvuong@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn CAD/CAM/CNC, chuyên môn: CTM, CN CTM"
        },
        {
            "ho_ten": "Nguyễn Hữu Quân",
            "hoc_ham_hoc_vi": "NCS.ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn CAD/CAM/CNC",
            "chuyen_nganh": "Thiết kế máy, CN CTM",
            "so_dien_thoai": "0703 176 348",
            "email": "nguyenhuuquan@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn CAD/CAM/CNC, chuyên môn: Thiết kế máy, CN CTM"
        },
        {
            "ho_ten": "Nguyễn Trường Giang",
            "hoc_ham_hoc_vi": "NCS.ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn CAD/CAM/CNC",
            "chuyen_nganh": "CK- Điều khiển tự động, KTCK",
            "so_dien_thoai": "0989 898 495",
            "email": "nguyentruonggiang@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn CAD/CAM/CNC, chuyên môn: CK- Điều khiển tự động, KTCK"
        },
        {
            "ho_ten": "Phạm Văn Minh",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn CAD/CAM/CNC",
            "chuyen_nganh": "Cơ giới hóa XN và XD",
            "so_dien_thoai": "0908 844 358",
            "email": "phamvanminh@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn CAD/CAM/CNC, chuyên môn: Cơ giới hóa XN và XD"
        },
        {
            "ho_ten": "Phạm Thị Thu",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn CAD/CAM/CNC",
            "chuyen_nganh": "Kinh tế QTDN, Quản lý kinh tế",
            "so_dien_thoai": "0989 706 079",
            "email": "phamthithu@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn CAD/CAM/CNC, chuyên môn: Kinh tế QTDN, Quản lý kinh tế"
        },
        {
            "ho_ten": "Nguyễn Ngọc Hoan",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn CAD/CAM/CNC",
            "chuyen_nganh": "CK CTM, KTCK",
            "so_dien_thoai": "0914 314 868",
            "email": "nguyenngochoan@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn CAD/CAM/CNC, chuyên môn: CK CTM, KTCK"
        },
        {
            "ho_ten": "Trịnh Văn Chơn",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn CAD/CAM/CNC",
            "chuyen_nganh": "CK CTM, KTCK",
            "so_dien_thoai": "0913 612 110",
            "email": "trinhvanchon@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn CAD/CAM/CNC, chuyên môn: CK CTM, KTCK"
        },
        {
            "ho_ten": "Lê Hải Zy Zy",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Bộ môn CAD/CAM/CNC",
            "chuyen_nganh": "CĐT",
            "so_dien_thoai": "0948 377 501",
            "email": "lehaizyzy@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Bộ môn CAD/CAM/CNC, chuyên môn: CĐT"
        },
        {
            "ho_ten": "Nguyễn Trung Dũng",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Trưởng Xưởng",
            "bo_mon": "Xưởng Gia công cắt gọt",
            "chuyen_nganh": "CK Chế tạo, CN Hàn KTCK",
            "so_dien_thoai": "0976 864 479",
            "email": "ntdungck@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Trưởng Xưởng thuộc Xưởng Gia công cắt gọt, chuyên môn: CK Chế tạo, CN Hàn KTCK"
        },
        {
            "ho_ten": "Hoàng Công Học",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Gia công cắt gọt",
            "chuyen_nganh": "KTCK",
            "so_dien_thoai": "0937 630 427",
            "email": "hoangconghoc@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Gia công cắt gọt, chuyên môn: KTCK"
        },
        {
            "ho_ten": "Nguyễn Chí Trung",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Gia công cắt gọt",
            "chuyen_nganh": "KTCK",
            "so_dien_thoai": "0933 403 405",
            "email": "nguyenchitrung@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Gia công cắt gọt, chuyên môn: KTCK"
        },
        {
            "ho_ten": "Nguyễn Hữu Phước",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Gia công cắt gọt",
            "chuyen_nganh": "KTCK",
            "so_dien_thoai": "0985 965 890",
            "email": "nguyenhuuphuoc@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Gia công cắt gọt, chuyên môn: KTCK"
        },
        {
            "ho_ten": "Vũ Quang Vinh",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Gia công cắt gọt",
            "chuyen_nganh": "KTCK",
            "so_dien_thoai": "0977 560 777",
            "email": "vuquangvinh@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Gia công cắt gọt, chuyên môn: KTCK"
        },
        {
            "ho_ten": "Phan Văn Toản",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Gia công cắt gọt",
            "chuyen_nganh": "KTCK",
            "so_dien_thoai": "0906 820 571",
            "email": "phanvantoan@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Gia công cắt gọt, chuyên môn: KTCK"
        },
        {
            "ho_ten": "Bùi Anh Phi",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Gia công cắt gọt",
            "chuyen_nganh": "CTM, KTCK",
            "so_dien_thoai": "0985 279 900",
            "email": "buianhphi@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Gia công cắt gọt, chuyên môn: CTM, KTCK"
        },
        {
            "ho_ten": "Vũ Văn Bộ",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Gia công cắt gọt",
            "chuyen_nganh": "CK",
            "so_dien_thoai": "0933 728 156",
            "email": "vuvanbo@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Gia công cắt gọt, chuyên môn: CK"
        },
        {
            "ho_ten": "Trần Tuấn Kiệt",
            "hoc_ham_hoc_vi": "Kỹ sư",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Gia công cắt gọt",
            "chuyen_nganh": "Công nghệ CK",
            "so_dien_thoai": "0908 403 962",
            "email": "trantuankiet@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Gia công cắt gọt, chuyên môn: Công nghệ CK"
        },
        {
            "ho_ten": "Bùi Duy Trí",
            "hoc_ham_hoc_vi": "",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Gia công cắt gọt",
            "chuyen_nganh": "Công nghệ PM máy tính",
            "so_dien_thoai": "0915 816 376",
            "email": "buiduytri@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Gia công cắt gọt, chuyên môn: Công nghệ PM máy tính"
        },
        {
            "ho_ten": "Ngô Văn Cường",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Trưởng Xưởng",
            "bo_mon": "Xưởng Cơ điện",
            "chuyen_nganh": "Thiết kế máy, CTM",
            "so_dien_thoai": "0918 493 671",
            "email": "ngovancuong@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Trưởng Xưởng thuộc Xưởng Cơ điện, chuyên môn: Thiết kế máy, CTM"
        },
        {
            "ho_ten": "Lâm Thanh Danh",
            "hoc_ham_hoc_vi": "NCS.ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Cơ điện",
            "chuyen_nganh": "KTCK, Công nghệ CTM",
            "so_dien_thoai": "0933 883 747",
            "email": "lamthanhdanh@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Cơ điện, chuyên môn: KTCK, Công nghệ CTM"
        },
        {
            "ho_ten": "Nguyễn Văn Biên",
            "hoc_ham_hoc_vi": "NCS.ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Cơ điện",
            "chuyen_nganh": "CK",
            "so_dien_thoai": "0983 638 091",
            "email": "nguyenvanbien@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Cơ điện, chuyên môn: CK"
        },
        {
            "ho_ten": "Lê Văn Hoàng",
            "hoc_ham_hoc_vi": "NCS.ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Cơ điện",
            "chuyen_nganh": "Kỹ thuật Cơ khí",
            "so_dien_thoai": "0367 248 976",
            "email": "levanhoang@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Cơ điện, chuyên môn: Kỹ thuật Cơ khí"
        },
        {
            "ho_ten": "Nguyễn Huỳnh Hòa",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Cơ điện",
            "chuyen_nganh": "Cơ-Điện, Giáo dục học",
            "so_dien_thoai": "0948 680 119",
            "email": "nguyenhuynhhoa@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Cơ điện, chuyên môn: Cơ-Điện, Giáo dục học"
        },
        {
            "ho_ten": "Nguyễn Thanh Điểu",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Cơ điện",
            "chuyen_nganh": "CK CTM",
            "so_dien_thoai": "0982 855 670",
            "email": "nguyenthanhdieu@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Cơ điện, chuyên môn: CK CTM"
        },
        {
            "ho_ten": "Nguyễn Tiến Dũng",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Cơ điện",
            "chuyen_nganh": "Sư phạm kỹ thuật, KTCK",
            "so_dien_thoai": "0918 407 655",
            "email": "nguyentiendung@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Cơ điện, chuyên môn: Sư phạm kỹ thuật, KTCK"
        },
        {
            "ho_ten": "Nguyễn Văn Lục",
            "hoc_ham_hoc_vi": "Kỹ sư",
            "chuc_vu": "Giảng viên",
            "bo_mon": "Xưởng Cơ điện",
            "chuyen_nganh": "Kỹ thuật Công nghiệp",
            "so_dien_thoai": "0919 850 848",
            "email": "nguyenvanluc@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Giảng viên thuộc Xưởng Cơ điện, chuyên môn: Kỹ thuật Công nghiệp"
        },
        {
            "ho_ten": "Nguyễn Thị Mỹ Dung",
            "hoc_ham_hoc_vi": "ThS",
            "chuc_vu": "Giáo vụ Khoa",
            "bo_mon": "Tổ Nhân viên hành chính",
            "chuyen_nganh": "Tiếng Anh",
            "so_dien_thoai": "0919 038 525",
            "email": "nguyenthimydung@iuh.edu.vn",
            "phong_lam_viec": "Phòng X03.01A (Nhà X, Lầu 3)",
            "mo_ta": "Giáo vụ Khoa thuộc Tổ Nhân viên hành chính, chuyên môn: Tiếng Anh"
        },
        {
            "ho_ten": "Phạm Thị Nhẹ",
            "hoc_ham_hoc_vi": "Cử nhân",
            "chuc_vu": "Giáo vụ Khoa",
            "bo_mon": "Tổ Nhân viên hành chính",
            "chuyen_nganh": "Luật",
            "so_dien_thoai": "0972 633 386",
            "email": "phamthinhe@iuh.edu.vn",
            "phong_lam_viec": "Phòng X03.01A (Nhà X, Lầu 3)",
            "mo_ta": "Giáo vụ Khoa thuộc Tổ Nhân viên hành chính, chuyên môn: Luật"
        },
        {
            "ho_ten": "Hoàng Kim Phước",
            "hoc_ham_hoc_vi": "",
            "chuc_vu": "Nhân viên",
            "bo_mon": "Tổ Nhân viên hành chính",
            "chuyen_nganh": "KTCK",
            "so_dien_thoai": "0909 729 686",
            "email": "hoangkimphuoc@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Nhân viên thuộc Tổ Nhân viên hành chính, chuyên môn: KTCK"
        },
        {
            "ho_ten": "Lê Tuấn Kiệt",
            "hoc_ham_hoc_vi": "",
            "chuc_vu": "Nhân viên",
            "bo_mon": "Tổ Nhân viên hành chính",
            "chuyen_nganh": "KTCK",
            "so_dien_thoai": "0973 845 983",
            "email": "letuankiet@iuh.edu.vn",
            "phong_lam_viec": "Văn phòng Khoa Cơ khí (Nhà X)",
            "mo_ta": "Nhân viên thuộc Tổ Nhân viên hành chính, chuyên môn: KTCK"
        }
    ]

    for item in nhan_su_data:
        cursor.execute("""
            INSERT OR REPLACE INTO nhan_su 
            (ho_ten, hoc_ham_hoc_vi, chuc_vu, bo_mon, chuyen_nganh, so_dien_thoai, email, phong_lam_viec, mo_ta)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            item["ho_ten"], item.get("hoc_ham_hoc_vi", ""), item["chuc_vu"],
            item.get("bo_mon", ""), item.get("chuyen_nganh", ""), item.get("so_dien_thoai", ""),
            item.get("email", ""), item.get("phong_lam_viec", "Nhà X"), item.get("mo_ta", "")
        ))

    conn.commit()
    print(f"[DB] Đã nạp thành công {len(nhan_su_data)} giảng viên/nhân sự vào bảng nhan_su.")

def populate_nganh_dao_tao(conn):
    cursor = conn.cursor()
    cursor.execute("DELETE FROM nganh_dao_tao")
    
    nganh_data = [
        {
            "ma_nganh": "7510201",
            "ten_tieng_viet": "Công nghệ Kỹ thuật Cơ khí",
            "ten_tieng_anh": "Mechanical Engineering Technology",
            "he_dao_tao": "Đại học chính quy",
            "to_hop_xet_tuyen": "A00 (Toán, Lý, Hóa), A01 (Toán, Lý, Tiếng Anh), C01 (Toán, Văn, Lý), D90 (Toán, KHTN, Tiếng Anh)",
            "thoi_gian_dao_tao": "4,5 năm (144 tín chỉ, cấp bằng Kỹ sư)",
            "mo_ta": "Đào tạo kỹ sư cơ khí chuyên sâu về thiết kế sản phẩm máy móc công nghiệp, hệ thống sản xuất cơ khí, công nghệ CAD/CAM/CAE, gia công kim loại và hàn kết cấu công nghệ cao.",
            "co_hoi_viec_lam": "Kỹ sư thiết kế cơ khí 3D, kỹ sư giám sát dây chuyền sản xuất cơ khí, quản lý kỹ thuật, kỹ sư chất lượng QA/QC tại các nhà máy, tập đoàn công nghiệp trong và ngoài nước."
        },
        {
            "ma_nganh": "7510202",
            "ten_tieng_viet": "Công nghệ Kỹ thuật Chế tạo máy",
            "ten_tieng_anh": "Machine Manufacturing Technology",
            "he_dao_tao": "Đại học chính quy",
            "to_hop_xet_tuyen": "A00 (Toán, Lý, Hóa), A01 (Toán, Lý, Tiếng Anh), C01 (Toán, Văn, Lý), D90 (Toán, KHTN, Tiếng Anh)",
            "thoi_gian_dao_tao": "4,5 năm (144 tín chỉ, cấp bằng Kỹ sư)",
            "mo_ta": "Đào tạo chuyên sâu về kỹ thuật gia công cơ khí chính xác trên máy CNC nhiều trục (tiện, phay CNC), thiết kế chế tạo khuôn mẫu kim loại và polymer, công nghệ gia công tia lửa điện EDM và công nghệ in 3D.",
            "co_hoi_viec_lam": "Kỹ sư lập trình và vận hành máy CNC, kỹ sư thiết kế chế tạo khuôn mẫu, kỹ sư quy trình công nghệ chế tạo máy, giám sát xưởng gia công cơ khí chính xác."
        },
        {
            "ma_nganh": "7510203",
            "ten_tieng_viet": "Công nghệ Kỹ thuật Cơ điện tử",
            "ten_tieng_anh": "Mechatronics Engineering Technology",
            "he_dao_tao": "Đại học chính quy",
            "to_hop_xet_tuyen": "A00 (Toán, Lý, Hóa), A01 (Toán, Lý, Tiếng Anh), C01 (Toán, Văn, Lý), D90 (Toán, KHTN, Tiếng Anh)",
            "thoi_gian_dao_tao": "4,5 năm (144 tín chỉ, cấp bằng Kỹ sư)",
            "mo_ta": "Ngành đào tạo tích hợp liên ngành kết hợp giữa Cơ khí, Điện - Điện tử và Khoa học máy tính. Sinh viên làm chủ công nghệ thiết kế hệ thống tự động, Robot công nghiệp, cảm biến thông minh, PLC và vi điều khiển.",
            "co_hoi_viec_lam": "Kỹ sư thiết kế và vận hành hệ thống cơ điện tử, kỹ sư lập trình tự động hóa PLC/SCADA, kỹ sư robot công nghiệp, kỹ sư bảo trì hệ thống tại các nhà máy, tập đoàn công nghệ (Samsung, Bosch, Intel, ABB...)."
        },
        {
            "ma_nganh": "8520103",
            "ten_tieng_viet": "Thạc sĩ Kỹ thuật Cơ khí",
            "ten_tieng_anh": "Master in Mechanical Engineering",
            "he_dao_tao": "Sau đại học (Thạc sĩ)",
            "to_hop_xet_tuyen": "Xét tuyển học bạ đại học & thi/xét môn chuyên ngành",
            "thoi_gian_dao_tao": "1.5 - 2 năm",
            "mo_ta": "Đào tạo chuyên sâu nâng cao trình độ nghiên cứu khoa học, đổi mới sáng tạo và phát triển ứng dụng công nghệ cơ khí, tự động hóa bậc cao.",
            "co_hoi_viec_lam": "Giảng viên trường đại học, nhà nghiên cứu tại viện, chuyên gia kỹ thuật cao cấp, quản lý công nghệ tại các tập đoàn kỹ thuật."
        }
    ]

    for item in nganh_data:
        cursor.execute("""
            INSERT OR REPLACE INTO nganh_dao_tao 
            (ma_nganh, ten_tieng_viet, ten_tieng_anh, he_dao_tao, to_hop_xet_tuyen, thoi_gian_dao_tao, mo_ta, co_hoi_viec_lam)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            item["ma_nganh"], item["ten_tieng_viet"], item["ten_tieng_anh"],
            item["he_dao_tao"], item["to_hop_xet_tuyen"], item["thoi_gian_dao_tao"],
            item["mo_ta"], item["co_hoi_viec_lam"]
        ))

    conn.commit()
    print(f"[DB] Đã nạp thành công {len(nganh_data)} ngành vào bảng nganh_dao_tao.")

def main():
    print("=== BẮT ĐẦU KHỞI TẠO CSDL KHOA CÔNG NGHỆ CƠ KHÍ IUH ===")
    conn = init_db()
    populate_phong_ban(conn)
    populate_nhan_su(conn)
    populate_nganh_dao_tao(conn)
    ensure_schema(conn, refresh_search=True)
    conn.close()
    print(f"=== KHỞI TẠO CSDL HOÀN TẤT TẠI: {config.SQLITE_DB_PATH} ===")

if __name__ == "__main__":
    main()
