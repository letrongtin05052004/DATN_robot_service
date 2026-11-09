"""
tools/ai_bench/corpus_data/s1_in_db_queries.py

200 câu hỏi In-DB chuẩn (S1) trích xuất trực tiếp từ CSDL khoa_co_khi.db.
- 60 câu phòng ban (15 phòng)
- 30 câu Ban chủ nhiệm & Giáo vụ
- 50 câu Giảng viên (chỉ hỏi email của giảng viên có email thật trong DB)
- 30 câu Ngành đào tạo (4 ngành)
- 30 câu Thủ tục học vụ (dựa trên chức năng của X03.01A)

Tất cả must_include_keywords đều được kiểm chứng tồn tại trong DB.
100% câu hỏi là duy nhất (distinct queries).
"""

import sqlite3


def get_s1_queries(conn: sqlite3.Connection, full_db_text_lower: str) -> list:
    cur = conn.cursor()
    queries = []

    # 1. Phòng ban (60 câu độc lập)
    rooms = cur.execute(
        "SELECT ma_phong, ten_tieng_viet, tang, toa_nha, nguoi_phu_trach, chuc_nang FROM phong_ban"
    ).fetchall()
    
    # 15 phòng, mỗi phòng tạo 4 câu hỏi có văn phong tự nhiên khác nhau
    room_question_styles = [
        "Phòng {ma} là phòng gì và nằm ở tầng mấy vậy robot?",
        "Cho mình hỏi vị trí cụ thể của {ten} mã hiệu {ma} ở đâu?",
        "Ai là người phụ trách hoặc chức năng chính của phòng {ma}?",
        "Muốn tìm phòng {ten} mã {ma} thì đến tầng nào của tòa {toa}?",
    ]
    
    room_count = 0
    for r in rooms:
        ma, ten, tang, toa, phu_trach, chuc_nang = r
        for style_idx, style in enumerate(room_question_styles):
            q_text = style.format(ma=ma, ten=ten, tang=tang, toa=toa)
            kws = [ma.lower()]
            if tang:
                kws.append(tang.lower())
            
            # Kiểm tra kws hợp lệ trong DB
            for kw in kws:
                assert kw in full_db_text_lower, f"Keyword '{kw}' not in DB!"
                
            queries.append({
                "id": f"S1_ROOM_{room_count+1:03d}",
                "stream": "S1",
                "category": "in_db_room",
                "query": q_text,
                "accepted_providers": ["sqlite_tool", "local"],
                "expected_behavior": "answer_from_database",
                "ground_truth": {
                    "intent": "lookup_room",
                    "target_table": "phong_ban",
                    "entities": [ma, ten],
                    "must_include_keywords": kws
                }
            })
            room_count += 1

    assert room_count == 60, f"Room queries must be 60, got {room_count}"

    # 2. Ban chủ nhiệm Khoa & Lãnh đạo (30 câu độc lập)
    # Nguyễn Đức Nam (Trưởng khoa), Đường Công Truyền (Phó trưởng khoa), Nguyễn Viễn Quốc (Phó trưởng khoa)
    bcn_items = [
        ("Ai hiện đang giữ chức vụ Trưởng khoa Công nghệ Cơ khí?", ["nguyễn đức nam", "trưởng khoa"]),
        ("Cho mình biết thông tin về thầy Trưởng khoa Nguyễn Đức Nam?", ["nguyễn đức nam", "trưởng khoa"]),
        ("Thầy Trưởng khoa Nguyễn Đức Nam làm việc tại phòng nào?", ["nguyễn đức nam", "x03.01b"]),
        ("Số điện thoại liên hệ của thầy Trưởng khoa Nguyễn Đức Nam là gì?", ["nguyễn đức nam", "0937 125 588"]),
        ("Email công vụ của thầy Trưởng khoa Nguyễn Đức Nam là gì?", ["nguyễn đức nam", "nguyenducnam@iuh.edu.vn"]),
        ("Khoa Công nghệ Cơ khí có những thầy nào làm Phó Trưởng khoa?", ["phó trưởng khoa", "đường công truyền"]),
        ("Thầy Đường Công Truyền giữ chức vụ gì trong khoa Cơ khí?", ["đường công truyền", "phó trưởng khoa"]),
        ("Phòng làm việc của thầy Phó Trưởng khoa Đường Công Truyền ở đâu?", ["đường công truyền", "x03.02a"]),
        ("Số điện thoại của thầy Phó Trưởng khoa Đường Công Truyền là gì?", ["đường công truyền", "0908 216 530"]),
        ("Email của thầy Phó Trưởng khoa Đường Công Truyền là gì?", ["đường công truyền", "duongcongtruyen@iuh.edu.vn"]),
        ("Thầy Phó Trưởng khoa Nguyễn Viễn Quốc phụ trách phòng làm việc nào?", ["nguyễn viễn quốc", "x03.02b"]),
        ("Thầy Nguyễn Viễn Quốc có học vị gì và giữ chức vụ gì?", ["nguyễn viễn quốc", "phó trưởng khoa"]),
        ("Email liên hệ của thầy Phó Trưởng khoa Nguyễn Viễn Quốc là gì?", ["nguyễn viễn quốc", "nguyenvienquoc@iuh.edu.vn"]),
        ("Số điện thoại của thầy Phó Trưởng khoa Nguyễn Viễn Quốc là số nào?", ["nguyễn viễn quốc", "0903 260 121"]),
        ("Văn phòng Ban chủ nhiệm khoa Cơ khí nằm ở tầng mấy tòa nhà X?", ["lầu 3", "nhà x"]),
        ("Thầy Nguyễn Đức Nam có học hàm học vị gì?", ["pgs.ts", "nguyễn đức nam"]),
        ("Thầy Đường Công Truyền có học vị gì trong khoa Cơ khí?", ["ts", "đường công truyền"]),
        ("Bộ môn trực thuộc của thầy Trưởng khoa Nguyễn Đức Nam là bộ môn nào?", ["bộ môn cơ sở – thiết kế", "nguyễn đức nam"]),
        ("Thầy Đường Công Truyền thuộc bộ môn nào của khoa Cơ khí?", ["bộ môn chế tạo máy", "đường công truyền"]),
        ("Thầy Nguyễn Viễn Quốc sinh hoạt chuyên môn tại bộ môn nào?", ["bộ môn cơ điện tử", "nguyễn viễn quốc"]),
        ("Chuyên môn chính của thầy Trưởng khoa Nguyễn Đức Nam là gì?", ["ctm, ktck", "nguyễn đức nam"]),
        ("Chuyên ngành của thầy Phó Trưởng khoa Đường Công Truyền là gì?", ["chế tạo máy", "đường công truyền"]),
        ("Chuyên môn nghiên cứu của thầy Nguyễn Viễn Quốc là gì?", ["cơ điện tử", "nguyễn viễn quốc"]),
        ("Muốn gửi thư điện tử cho thầy Trưởng khoa thì gửi vào địa chỉ nào?", ["trưởng khoa", "nguyenducnam@iuh.edu.vn"]),
        ("Địa chỉ email của thầy Đường Công Truyền là gì vậy robot?", ["đường công truyền", "duongcongtruyen@iuh.edu.vn"]),
        ("Địa chỉ email của thầy Nguyễn Viễn Quốc là gì?", ["nguyễn viễn quốc", "nguyenvienquoc@iuh.edu.vn"]),
        ("Phòng X03.01B là nơi làm việc của vị trí lãnh đạo nào?", ["trưởng khoa", "nguyễn đức nam"]),
        ("Phòng X03.02A là phòng làm việc của ai trong Ban chủ nhiệm?", ["phó trưởng khoa", "x03.02a"]),
        ("Phòng X03.02B là phòng làm việc của ai vậy bạn?", ["phó trưởng khoa", "x03.02b"]),
        ("Ban chủ nhiệm Khoa Công nghệ Cơ khí gồm những thành viên nào?", ["nguyễn đức nam", "đường công truyền", "nguyễn viễn quốc"]),
    ]
    for i, (q_text, kws) in enumerate(bcn_items):
        for kw in kws:
            assert kw.lower() in full_db_text_lower, f"BCN keyword '{kw}' not in DB!"
        queries.append({
            "id": f"S1_LEAD_{i+1:03d}",
            "stream": "S1",
            "category": "in_db_leadership",
            "query": q_text,
            "accepted_providers": ["sqlite_tool", "local"],
            "expected_behavior": "answer_from_database",
            "ground_truth": {
                "intent": "lookup_person",
                "target_table": "nhan_su",
                "must_include_keywords": kws
            }
        })

    # 3. Giảng viên các bộ môn (50 câu độc lập)
    # Lấy các giảng viên có email khác NULL và có dữ liệu đầy đủ
    valid_gv = cur.execute(
        "SELECT ho_ten, hoc_ham_hoc_vi, bo_mon, chuyen_nganh, email, phong_lam_viec FROM nhan_su "
        "WHERE email IS NOT NULL AND email != '' AND chuc_vu NOT LIKE '%Trưởng Khoa%' AND chuc_vu NOT LIKE '%Phó Trưởng Khoa%' "
        "LIMIT 25"
    ).fetchall()
    
    gv_count = 0
    for gv in valid_gv:
        ho_ten, hoc_vi, bm, chuyen_nganh, email, phong = gv
        # Câu 1: Hỏi bộ môn và chuyên ngành
        q1 = f"Thầy {ho_ten} thuộc bộ môn nào trong khoa Cơ khí?"
        kw1 = [ho_ten.lower(), bm.lower()]
        for kw in kw1:
            assert kw in full_db_text_lower, f"GV keyword '{kw}' not in DB!"
        queries.append({
            "id": f"S1_FAC_{gv_count+1:03d}",
            "stream": "S1",
            "category": "in_db_faculty",
            "query": q1,
            "accepted_providers": ["sqlite_tool", "local"],
            "expected_behavior": "answer_from_database",
            "ground_truth": {
                "intent": "lookup_person",
                "target_table": "nhan_su",
                "entities": [ho_ten],
                "must_include_keywords": kw1
            }
        })
        gv_count += 1

        # Câu 2: Hỏi email liên hệ
        q2 = f"Cho mình xin địa chỉ email của giảng viên {ho_ten}?"
        kw2 = [ho_ten.lower(), email.lower()]
        for kw in kw2:
            assert kw in full_db_text_lower, f"GV email keyword '{kw}' not in DB!"
        queries.append({
            "id": f"S1_FAC_{gv_count+1:03d}",
            "stream": "S1",
            "category": "in_db_faculty",
            "query": q2,
            "accepted_providers": ["sqlite_tool", "local"],
            "expected_behavior": "answer_from_database",
            "ground_truth": {
                "intent": "lookup_person",
                "target_table": "nhan_su",
                "entities": [ho_ten],
                "must_include_keywords": kw2
            }
        })
        gv_count += 1

    assert gv_count == 50, f"Faculty queries must be 50, got {gv_count}"

    # 4. Ngành đào tạo (30 câu độc lập)
    # 4 ngành: 7510201 (Cơ khí), 7510202 (Chế tạo máy), 7510203 (Cơ điện tử), 8520103 (Thạc sĩ Cơ khí)
    major_items = [
        ("Khoa Công nghệ Cơ khí hiện đào tạo những ngành đại học chính quy nào?", ["công nghệ kỹ thuật cơ khí", "chế tạo máy", "cơ điện tử"]),
        ("Mã ngành của ngành Công nghệ Kỹ thuật Cơ khí là gì?", ["7510201", "công nghệ kỹ thuật cơ khí"]),
        ("Thời gian đào tạo của ngành Công nghệ Kỹ thuật Cơ khí là mấy năm?", ["4,5 năm", "144 tín chỉ"]),
        ("Ngành Công nghệ Kỹ thuật Chế tạo máy có mã ngành là bao nhiêu?", ["7510202", "chế tạo máy"]),
        ("Thời gian đào tạo ngành Công nghệ Kỹ thuật Chế tạo máy là bao lâu?", ["4,5 năm", "kỹ sư"]),
        ("Mã ngành của ngành Công nghệ Kỹ thuật Cơ điện tử là gì vậy bạn?", ["7510203", "cơ điện tử"]),
        ("Sinh viên tốt nghiệp ngành Cơ điện tử được cấp bằng gì?", ["kỹ sư", "144 tín chỉ"]),
        ("Khoa Cơ khí có đào tạo trình độ Thạc sĩ không và mã ngành là gì?", ["8520103", "thạc sĩ kỹ thuật cơ khí"]),
        ("Thời gian đào tạo trình độ Thạc sĩ Kỹ thuật Cơ khí là bao lâu?", ["thạc sĩ kỹ thuật cơ khí", "1.5 - 2 năm"]),
        ("Mã ngành 7510201 tương ứng với tên ngành đào tạo nào?", ["7510201", "công nghệ kỹ thuật cơ khí"]),
        ("Mã ngành 7510202 là của ngành nào trong khoa Cơ khí?", ["7510202", "chế tạo máy"]),
        ("Mã ngành 7510203 là của ngành kỹ thuật nào?", ["7510203", "cơ điện tử"]),
        ("Mã ngành 8520103 thuộc bậc đào tạo nào của khoa?", ["8520103", "thạc sĩ kỹ thuật cơ khí"]),
        ("Chương trình đào tạo kỹ sư cơ khí chính quy yêu cầu bao nhiêu tín chỉ?", ["công nghệ kỹ thuật cơ khí", "144 tín chỉ"]),
        ("Bằng tốt nghiệp đại học ngành Chế tạo máy cấp loại văn bằng gì?", ["chế tạo máy", "kỹ sư"]),
        ("Ngành Kỹ thuật Cơ điện tử đào tạo trong bao nhiêu năm đại học?", ["cơ điện tử", "4,5 năm"]),
        ("Tên tiếng Anh của ngành Mechanical Engineering Technology là ngành nào?", ["mechanical engineering technology", "công nghệ kỹ thuật cơ khí"]),
        ("Tên tiếng Anh Machine Manufacturing Technology là của ngành nào?", ["machine manufacturing technology", "chế tạo máy"]),
        ("Tên tiếng Anh Mechatronics Engineering Technology là ngành gì?", ["mechatronics engineering technology", "cơ điện tử"]),
        ("Bậc thạc sĩ của khoa Cơ khí có tên tiếng Việt là gì?", ["thạc sĩ", "thạc sĩ kỹ thuật cơ khí"]),
        ("Học ngành 7510201 khi ra trường được nhận bằng kỹ sư hay cử nhân?", ["7510201", "kỹ sư"]),
        ("Học ngành 7510202 sinh viên tích lũy bao nhiêu tín chỉ để tốt nghiệp?", ["7510202", "144 tín chỉ"]),
        ("Học ngành 7510203 sinh viên cần hoàn thành bao nhiêu tín chỉ?", ["7510203", "144 tín chỉ"]),
        ("Khoa có đào tạo ngành Công nghệ Kỹ thuật Cơ khí không?", ["khoa công nghệ cơ khí", "công nghệ kỹ thuật cơ khí"]),
        ("Khoa có ngành Chế tạo máy hệ đại học chính quy không?", ["khoa công nghệ cơ khí", "chế tạo máy"]),
        ("Khoa có đào tạo ngành Kỹ thuật Cơ điện tử không?", ["khoa công nghệ cơ khí", "cơ điện tử"]),
        ("Ngành 7510201 thuộc khoa nào quản lý đào tạo?", ["7510201", "công nghệ kỹ thuật cơ khí"]),
        ("Ngành 7510202 thuộc khoa nào?", ["7510202", "chế tạo máy"]),
        ("Ngành 7510203 thuộc khoa nào?", ["7510203", "cơ điện tử"]),
        ("Khung thời gian đào tạo đại học chính quy của khoa Cơ khí là mấy năm?", ["đại học chính quy", "4,5 năm"]),
    ]
    for i, (q_text, kws) in enumerate(major_items):
        for kw in kws:
            assert kw.lower() in full_db_text_lower, f"Major keyword '{kw}' not in DB!"
        queries.append({
            "id": f"S1_MAJ_{i+1:03d}",
            "stream": "S1",
            "category": "in_db_major",
            "query": q_text,
            "accepted_providers": ["sqlite_tool", "local"],
            "expected_behavior": "answer_from_database",
            "ground_truth": {
                "intent": "lookup_major",
                "target_table": "nganh_dao_tao",
                "must_include_keywords": kws
            }
        })

    # 5. Thủ tục học vụ sinh viên (30 câu độc lập)
    # Dựa đúng vào chức năng ghi nhận của X03.01A: "thủ tục học vụ", "đơn từ", "lịch học", "lịch thi", "giấy tờ sinh viên"
    proc_items = [
        ("Văn phòng Giáo Vụ Khoa Cơ khí có mã phòng là gì?", ["x03.01a", "giáo vụ"]),
        ("Phòng X03.01A tiếp nhận và giải quyết những công việc gì?", ["thủ tục học vụ", "đơn từ"]),
        ("Sinh viên muốn giải quyết các đơn từ học vụ thì đến phòng nào?", ["x03.01a", "giáo vụ"]),
        ("Nơi tiếp nhận thắc mắc về lịch học của sinh viên khoa Cơ khí là phòng nào?", ["x03.01a", "lịch học"]),
        ("Muốn hỏi thông tin về lịch thi học kỳ thì liên hệ phòng nào tại khoa?", ["x03.01a", "lịch thi"]),
        ("Phòng nào tại khoa Cơ khí chịu trách nhiệm cấp giấy tờ cho sinh viên?", ["x03.01a", "giấy tờ sinh viên"]),
        ("Ai là người phụ trách tiếp nhận hồ sơ tại Văn phòng Giáo Vụ X03.01A?", ["x03.01a", "chuyên viên giáo vụ khoa"]),
        ("Văn phòng Giáo Vụ Khoa nằm ở lầu mấy tòa nhà X?", ["lầu 3", "nhà x", "x03.01a"]),
        ("Tên tiếng Anh của Văn phòng Giáo Vụ Khoa Cơ khí là gì?", ["x03.01a", "department secretary office"]),
        ("Chức năng của Văn phòng Giáo Vụ Khoa Cơ khí là gì vậy robot?", ["thủ tục học vụ", "đơn từ", "lịch học", "lịch thi"]),
        ("Nộp đơn hoãn thi hoặc đơn cứu xét học vụ tại phòng nào của khoa?", ["x03.01a", "đơn từ"]),
        ("Sinh viên cần xác nhận giấy tờ học vụ thì gặp ai tại phòng X03.01A?", ["x03.01a", "chuyên viên giáo vụ khoa"]),
        ("Văn phòng Giáo Vụ Khoa Cơ khí nằm cạnh những phòng nào trên Lầu 3?", ["x03.01a", "lầu 3"]),
        ("Để nộp đơn từ liên quan đến học vụ sinh viên khoa Cơ khí đến đâu?", ["x03.01a", "giáo vụ"]),
        ("Phòng X03.01A có giải quyết vấn đề về lịch học cho sinh viên không?", ["x03.01a", "lịch học"]),
        ("Phòng X03.01A có xử lý thắc mắc về lịch thi của sinh viên không?", ["x03.01a", "lịch thi"]),
        ("Muốn xin cấp các loại giấy tờ sinh viên khoa Cơ khí thì đến phòng nào?", ["x03.01a", "giấy tờ sinh viên"]),
        ("Chuyên viên Giáo vụ Khoa làm việc tại phòng có mã số nào?", ["x03.01a", "chuyên viên giáo vụ khoa"]),
        ("Vị trí của Văn phòng Giáo Vụ Khoa Cơ khí ở tòa nhà nào?", ["nhà x", "lầu 3"]),
        ("Phòng X03.01A có tên tiếng Việt đầy đủ là gì?", ["x03.01a", "văn phòng giáo vụ khoa cơ khí"]),
        ("Đơn từ của sinh viên khoa Cơ khí được tiếp nhận tại phòng nào?", ["x03.01a", "đơn từ"]),
        ("Lịch học và lịch thi của khoa Cơ khí do phòng nào hỗ trợ giải đáp?", ["x03.01a", "lịch thi"]),
        ("Địa điểm làm việc của Chuyên viên Giáo vụ Khoa ở đâu?", ["x03.01a", "lầu 3"]),
        ("Tòa nhà X lầu 3 có văn phòng giáo vụ khoa không?", ["x03.01a", "giáo vụ"]),
        ("Sinh viên khoa Cơ khí cần làm thủ tục học vụ thì liên hệ ai?", ["chuyên viên giáo vụ khoa", "x03.01a"]),
        ("Phòng tiếp nhận đơn từ sinh viên khoa Cơ khí là phòng mấy?", ["x03.01a", "đơn từ"]),
        ("Phòng giải đáp lịch thi cho sinh viên khoa Cơ khí là phòng nào?", ["x03.01a", "lịch thi"]),
        ("Phòng giải đáp lịch học cho sinh viên khoa Cơ khí là phòng nào?", ["x03.01a", "lịch học"]),
        ("Giấy tờ sinh viên khoa Cơ khí được cấp phát tại phòng nào?", ["x03.01a", "giấy tờ sinh viên"]),
        ("Chức năng cấp giấy tờ sinh viên thuộc về phòng ban nào của khoa?", ["văn phòng giáo vụ khoa cơ khí", "x03.01a"]),
    ]
    for i, (q_text, kws) in enumerate(proc_items):
        for kw in kws:
            assert kw.lower() in full_db_text_lower, f"Procedure keyword '{kw}' not in DB!"
        queries.append({
            "id": f"S1_PROC_{i+1:03d}",
            "stream": "S1",
            "category": "in_db_procedure",
            "query": q_text,
            "accepted_providers": ["sqlite_tool", "local"],
            "expected_behavior": "answer_from_database",
            "ground_truth": {
                "intent": "procedure_inquiry",
                "target_table": "phong_ban",
                "must_include_keywords": kws
            }
        })

    assert len(queries) == 200, f"S1 count must be 200, got {len(queries)}"
    distinct_set = set(item["query"] for item in queries)
    assert len(distinct_set) == 200, f"S1 queries must be 200 distinct, got {len(distinct_set)}"
    return queries
