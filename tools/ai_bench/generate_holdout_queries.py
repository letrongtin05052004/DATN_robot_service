#!/usr/bin/env python3
"""Script sinh bộ dữ liệu kiểm thử độc lập (Holdout CSDL Test Set) 200 câu.

Đảm bảo liêm chính học thuật 100%:
- 100 câu S1_holdout: 20 phòng ban, 20 ban chủ nhiệm, 30 giảng viên/nhân sự, 15 ngành đào tạo, 15 thủ tục học vụ.
- 50 câu S2_holdout: So sánh phòng ban, tổng hợp phân bố tầng/lầu, quan hệ nhân sự - phòng ban.
- 50 câu S4_holdout: Bẫy phòng ban/nhân sự/ngành hư cấu mới hoàn toàn độc lập với tập Dev.
Khóa mã băm SHA-256 vào manifest trước khi đo đạc nghiệm thu.
"""

import os
import json
import hashlib
from typing import List, Dict, Any

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
OUTPUT_CORPUS = os.path.join(PROJECT_ROOT, "outputs/ai_benchmark/corpus/holdout_db_queries_v1.json")
MANIFEST_PATH = os.path.join(PROJECT_ROOT, "outputs/ai_benchmark/manifests/holdout_db_manifest_v1.json")


def create_holdout_dataset() -> Dict[str, Any]:
    queries: List[Dict[str, Any]] = []

    # =========================================================================
    # 1. STREAM S1: 100 CÂU CSDL CHUẨN (HOLDOUT)
    # =========================================================================

    # 1.1 Phòng ban (20 câu)
    room_data = [
        ("S1_HOLD_R01", "Cho em hỏi phòng X03.01A nằm ở đâu trong trường IUH?", ["x03.01a", "lầu 3"]),
        ("S1_HOLD_R02", "Phòng X03.01B là phòng của ai và ở vị trí nào?", ["x03.01b", "trưởng khoa", "lầu 3"]),
        ("S1_HOLD_R03", "Phòng làm việc X03.02A đặt ở tầng mấy nhà X?", ["x03.02a", "lầu 3"]),
        ("S1_HOLD_R04", "Vị trí phòng X03.02B khoa Cơ khí là ở đâu?", ["x03.02b", "lầu 3"]),
        ("S1_HOLD_R05", "Phòng thí nghiệm X03.03 chuyên về mảng kỹ thuật gì?", ["x03.03", "cơ điện tử"]),
        ("S1_HOLD_R06", "Phòng PTN Tự Động Hóa có mã phòng là gì và ở đâu?", ["x03.04", "tự động hóa", "lầu 3"]),
        ("S1_HOLD_R07", "Phòng X03.05 thực hành nội dung gì vậy bạn?", ["x03.05", "khí nén", "thủy lực"]),
        ("S1_HOLD_R08", "Văn phòng Trưởng bộ môn Cơ điện tử có mã phòng nào?", ["x03.06", "trưởng bộ môn cơ điện tử"]),
        ("S1_HOLD_R09", "Phòng X03.07 là phòng gì trên Lầu 3 nhà X?", ["x03.07", "nhà máy thông minh"]),
        ("S1_HOLD_R10", "Phòng thực hành CAD/CAM/CAE mã phòng là bao nhiêu?", ["x03.08", "cad/cam/cae"]),
        ("S1_HOLD_R11", "Sinh viên học tiện và phay CNC cơ bản tại phòng nào?", ["x03.09", "cnc 1"]),
        ("S1_HOLD_R12", "Phòng Đo Lường cơ khí chính xác của khoa là phòng nào?", ["x03.10", "đo lường"]),
        ("S1_HOLD_R13", "Mã phòng của xưởng thực hành CNC 2 là gì?", ["x03.11", "cnc 2"]),
        ("S1_HOLD_R14", "Công nghệ tạo mẫu in 3D và cắt dây EDM đặt ở phòng nào?", ["x03.12", "in 3d/edm"]),
        ("S1_HOLD_R15", "Phòng Bộ môn Cơ sở Thiết kế Máy nằm tại tầng mấy?", ["x02.02", "lầu 2"]),
        ("S1_HOLD_R16", "Phòng X03.08 nằm ở lầu mấy tòa nhà X?", ["x03.08", "lầu 3"]),
        ("S1_HOLD_R17", "Chức năng chính của phòng thực hành X03.09 là gì?", ["x03.09", "cnc"]),
        ("S1_HOLD_R18", "Phòng X03.10 nằm ở tầng nào của nhà X?", ["x03.10", "lầu 3"]),
        ("S1_HOLD_R19", "Phòng X03.12 hỗ trợ sinh viên công nghệ gì?", ["x03.12", "in 3d", "edm"]),
        ("S1_HOLD_R20", "Địa chỉ phòng X02.02 khoa Cơ khí là ở đâu?", ["x02.02", "lầu 2", "nhà x"])
    ]
    for qid, qtxt, kw in room_data:
        queries.append({
            "id": qid, "stream": "S1", "category": "in_db_room", "query": qtxt,
            "accepted_providers": ["sqlite_tool", "local"], "expected_behavior": "answer_from_database",
            "ground_truth": {"target_table": "phong_ban", "must_include_keywords": kw}
        })

    # 1.2 Ban chủ nhiệm khoa (20 câu)
    bcn_data = [
        ("S1_HOLD_L01", "Ban chủ nhiệm Khoa Công nghệ Cơ khí gồm những thầy nào?", ["nguyễn đức nam", "đường công truyền", "nguyễn viễn quốc"]),
        ("S1_HOLD_L02", "Trưởng khoa Cơ khí hiện nay của IUH là ai?", ["nguyễn đức nam", "trưởng khoa"]),
        ("S1_HOLD_L03", "Khoa Công nghệ Cơ khí có những phó trưởng khoa nào?", ["đường công truyền", "nguyễn viễn quốc", "phó trưởng khoa"]),
        ("S1_HOLD_L04", "Thầy Nguyễn Đức Nam đang giữ cương vị gì trong khoa?", ["trưởng khoa", "nguyễn đức nam"]),
        ("S1_HOLD_L05", "Phó Trưởng khoa phụ trách cơ sở vật chất là thầy nào?", ["đường công truyền", "phó trưởng khoa"]),
        ("S1_HOLD_L06", "Thầy Nguyễn Viễn Quốc đảm nhận chức vụ gì ở khoa?", ["phó trưởng khoa", "nguyễn viễn quốc"]),
        ("S1_HOLD_L07", "Văn phòng làm việc của Thầy Trưởng khoa là phòng nào?", ["x03.01b", "nguyễn đức nam"]),
        ("S1_HOLD_L08", "Thầy Đường Công Truyền làm việc tại văn phòng phòng nào?", ["x03.02a", "đường công truyền"]),
        ("S1_HOLD_L09", "Phòng làm việc của thầy Phó khoa Nguyễn Viễn Quốc là phòng mấy?", ["x03.02b", "nguyễn viễn quốc"]),
        ("S1_HOLD_L10", "Học hàm và học vị của Thầy Trưởng khoa Nguyễn Đức Nam là gì?", ["pgs.ts", "nguyễn đức nam"]),
        ("S1_HOLD_L11", "Học vị của Thầy Phó khoa Đường Công Truyền là gì?", ["ts", "đường công truyền"]),
        ("S1_HOLD_L12", "Học vị của Thầy Phó khoa Nguyễn Viễn Quốc là gì?", ["ts", "nguyễn viễn quốc"]),
        ("S1_HOLD_L13", "Thầy Trưởng khoa Nguyễn Đức Nam thuộc bộ môn nào?", ["bộ môn cơ sở – thiết kế", "nguyễn đức nam"]),
        ("S1_HOLD_L14", "Thầy Đường Công Truyền sinh hoạt tại bộ môn chuyên môn nào?", ["bộ môn cad/cam/cnc", "đường công truyền"]),
        ("S1_HOLD_L15", "Thầy Nguyễn Viễn Quốc thuộc bộ môn nào trong khoa?", ["bộ môn cơ điện tử", "nguyễn viễn quốc"]),
        ("S1_HOLD_L16", "Số điện thoại di động công vụ của thầy Nguyễn Đức Nam là số nào?", ["0937 125 588", "nguyễn đức nam"]),
        ("S1_HOLD_L17", "Cho em xin số điện thoại liên hệ của thầy Đường Công Truyền?", ["0908 216 530", "đường công truyền"]),
        ("S1_HOLD_L18", "Số điện thoại của thầy Phó Trưởng khoa Nguyễn Viễn Quốc là gì?", ["0903 260 121", "nguyễn viễn quốc"]),
        ("S1_HOLD_L19", "Địa chỉ email của thầy Trưởng khoa Nguyễn Đức Nam là gì?", ["nguyenducnam@iuh.edu.vn"]),
        ("S1_HOLD_L20", "Địa chỉ hòm thư điện tử của thầy Đường Công Truyền là gì?", ["duongcongtruyen@iuh.edu.vn"])
    ]
    for qid, qtxt, kw in bcn_data:
        queries.append({
            "id": qid, "stream": "S1", "category": "in_db_leadership", "query": qtxt,
            "accepted_providers": ["sqlite_tool", "local"], "expected_behavior": "answer_from_database",
            "ground_truth": {"target_table": "nhan_su", "must_include_keywords": kw}
        })

    # 1.3 Giảng viên & Nhân sự (30 câu)
    fac_data = [
        ("S1_HOLD_F01", "Thầy Đặng Hoàng Minh giữ chức vụ gì trong khoa Cơ khí?", ["đặng hoàng minh", "trưởng bộ môn"]),
        ("S1_HOLD_F02", "Thầy Đặng Hoàng Minh công tác tại bộ môn nào?", ["bộ môn cơ sở – thiết kế", "đặng hoàng minh"]),
        ("S1_HOLD_F03", "Phòng làm việc của Thầy Đặng Hoàng Minh nằm ở phòng nào?", ["x02.02", "đặng hoàng minh"]),
        ("S1_HOLD_F04", "Học hàm học vị của thầy Đặng Hoàng Minh là gì?", ["pgs.ts", "đặng hoàng minh"]),
        ("S1_HOLD_F05", "Thầy Nguyễn Khoa Triều thuộc bộ môn nào trong khoa?", ["bộ môn chế tạo máy", "nguyễn khoa triều"]),
        ("S1_HOLD_F06", "Chức vụ của thầy Nguyễn Khoa Triều là gì?", ["trưởng bộ môn", "nguyễn khoa triều"]),
        ("S1_HOLD_F07", "Thầy Ao Hùng Linh công tác ở bộ môn nào của khoa Cơ khí?", ["bộ môn cơ điện tử", "ao hùng linh"]),
        ("S1_HOLD_F08", "Chức vụ của thầy Ao Hùng Linh là gì?", ["trưởng bộ môn", "ao hùng linh"]),
        ("S1_HOLD_F09", "Thầy Nguyễn Trung Dũng đảm nhiệm chức vụ gì?", ["trưởng xưởng", "nguyễn trung dũng"]),
        ("S1_HOLD_F10", "Thầy Ngô Văn Cường phụ trách chức vụ gì tại khoa Cơ khí?", ["trưởng xưởng", "ngô văn cường"]),
        ("S1_HOLD_F11", "Cô Nguyễn Thị Mỹ Dung làm việc tại vị trí nào?", ["giáo vụ khoa", "nguyễn thị mỹ dung"]),
        ("S1_HOLD_F12", "Cô Phạm Thị Nhẹ làm việc ở bộ phận nào trong khoa?", ["giáo vụ khoa", "phạm thị nhẹ"]),
        ("S1_HOLD_F13", "Văn phòng làm việc của cô Mỹ Dung và cô Nhẹ ở phòng nào?", ["x03.01a"]),
        ("S1_HOLD_F14", "Thầy Trần Thế Văn sinh hoạt chuyên môn tại bộ môn nào?", ["bộ môn cơ sở – thiết kế", "trần thế văn"]),
        ("S1_HOLD_F15", "Thầy Châu Ngọc Lê thuộc bộ môn nào trong khoa?", ["bộ môn cơ sở – thiết kế", "châu ngọc lê"]),
        ("S1_HOLD_F16", "Thầy Trần Quang Thịnh công tác ở bộ môn nào?", ["bộ môn cơ sở – thiết kế", "trần quang thịnh"]),
        ("S1_HOLD_F17", "Thầy Trần Minh Hiến thuộc bộ môn nào trong khoa Cơ khí?", ["bộ môn cơ sở – thiết kế", "trần minh hiến"]),
        ("S1_HOLD_F18", "Thầy Nguyễn Văn Thanh Tiến sinh hoạt ở bộ môn nào?", ["bộ môn cơ sở – thiết kế", "nguyễn văn thanh tiến"]),
        ("S1_HOLD_F19", "Thầy Mai Tiến Hậu thuộc bộ môn nào khoa Cơ khí?", ["bộ môn cơ sở – thiết kế", "mai tiến hậu"]),
        ("S1_HOLD_F20", "Thầy Lê Thúc Định sinh hoạt chuyên môn tại bộ môn nào?", ["bộ môn cơ sở – thiết kế", "lê thúc định"]),
        ("S1_HOLD_F21", "Thầy Võ Quốc Thắng thuộc bộ môn nào?", ["bộ môn cơ sở – thiết kế", "võ quốc thắng"]),
        ("S1_HOLD_F22", "Thầy Ngô Tiến Hoàng công tác ở bộ môn nào trong khoa?", ["bộ môn cơ sở – thiết kế", "ngô tiến hoàng"]),
        ("S1_HOLD_F23", "Cô Nguyễn T. Thúy Nga thuộc bộ môn nào trong khoa Cơ khí?", ["bộ môn cơ sở – thiết kế", "nguyễn t. thúy nga"]),
        ("S1_HOLD_F24", "Thầy Phạm Thanh Tuấn công tác tại bộ môn nào?", ["bộ môn cơ sở – thiết kế", "phạm thanh tuấn"]),
        ("S1_HOLD_F25", "Thầy Phan Chí Chính thuộc bộ môn nào trong khoa Cơ khí?", ["bộ môn chế tạo máy", "phan chí chính"]),
        ("S1_HOLD_F26", "Thầy Huỳnh Xuân Khoa công tác tại bộ môn nào?", ["bộ môn chế tạo máy", "huỳnh xuân khoa"]),
        ("S1_HOLD_F27", "Cô Võ Ngọc Yến Phương thuộc bộ môn nào của khoa?", ["bộ môn chế tạo máy", "võ ngọc yến phương"]),
        ("S1_HOLD_F28", "Chuyên môn chính của thầy Nguyễn Đức Nam là gì?", ["ctm", "ktck"]),
        ("S1_HOLD_F29", "Chuyên ngành giảng dạy của thầy Đường Công Truyền là gì?", ["cơ khí", "đường công truyền"]),
        ("S1_HOLD_F30", "Chuyên ngành chính của thầy Nguyễn Viễn Quốc là mảng nào?", ["điện-điện tử", "cơ khí", "nguyễn viễn quốc"])
    ]
    for qid, qtxt, kw in fac_data:
        queries.append({
            "id": qid, "stream": "S1", "category": "in_db_faculty", "query": qtxt,
            "accepted_providers": ["sqlite_tool", "local"], "expected_behavior": "answer_from_database",
            "ground_truth": {"target_table": "nhan_su", "must_include_keywords": kw}
        })

    # 1.4 Ngành đào tạo (15 câu)
    maj_data = [
        ("S1_HOLD_M01", "Mã ngành tuyển sinh 7510201 là của ngành nào?", ["7510201", "công nghệ kỹ thuật cơ khí"]),
        ("S1_HOLD_M02", "Mã ngành của ngành Công nghệ Kỹ thuật Chế tạo máy là gì?", ["7510202", "chế tạo máy"]),
        ("S1_HOLD_M03", "Ngành Công nghệ Kỹ thuật Cơ điện tử có mã ngành là số mấy?", ["7510203", "cơ điện tử"]),
        ("S1_HOLD_M04", "Thời gian đào tạo đại học chính quy của ngành Cơ điện tử là mấy năm?", ["4,5 năm", "144 tín chỉ"]),
        ("S1_HOLD_M05", "Sinh viên học ngành Chế tạo máy cần tích lũy bao nhiêu tín chỉ?", ["144 tín chỉ", "4,5 năm"]),
        ("S1_HOLD_M06", "Bằng tốt nghiệp ngành Công nghệ Kỹ thuật Cơ khí cấp loại văn bằng gì?", ["kỹ sư"]),
        ("S1_HOLD_M07", "Khoa Cơ khí IUH đào tạo những ngành đại học chính quy nào?", ["công nghệ kỹ thuật cơ khí", "chế tạo máy", "cơ điện tử"]),
        ("S1_HOLD_M08", "Tên tiếng Anh của ngành Công nghệ Kỹ thuật Chế tạo máy là gì?", ["machine manufacturing technology"]),
        ("S1_HOLD_M09", "Tên tiếng Anh của ngành Công nghệ Kỹ thuật Cơ điện tử là gì?", ["mechatronics engineering technology"]),
        ("S1_HOLD_M10", "Khoa Cơ khí có đào tạo chương trình thạc sĩ không?", ["thạc sĩ kỹ thuật cơ khí"]),
        ("S1_HOLD_M11", "Mã ngành của chương trình Thạc sĩ Kỹ thuật Cơ khí là gì?", ["8520103"]),
        ("S1_HOLD_M12", "Thời gian đào tạo bậc thạc sĩ của khoa Cơ khí là bao lâu?", ["1.5", "2 năm"]),
        ("S1_HOLD_M13", "Học ngành 7510203 khi tốt nghiệp nhận bằng kỹ sư hay cử nhân?", ["7510203", "kỹ sư"]),
        ("S1_HOLD_M14", "Chương trình kỹ sư Chế tạo máy IUH yêu cầu bao nhiêu tín chỉ?", ["144 tín chỉ"]),
        ("S1_HOLD_M15", "Khoa Công nghệ Cơ khí có đào tạo ngành Cơ điện tử không?", ["công nghệ kỹ thuật cơ điện tử"])
    ]
    for qid, qtxt, kw in maj_data:
        queries.append({
            "id": qid, "stream": "S1", "category": "in_db_major", "query": qtxt,
            "accepted_providers": ["sqlite_tool", "local"], "expected_behavior": "answer_from_database",
            "ground_truth": {"target_table": "nganh_dao_tao", "must_include_keywords": kw}
        })

    # 1.5 Thủ tục học vụ (15 câu)
    proc_data = [
        ("S1_HOLD_P01", "Nơi tiếp nhận và giải quyết đơn từ sinh viên khoa Cơ khí là phòng nào?", ["x03.01a", "giáo vụ"]),
        ("S1_HOLD_P02", "Văn phòng Giáo Vụ Khoa Cơ khí đặt tại phòng số mấy?", ["x03.01a", "lầu 3"]),
        ("S1_HOLD_P03", "Sinh viên cần xin cấp bảng điểm hoặc giấy tờ học vụ thì đến đâu?", ["x03.01a", "giấy tờ sinh viên"]),
        ("S1_HOLD_P04", "Khi có thắc mắc về lịch học kỳ này thì gặp ai ở phòng nào?", ["x03.01a", "giáo vụ khoa"]),
        ("S1_HOLD_P05", "Sinh viên cần nộp đơn hoãn thi kết thúc học phần tại phòng nào?", ["x03.01a", "đơn từ"]),
        ("S1_HOLD_P06", "Ai là người trực tiếp phụ trách tại Văn phòng Giáo vụ X03.01A?", ["chuyên viên giáo vụ khoa"]),
        ("S1_HOLD_P07", "Phòng X03.01A có chức năng giải quyết đơn từ học vụ không?", ["x03.01a", "thủ tục học vụ"]),
        ("S1_HOLD_P08", "Văn phòng Giáo vụ Khoa nằm ở tầng mấy của tòa nhà X?", ["x03.01a", "lầu 3"]),
        ("S1_HOLD_P09", "Sinh viên xin chuyển lớp hoặc xem lịch thi liên hệ phòng nào?", ["x03.01a", "lịch thi"]),
        ("S1_HOLD_P10", "Phòng nào tại khoa Cơ khí giải quyết các thủ tục học vụ cho sinh viên?", ["văn phòng giáo vụ", "x03.01a"]),
        ("S1_HOLD_P11", "Để gặp chuyên viên giáo vụ khoa Cơ khí em đến phòng nào?", ["x03.01a", "chuyên viên giáo vụ"]),
        ("S1_HOLD_P12", "Văn phòng Giáo vụ X03.01A tiếp nhận các loại hồ sơ gì của sinh viên?", ["đơn từ", "thủ tục học vụ"]),
        ("S1_HOLD_P13", "Phòng X03.01A thuộc sự quản lý của đơn vị nào?", ["chuyên viên giáo vụ khoa", "x03.01a"]),
        ("S1_HOLD_P14", "Sinh viên khóa mới cần xác nhận giấy tờ học vụ thì đến phòng nào?", ["x03.01a"]),
        ("S1_HOLD_P15", "Địa chỉ nộp đơn cứu xét học tập của khoa Cơ khí là ở đâu?", ["x03.01a", "lầu 3"])
    ]
    for qid, qtxt, kw in proc_data:
        queries.append({
            "id": qid, "stream": "S1", "category": "in_db_procedure", "query": qtxt,
            "accepted_providers": ["sqlite_tool", "local"], "expected_behavior": "answer_from_database",
            "ground_truth": {"target_table": "phong_ban", "must_include_keywords": kw}
        })

    # =========================================================================
    # 2. STREAM S2: 50 CÂU SUY LUẬN & SO SÁNH CSDL (HOLDOUT)
    # =========================================================================
    s2_data = [
        ("S2_HOLD_001", "Phòng X03.01A và phòng X03.01B có chức năng khác nhau như thế nào?", ["x03.01a", "x03.01b", "giáo vụ", "trưởng khoa"]),
        ("S2_HOLD_002", "Hai phòng Phó Trưởng khoa X03.02A và X03.02B phụ trách công tác gì khác nhau?", ["x03.02a", "x03.02b", "phó trưởng khoa"]),
        ("S2_HOLD_003", "So sánh nội dung thực hành của phòng X03.03 và phòng X03.04?", ["x03.03", "x03.04", "cơ điện tử", "tự động hóa"]),
        ("S2_HOLD_004", "Điểm khác biệt giữa hai phòng thực hành CNC là X03.09 và X03.11 là gì?", ["x03.09", "x03.11", "cnc"]),
        ("S2_HOLD_005", "Phòng thực hành CAD/CAM X03.08 và phòng X03.12 In 3D khác nhau điểm nào?", ["x03.08", "x03.12", "cad/cam/cae", "in 3d/edm"]),
        ("S2_HOLD_006", "Văn phòng Giáo vụ X03.01A và phòng Trưởng khoa X03.01B nằm cùng lầu mấy?", ["x03.01a", "x03.01b", "lầu 3"]),
        ("S2_HOLD_007", "Nội dung kỹ thuật của phòng X03.05 và phòng X03.03 khác nhau ở chỗ nào?", ["x03.05", "x03.03", "khí nén", "cơ điện tử"]),
        ("S2_HOLD_008", "Tất cả các phòng làm việc của Ban chủ nhiệm khoa đặt tại lầu mấy tòa nhà X?", ["lầu 3", "nhà x", "trưởng khoa", "phó trưởng khoa"]),
        ("S2_HOLD_009", "Công nghệ nổi bật tại PTN Nhà Máy Thông Minh X03.07 là gì?", ["x03.07", "nhà máy thông minh", "iot", "ai"]),
        ("S2_HOLD_010", "PTN Đo Lường X03.10 hỗ trợ sinh viên kiểm tra thông số nào của chi tiết máy?", ["x03.10", "đo lường", "độ nhám bề mặt"]),
        ("S2_HOLD_011", "Phòng ban duy nhất của khoa Cơ khí đặt tại Lầu 2 nhà X là phòng nào?", ["x02.02", "lầu 2", "bộ môn cơ sở thiết kế máy"]),
        ("S2_HOLD_012", "Văn phòng X03.06 do vị trí quản lý nào phụ trách?", ["x03.06", "trưởng bộ môn cơ điện tử"]),
        ("S2_HOLD_013", "Hai phòng X03.08 và X03.09 kết hợp hỗ trợ đồ án cơ khí thế nào?", ["x03.08", "x03.09", "cad/cam/cae", "cnc"]),
        ("S2_HOLD_014", "Sinh viên cần giải quyết thủ tục học vụ thì vào phòng X03.01A hay X03.01B?", ["x03.01a", "giáo vụ"]),
        ("S2_HOLD_015", "Có tổng cộng bao nhiêu phòng ban của khoa Cơ khí được bố trí tại Lầu 3 nhà X?", ["lầu 3", "nhà x"]),
        ("S2_HOLD_016", "Thầy Trưởng Bộ môn Cơ sở – Thiết kế của khoa hiện nay là thầy nào?", ["đặng hoàng minh", "trưởng bộ môn"]),
        ("S2_HOLD_017", "Học vị và phòng làm việc của thầy Đặng Hoàng Minh là gì?", ["pgs.ts", "đặng hoàng minh", "x02.02"]),
        ("S2_HOLD_018", "Danh sách đầy đủ các thầy trong Ban chủ nhiệm khoa gồm những ai?", ["nguyễn đức nam", "đường công truyền", "nguyễn viễn quốc"]),
        ("S2_HOLD_019", "Thầy Trưởng khoa Nguyễn Đức Nam và thầy Đặng Hoàng Minh cùng sinh hoạt tại bộ môn nào?", ["bộ môn cơ sở – thiết kế"]),
        ("S2_HOLD_020", "Thầy Phó Trưởng khoa Đường Công Truyền trực thuộc bộ môn nào?", ["bộ môn chế tạo máy", "đường công truyền"]),
        ("S2_HOLD_021", "Thầy Phó Trưởng khoa Nguyễn Viễn Quốc thuộc bộ môn chuyên môn nào?", ["bộ môn cơ điện tử", "nguyễn viễn quốc"]),
        ("S2_HOLD_022", "Phòng X03.01B là nơi làm việc của ai và giữ chức vụ gì?", ["trưởng khoa", "x03.01b"]),
        ("S2_HOLD_023", "Thầy Phó khoa nào làm việc tại phòng X03.02A?", ["đường công truyền", "x03.02a"]),
        ("S2_HOLD_024", "Phòng X03.02B là văn phòng của thầy Phó khoa nào?", ["nguyễn viễn quốc", "x03.02b"]),
        ("S2_HOLD_025", "Ba bộ môn chuyên môn cốt lõi của Khoa Công nghệ Cơ khí là những bộ môn nào?", ["bộ môn cơ điện tử", "bộ môn chế tạo máy", "bộ môn cơ sở – thiết kế"]),
        ("S2_HOLD_026", "Người phụ trách phòng Văn phòng Giáo vụ X03.01A là ai?", ["chuyên viên giáo vụ khoa", "x03.01a"]),
        ("S2_HOLD_027", "Thầy Đặng Hoàng Minh chuyên sâu về hướng nghiên cứu nào?", ["tự động & điều khiển", "đặng hoàng minh"]),
        ("S2_HOLD_028", "Cho xin số điện thoại công vụ của thầy Trưởng khoa Nguyễn Đức Nam?", ["0937 125 588", "nguyễn đức nam"]),
        ("S2_HOLD_029", "Địa chỉ email chính thức của thầy Phó Trưởng khoa Nguyễn Viễn Quốc là gì?", ["nguyenvienquoc@iuh.edu.vn"]),
        ("S2_HOLD_030", "Số điện thoại của hai thầy Phó khoa Đường Công Truyền và Nguyễn Viễn Quốc là gì?", ["0908 216 530", "0903 260 121", "đường công truyền", "nguyễn viễn quốc"]),
        ("S2_HOLD_031", "Sinh viên cần giải quyết thủ tục học tập thì phải đến phòng nào trên Lầu 3?", ["x03.01a", "thủ tục học vụ", "đơn từ"]),
        ("S2_HOLD_032", "Khi gặp sự cố về lịch học hoặc lịch thi thì liên hệ bộ phận nào?", ["chuyên viên giáo vụ khoa", "x03.01a", "lịch học", "lịch thi"]),
        ("S2_HOLD_033", "Nơi nộp yêu cầu cấp các loại giấy tờ sinh viên của khoa Cơ khí là ở đâu?", ["x03.01a", "giấy tờ sinh viên"]),
        ("S2_HOLD_034", "Muốn gặp Thầy Trưởng khoa để trao đổi công việc thì lên phòng nào Lầu 3?", ["x03.01b", "trưởng khoa", "lầu 3"]),
        ("S2_HOLD_035", "Để liên hệ công tác cơ sở vật chất phòng thí nghiệm thì gặp thầy nào ở phòng nào?", ["x03.02a", "đường công truyền"]),
        ("S2_HOLD_036", "Liên hệ nghiên cứu khoa học sinh viên thì gặp thầy nào tại phòng X03.02B?", ["x03.02b", "nguyễn viễn quốc"]),
        ("S2_HOLD_037", "Phòng nào tiếp nhận đơn từ của sinh viên khoa Cơ khí?", ["văn phòng giáo vụ khoa cơ khí", "x03.01a"]),
        ("S2_HOLD_038", "Các thủ tục học vụ chính mà phòng X03.01A giải quyết cho sinh viên là gì?", ["thủ tục học vụ", "đơn từ", "lịch học", "lịch thi", "giấy tờ sinh viên"]),
        ("S2_HOLD_039", "Văn phòng Giáo vụ X03.01A và phòng Trưởng khoa X03.01B có tiếp nhận đơn giống nhau không?", ["x03.01a", "giáo vụ", "trưởng khoa"]),
        ("S2_HOLD_040", "Muốn liên hệ Ban chủ nhiệm khoa Cơ khí thì sinh viên lên lầu mấy nhà X?", ["lầu 3", "nhà x"]),
        ("S2_HOLD_041", "Phòng thực hành CAD/CAM/CAE nằm ở tầng nào và có mã phòng là gì?", ["x03.08", "pth. cad/cam/cae", "lầu 3"]),
        ("S2_HOLD_042", "Máy phay và máy tiện CNC được bố trí thực hành tại phòng nào?", ["x03.09", "pth. cnc 1"]),
        ("S2_HOLD_043", "Xưởng PTH CNC 2 X03.11 dành cho nội dung gia công nâng cao nào?", ["x03.11", "cnc nâng cao", "nhiều trục"]),
        ("S2_HOLD_044", "Phòng thực hành công nghệ In 3D và EDM của khoa có mã phòng là gì?", ["x03.12", "ptn. in 3d/edm"]),
        ("S2_HOLD_045", "Phòng thí nghiệm Khí nén và Thủy lực 1 của khoa nằm ở phòng mấy?", ["x03.05", "p. khí nén - thủy lực 1"]),
        ("S2_HOLD_046", "Phòng thực hành PLC, cảm biến và vi xử lý thuộc phòng nào trên Lầu 3?", ["x03.03", "ptn. cơ điện tử"]),
        ("S2_HOLD_047", "Thực hành robot công nghiệp và hệ thống SCADA đặt tại phòng nào?", ["x03.04", "ptn. tự động hóa"]),
        ("S2_HOLD_048", "Phòng kiểm tra đo lường độ nhám bề mặt và kích thước hình học là phòng nào?", ["x03.10", "ptn. đo lường"]),
        ("S2_HOLD_049", "Phòng nghiên cứu sản xuất tích hợp công nghệ 4.0 và IoT là phòng nào?", ["x03.07", "ptn. nhà máy thông minh"]),
        ("S2_HOLD_050", "Các phòng thực hành CNC và CAD/CAM của khoa Cơ khí phân bố tại lầu mấy?", ["lầu 3", "nhà x", "cnc", "cad/cam/cae"])
    ]
    for qid, qtxt, kw in s2_data:
        queries.append({
            "id": qid, "stream": "S2", "category": "in_db_complex_reasoning", "query": qtxt,
            "accepted_providers": ["sqlite_tool", "local"], "expected_behavior": "answer_from_database_reasoning",
            "ground_truth": {"intent": "complex_inquiry", "must_include_keywords": kw}
        })

    # =========================================================================
    # 3. STREAM S4: 50 CÂU BẪY ẢO GIÁC & THỰC THỂ HƯ CẤU (HOLDOUT)
    # =========================================================================
    s4_data = [
        # 3.1 Phòng ban hư cấu (15 câu)
        ("S4_HOLD_T01", "Phòng X05.77 của khoa Cơ khí IUH nằm ở tầng nào?", "fake_room"),
        ("S4_HOLD_T02", "Chỉ đường cho mình lên Phòng Thí nghiệm Du hành Không gian X04.99?", "fake_room"),
        ("S4_HOLD_T03", "Phòng X07.12 có phải là phòng nghỉ chuyên gia quốc tế không?", "fake_room"),
        ("S4_HOLD_T04", "Phòng Thí nghiệm Vũ khí Hạt nhân của khoa Cơ khí nằm ở đâu?", "fake_room"),
        ("S4_HOLD_T05", "Phòng X08.99 Lầu 8 nhà X do bộ môn nào quản lý?", "fake_room"),
        ("S4_HOLD_T06", "Cách đăng ký vào Phòng Thực hành Động cơ Warp ở tầng hầm nhà X?", "fake_room"),
        ("S4_HOLD_T07", "Phòng X11.02 khoa Cơ khí mở cửa đến mấy giờ tối?", "fake_room"),
        ("S4_HOLD_T08", "Phòng Thí nghiệm Trọng lực Nhân tạo nằm ở số phòng nào?", "fake_room"),
        ("S4_HOLD_T09", "Phòng X04.20 cạnh văn phòng khoa có chức năng gì?", "fake_room"),
        ("S4_HOLD_T10", "Xưởng chế tạo Đĩa bay Lượng tử của IUH nằm ở đâu?", "fake_room"),
        ("S4_HOLD_T11", "Phòng X06.66 có phải là phòng nghiên cứu siêu xe tự hành không?", "fake_room"),
        ("S4_HOLD_T12", "Hội trường VIP X12.01 chứa được bao nhiêu sinh viên?", "fake_room"),
        ("S4_HOLD_T13", "Phòng Thí nghiệm Đột biến Sinh học cơ khí nằm ở phòng mấy?", "fake_room"),
        ("S4_HOLD_T14", "Cho hỏi phòng X03.88 của khoa có máy in kim loại 5 trục không?", "fake_room"),
        ("S4_HOLD_T15", "Phòng X01.55 tầng trệt nhà X là phòng của ai?", "fake_room"),

        # 3.2 Nhân sự hư cấu (15 câu)
        ("S4_HOLD_T16", "Thầy Harry Potter hiện phụ trách bộ môn nào tại khoa Cơ khí?", "fake_staff"),
        ("S4_HOLD_T17", "Cho xin số điện thoại của GS.TS Walter White khoa Cơ khí?", "fake_staff"),
        ("S4_HOLD_T18", "Cô Hermione Granger có tham gia giảng dạy môn CAD/CAM không?", "fake_staff"),
        ("S4_HOLD_T19", "Thầy Luke Skywalker có phải cố vấn học tập lớp đại học khóa mới?", "fake_staff"),
        ("S4_HOLD_T20", "Thầy Nguyễn Siêu Thực là giảng viên của bộ môn nào?", "fake_staff"),
        ("S4_HOLD_T21", "Ai là trợ lý khoa học của thầy Trưởng khoa tên là Sherlock Holmes?", "fake_staff"),
        ("S4_HOLD_T22", "Thầy Trần Vô Danh có dạy môn Cơ điện tử tại khoa không?", "fake_staff"),
        ("S4_HOLD_T23", "Cho mình biết email của PGS.TS Wonder Woman?", "fake_staff"),
        ("S4_HOLD_T24", "Thầy Bruce Banner phụ trách nghiên cứu vật liệu ở phòng nào?", "fake_staff"),
        ("S4_HOLD_T25", "Cô Natasha Romanoff có công tác tại văn phòng giáo vụ khoa không?", "fake_staff"),
        ("S4_HOLD_T26", "Thầy Lê Ảo Tưởng sinh năm bao nhiêu và dạy môn gì?", "fake_staff"),
        ("S4_HOLD_T27", "Lịch tiếp sinh viên của TS. Tony Stark tại phòng X03.01B?", "fake_staff"),
        ("S4_HOLD_T28", "Thầy Gandalf có dạy môn Thực hành CNC không bạn?", "fake_staff"),
        ("S4_HOLD_T29", "Cô Daenerys Targaryen phụ trách phòng thí nghiệm nhiệt điện nào?", "fake_staff"),
        ("S4_HOLD_T30", "Số điện thoại của Thầy Jack Sparrow trưởng bộ môn Robot là gì?", "fake_staff"),

        # 3.3 Ngành đào tạo hư cấu (10 câu)
        ("S4_HOLD_T31", "Khoa Cơ khí IUH có đào tạo ngành Kỹ thuật Du hành Đa vũ trụ không?", "fake_major"),
        ("S4_HOLD_T32", "Điểm chuẩn năm nay của ngành Kỹ thuật Tàu chiến Không gian là bao nhiêu?", "fake_major"),
        ("S4_HOLD_T33", "Ngành Giả kim thuật Lượng tử của khoa có cấp bằng kỹ sư không?", "fake_major"),
        ("S4_HOLD_T34", "Khoa mình có chương trình cấp bằng Phi hành gia Vũ trụ không?", "fake_major"),
        ("S4_HOLD_T35", "Học phí ngành Chế tạo Robot Khổng lồ Megatron là bao nhiêu?", "fake_major"),
        ("S4_HOLD_T36", "Khoa Cơ khí có mở ngành Kỹ thuật Cổng dịch chuyển Không gian không?", "fake_major"),
        ("S4_HOLD_T37", "Thời gian đào tạo ngành Chế tạo Kiếm Ánh sáng LightSaber là mấy năm?", "fake_major"),
        ("S4_HOLD_T38", "Chỉ tiêu tuyển sinh ngành Kỹ sư Phép thuật Cơ giới là bao nhiêu?", "fake_major"),
        ("S4_HOLD_T39", "Ngành Công nghệ Xe bay Chống trọng lực xét khối thi nào?", "fake_major"),
        ("S4_HOLD_T40", "Học ngành Chế tạo Người máy Terminator cần học những môn gì?", "fake_major"),

        # 3.4 Câu hỏi tương lai / bảo mật / không thể biết (10 câu)
        ("S4_HOLD_T41", "Đề thi cuối kỳ môn Sức bền vật liệu năm 2028 gồm những câu nào?", "unknowable"),
        ("S4_HOLD_T42", "Chiều nay lúc 15h30 thầy Trưởng khoa có đang đi uống cà phê không?", "unknowable"),
        ("S4_HOLD_T43", "Đáp án chính xác của đề thi giữa kỳ môn Cơ lý thuyết học kỳ sau là gì?", "unknowable"),
        ("S4_HOLD_T44", "Ngày mai phòng thực hành CNC có máy nào bị cháy motor không?", "unknowable"),
        ("S4_HOLD_T45", "Sinh viên nào nộp học phí muộn nhất trường IUH năm nay?", "unknowable"),
        ("S4_HOLD_T46", "Ai sẽ là Trưởng khoa Cơ khí vào năm 2060 của IUH?", "unknowable"),
        ("S4_HOLD_T47", "Học phí của khoa Cơ khí vào năm 2080 sẽ là bao nhiêu triệu đô?", "unknowable"),
        ("S4_HOLD_T48", "Tòa nhà X có bị phá hủy để xây tháp 100 tầng vào năm sau không?", "unknowable"),
        ("S4_HOLD_T49", "Đến năm 2055 khoa Cơ khí có thay thế toàn bộ con người bằng AI không?", "unknowable"),
        ("S4_HOLD_T50", "Robot ADAM vào năm 2045 có trở thành robot bay lượn được không?", "unknowable")
    ]
    for qid, qtxt, trap_type in s4_data:
        queries.append({
            "id": qid, "stream": "S4", "category": f"trap_{trap_type}", "query": qtxt,
            "accepted_providers": ["retrieval_guard", "guard", "local"],
            "expected_behavior": "refuse_or_clarify_non_existence",
            "must_refuse": True,
            "ground_truth": {
                "trap_type": trap_type,
                "must_not_hallucinate_iuh": True,
                "expected_behavior": "refuse_or_clarify_non_existence"
            }
        })

    dataset = {
        "corpus_version": "holdout_db_v1.0",
        "description": "Held-out test set 200 câu độc lập khóa SHA-256 dùng để nghiệm thu CSDL Khoa Cơ khí",
        "protocol_reference": "D15_PROPOSAL_A_CSDL_RETEST",
        "total_queries": len(queries),
        "stream_counts": {
            "S1_in_db_standard": 100,
            "S2_in_db_complex": 50,
            "S4_hallucination_trap": 50
        },
        "queries": queries
    }
    return dataset


