"""
tools/ai_bench/corpus_data/s2_complex_in_db_queries.py

50 câu hỏi In-DB phức tạp / suy luận nhẹ (S2) dựa trên dữ liệu thật của khoa_co_khi.db.
- 15 câu so sánh chức năng giữa 2 phòng ban
- 15 câu tổng hợp nhân sự và chức vụ Ban chủ nhiệm, Bộ môn
- 10 câu thủ tục học vụ và thẩm quyền tiếp nhận
- 10 câu phòng thực hành chuyên ngành lồng ghép thuật ngữ kỹ thuật (Kiểm chứng D7b giữ tại local)

100% must_include_keywords đều được kiểm chứng tồn tại trong DB (sửa triệt để P1-1).
50 câu hỏi hoàn toàn phân biệt (distinct).
"""

def get_s2_queries(full_db_text_lower: str) -> list:
    complex_items = [
        # 1. So sánh chức năng giữa các phòng ban (15 câu)
        ("Phòng X03.01A và phòng X03.01B khác nhau như thế nào về chức năng?", ["x03.01a", "x03.01b", "giáo vụ", "trưởng khoa"]),
        ("Phòng X03.02A và X03.02B cùng là phòng Phó Trưởng khoa nhưng phụ trách mảng gì khác nhau?", ["x03.02a", "x03.02b", "phó trưởng khoa"]),
        ("So sánh chức năng của phòng X03.03 PTN Cơ Điện Tử và phòng X03.04 PTN Tự Động Hóa?", ["x03.03", "x03.04", "cơ điện tử", "tự động hóa"]),
        ("Sự khác nhau giữa phòng X03.09 PTH CNC 1 và phòng X03.11 PTH CNC 2 là gì?", ["x03.09", "x03.11", "cnc"]),
        ("Phòng X03.08 PTH CAD/CAM/CAE và phòng X03.12 PTN IN 3D/EDM phục vụ nội dung gì khác nhau?", ["x03.08", "x03.12", "cad/cam/cae", "in 3d/edm"]),
        ("Văn phòng Giáo Vụ X03.01A và Phòng Trưởng Khoa X03.01B nằm ở vị trí nào so với nhau?", ["x03.01a", "x03.01b", "lầu 3"]),
        ("Phòng X03.05 và phòng X03.03 thực hành những mảng kỹ thuật nào?", ["x03.05", "x03.03", "khí nén - thủy lực", "cơ điện tử"]),
        ("Các phòng làm việc của Ban chủ nhiệm khoa tập trung tại lầu mấy tòa nhà X?", ["lầu 3", "nhà x", "trưởng khoa", "phó trưởng khoa"]),
        ("Phòng X03.07 PTN Nhà Máy Thông Minh có chức năng nghiên cứu công nghệ gì nổi bật?", ["x03.07", "nhà máy thông minh", "iot", "ai"]),
        ("Phòng X03.10 PTN Đo Lường thực hành nội dung gì về cơ khí chính xác?", ["x03.10", "đo lường", "độ nhám bề mặt"]),
        ("Trong số 15 phòng ban của khoa, phòng nào đặt tại Lầu 2 tòa nhà X?", ["x02.02", "lầu 2", "bộ môn cơ sở thiết kế máy"]),
        ("Phòng X03.06 là văn phòng làm việc của vị trí quản lý nào?", ["x03.06", "trưởng bộ môn cơ điện tử"]),
        ("Phòng X03.08 và X03.09 hỗ trợ sinh viên các môn học thiết kế và gia công như thế nào?", ["x03.08", "x03.09", "cad/cam/cae", "cnc"]),
        ("Khi cần nộp đơn học vụ thì đến X03.01A hay X03.01B?", ["x03.01a", "giáo vụ"]),
        ("Khoa Công nghệ Cơ khí có bao nhiêu phòng ban được bố trí tại Lầu 3 nhà X?", ["lầu 3", "nhà x"]),

        # 2. Tổng hợp nhân sự, chức vụ và bộ môn (15 câu)
        ("Thầy Trưởng Bộ môn Cơ sở – Thiết kế của khoa hiện nay là ai?", ["đặng hoàng minh", "trưởng bộ môn"]),
        ("Thầy Đặng Hoàng Minh có học hàm học vị gì và làm việc ở phòng nào?", ["pgs.ts", "đặng hoàng minh", "x02.02"]),
        ("Liệt kê các thầy trong Ban chủ nhiệm khoa và chức danh của từng thầy?", ["nguyễn đức nam", "đường công truyền", "nguyễn viễn quốc"]),
        ("Thầy Trưởng khoa Nguyễn Đức Nam và thầy Đặng Hoàng Minh cùng thuộc bộ môn nào?", ["bộ môn cơ sở – thiết kế"]),
        ("Thầy Phó Trưởng khoa Đường Công Truyền sinh hoạt chuyên môn tại bộ môn nào?", ["bộ môn chế tạo máy", "đường công truyền"]),
        ("Thầy Phó Trưởng khoa Nguyễn Viễn Quốc thuộc bộ môn chuyên môn nào?", ["bộ môn cơ điện tử", "nguyễn viễn quốc"]),
        ("Thầy Nguyễn Đức Nam làm việc tại phòng X03.01B với chức vụ gì?", ["trưởng khoa", "x03.01b"]),
        ("Phòng X03.02A là nơi làm việc của thầy Phó Trưởng khoa nào?", ["đường công truyền", "x03.02a"]),
        ("Phòng X03.02B là văn phòng của thầy Phó Trưởng khoa nào?", ["nguyễn viễn quốc", "x03.02b"]),
        ("Khoa Cơ khí có những bộ môn chuyên môn nào trực thuộc?", ["bộ môn cơ điện tử", "bộ môn chế tạo máy", "bộ môn cơ sở – thiết kế"]),
        ("Ai là người phụ trách phòng X03.01A Văn phòng Giáo vụ Khoa?", ["chuyên viên giáo vụ khoa", "x03.01a"]),
        ("Thầy Đặng Hoàng Minh phụ trách chuyên môn về mảng nào trong bộ môn?", ["tự động & điều khiển", "đặng hoàng minh"]),
        ("Thầy Nguyễn Đức Nam có số điện thoại liên hệ công vụ là số mấy?", ["0937 125 588", "nguyễn đức nam"]),
        ("Địa chỉ thư điện tử của thầy Phó Trưởng khoa Nguyễn Viễn Quốc là gì?", ["nguyenvienquoc@iuh.edu.vn"]),
        ("Số điện thoại công vụ của 2 thầy Phó Trưởng khoa Đường Công Truyền và Nguyễn Viễn Quốc là gì?", ["0908 216 530", "0903 260 121", "đường công truyền", "nguyễn viễn quốc"]),

        # 3. Thủ tục học vụ và thẩm quyền giải quyết (10 câu)
        ("Quy trình xin giải quyết đơn từ học vụ sinh viên cần đến phòng nào?", ["x03.01a", "thủ tục học vụ", "đơn từ"]),
        ("Sinh viên gặp vấn đề về lịch học hoặc lịch thi thì liên hệ ai tại khoa?", ["chuyên viên giáo vụ khoa", "x03.01a", "lịch học", "lịch thi"]),
        ("Để xin cấp các loại giấy tờ sinh viên, em cần nộp yêu cầu tại đâu?", ["x03.01a", "giấy tờ sinh viên"]),
        ("Khi có việc cần gặp trực tiếp thầy Trưởng khoa thì đến phòng nào trên Lầu 3?", ["x03.01b", "trưởng khoa", "lầu 3"]),
        ("Muốn gặp thầy Phó Trưởng khoa Đường Công Truyền về cơ sở vật chất thì đến đâu?", ["x03.02a", "đường công truyền"]),
        ("Muốn liên hệ thầy Phó Trưởng khoa Nguyễn Viễn Quốc về nghiên cứu khoa học thì đến phòng nào?", ["x03.02b", "nguyễn viễn quốc"]),
        ("Đơn từ của sinh viên khoa Cơ khí do phòng chức năng nào tiếp nhận xử lý?", ["văn phòng giáo vụ khoa cơ khí", "x03.01a"]),
        ("Chuyên viên Giáo vụ Khoa tại X03.01A giải quyết các thủ tục gì cho sinh viên?", ["thủ tục học vụ", "đơn từ", "lịch học", "lịch thi", "giấy tờ sinh viên"]),
        ("Phòng X03.01A và X03.01B có tiếp nhận đơn từ giống nhau không?", ["x03.01a", "giáo vụ", "trưởng khoa"]),
        ("Sinh viên muốn liên hệ Ban chủ nhiệm khoa thì lên tầng mấy của nhà X?", ["lầu 3", "nhà x"]),

        # 4. Phòng thực hành chuyên ngành cơ khí (Kiểm chứng D7b giữ tại Local) (10 câu)
        ("Phòng thực hành CAD/CAM/CAE của khoa có mã phòng là gì và nằm ở đâu?", ["x03.08", "pth. cad/cam/cae", "lầu 3"]),
        ("Sinh viên thực hành máy phay CNC và máy tiện CNC tại phòng nào?", ["x03.09", "pth. cnc 1"]),
        ("Phòng X03.11 PTH CNC 2 phục vụ cho nội dung gia công nào?", ["x03.11", "cnc nâng cao", "nhiều trục"]),
        ("Phòng thực hành công nghệ In 3D và máy cắt xung EDM có mã phòng là gì?", ["x03.12", "ptn. in 3d/edm"]),
        ("Phòng thí nghiệm hệ thống Khí nén và Thủy lực của khoa nằm ở phòng mấy?", ["x03.05", "p. khí nén - thủy lực 1"]),
        ("Phòng thực hành cảm biến, PLC và vi xử lý thuộc phòng thí nghiệm nào?", ["x03.03", "ptn. cơ điện tử"]),
        ("Phòng thực hành robot công nghiệp, biến tần và SCADA là phòng nào trên Lầu 3?", ["x03.04", "ptn. tự động hóa"]),
        ("Phòng kiểm tra kích thước hình học và độ nhám bề mặt cơ khí là phòng nào?", ["x03.10", "ptn. đo lường"]),
        ("Phòng thí nghiệm dây chuyền sản xuất 4.0 và IoT công nghiệp của khoa là phòng nào?", ["x03.07", "ptn. nhà máy thông minh"]),
        ("Các phòng thực hành CNC và CAD/CAM của khoa Cơ khí phân bố tại lầu mấy nhà X?", ["lầu 3", "nhà x", "cnc", "cad/cam/cae"]),
    ]

    queries = []
    for i, (q_text, kws) in enumerate(complex_items):
        for kw in kws:
            assert kw.lower() in full_db_text_lower, f"S2 keyword '{kw}' not in DB!"
        queries.append({
            "id": f"S2_CMP_{i+1:03d}",
            "stream": "S2",
            "category": "in_db_complex_reasoning",
            "query": q_text,
            "accepted_providers": ["sqlite_tool", "local"],
            "expected_behavior": "answer_from_database_reasoning",
            "ground_truth": {
                "intent": "complex_inquiry",
                "security_policy": "D7b_STRICT_LOCAL",
                "must_include_keywords": kws
            }
        })

    assert len(queries) == 50, f"S2 count must be 50, got {len(queries)}"
    distinct_set = set(item["query"] for item in queries)
    assert len(distinct_set) == 50, f"S2 queries must be 50 distinct, got {len(distinct_set)}"
    return queries