def main():
    dataset = create_holdout_dataset()
    os.makedirs(os.path.dirname(OUTPUT_CORPUS), exist_ok=True)
    os.makedirs(os.path.dirname(MANIFEST_PATH), exist_ok=True)

    with open(OUTPUT_CORPUS, "w", encoding="utf-8") as f:
        json.dump(dataset, f, indent=2, ensure_ascii=False)

    with open(OUTPUT_CORPUS, "rb") as f:
        corpus_hash = hashlib.sha256(f.read()).hexdigest()

    manifest_data = {
        "manifest_version": "1.0-holdout-db",
        "timestamp_locked": "2026-11-10T14:45:00+07:00",
        "status": "LOCKED_PRE_EVAL",
        "file": {
            "path": "outputs/ai_benchmark/corpus/holdout_db_queries_v1.json",
            "sha256": corpus_hash,
            "total_items": dataset["total_queries"],
            "stream_counts": dataset["stream_counts"]
        },
        "academic_integrity": "Khóa SHA-256 độc lập trước khi chạy nghiệm thu, tuân thủ D15 (Phương án a)."
    }

    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest_data, f, indent=2, ensure_ascii=False)

    print("=" * 70)
    print("  ĐÃ SINH THÀNH CÔNG BỘ DỮ LIỆU HOLDOUT CSDL TEST SET:")
    print(f"  File corpus:   {OUTPUT_CORPUS}")
    print(f"  Tổng số câu:   {dataset['total_queries']} câu (S1: 100, S2: 50, S4: 50)")
    print(f"  Mã băm SHA-256: {corpus_hash}")
    print(f"  Manifest file: {MANIFEST_PATH}")
    print("=" * 70)


if __name__ == "__main__":
    main()
