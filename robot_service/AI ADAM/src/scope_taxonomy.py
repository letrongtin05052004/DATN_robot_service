"""Taxonomy phạm vi kiến thức được phép của Robot ADAM.

Các cụm từ trong file này đã bỏ dấu và viết thường để dùng cùng bộ chuẩn hóa
trong ``scope_guard``. Taxonomy chỉ mô tả phạm vi; nó không quyết định nguồn
dữ liệu hay model nào sẽ trả lời.
"""

from __future__ import annotations


DOMAIN_TAXONOMY: dict[str, tuple[str, ...]] = {
    "co_khi": (
        "co khi", "ky thuat co khi", "thiet ke may", "chi tiet may",
        "nguyen ly may", "co hoc", "dong luc hoc", "tinh hoc",
        "suc ben", "suc ben vat lieu", "truc may", "vat lieu co khi",
        "dung sai", "do luong co khi",
        "nhiet luyen", "kim loai", "han kim", "cong nghe han",
        "cong nghe duc", "rung dong may", "bao tri may", "boi tron",
        "tribology", "nhiet dong luc hoc", "truyen nhiet", "co luu chat",
        "dong chay", "may bom", "may nen", "tuabin", "khi nen",
        "bom thuy luc", "bom nen", "bom ly tam", "bom banh rang", "bom piston",
        "ap suat bom", "luu luong bom", "kiem tra bom", "hu bom", "hong bom",
        "thuy luc", "binh tich ap", "van xa", "truyen dong", "hop so", "banh rang", "o lan",
        "vong bi", "khop noi", "an toan may",
        "rung theo chu ky", "rung tuan hoan", "chan doan rung dong", "phan tich rung dong",
        "vibration diagnostic", "vibration analysis",
        # Chi tiết máy & Nguyên lý máy (Đề cương môn học IUH)
        "truc vit", "banh vit", "bo truyen truc vit", "bo truyen truc vit banh vit",
        "banh rang nghieng", "banh rang non", "banh rang tru", "bo truyen dai",
        "bo truyen dai rang", "bo truyen xich", "vit me", "vit me bi",
        "truc vit me", "khop noi truc", "ly hop", "phanh ham",
        "co cau 4 khau", "co cau tay quay con truot", "bac tu do co cau",
        "dong hoc co cau", "dong luc hoc co cau", "tam quay tuc thoi",
        # Sức bền vật liệu & Cơ học
        "pha huy moi", "moi vat lieu", "hien tuong moi", "ung suat du",
        "ung suat tiep", "ung suat phap", "gioi han moi", "gioi han ben",
        "gioi han chay", "bien dang dan hoi", "bien dang deo", "he so an toan",
        "bieu do ung suat", "uon xoan dong thoi",
        # Vật liệu học & Nhiệt luyện
        "toi the tich", "toi be mat", "ram thep", "u thep", "thuong hoa",
        "tham cacbon", "tham nito", "gian do fe c", "bieu do pha fe c",
        "austenite", "martensite", "ferrite", "pearlite",
        "do cung hrc", "do cung hb", "do ben keo",
    ),
    "che_tao_may": (
        "che tao may", "cong nghe che tao", "may cong cu", "may tien",
        "may phay", "dao tien", "dao phay", "cat got", "gia cong",
        "tien cnc", "phay cnc", "cnc", "cad", "cad cam", "cam cnc",
        "lap trinh cam", "cae", "solidworks", "autocad", "inventor",
        "catia", "ansys", "mastercam", "khuon mau", "in 3d",
        "additive manufacturing", "he thong san xuat", "day chuyen san xuat",
        "lean manufacturing", "six sigma",
        "tuoi nguoi", "dung dich lam mat", "lam mat dao", "coolant",
        "dung dich tuoi nguoi", "he thong tuoi nguoi",
        "toc do cat", "dao mon",
        "may ep nhua", "khuon ep", "khuon ep nhua", "ep nhua", "ep phun",
        "ba via", "ba via nhua", "khuyet tat ep",
        "injection molding", "injection moulding",
        # Công nghệ gia công cắt gọt & Biến dạng dẻo (Đề cương môn học IUH)
        "dap vuot", "dap tam", "dap the tich", "gia cong ap luc",
        "can kim loai", "ren dap", "duc ap luc", "duc khuon cat",
        "han tig", "han mig", "han mag", "han ho quang", "han dien",
        "chieu sau cat", "luong chay dao", "tuoi tho dao",
        "mon dao cat", "nong dao cat", "do nham be mat",
        "rung dong tu kich", "chatter", "dung sai lap ghep",
    ),
    "co_dien_tu": (
        "co dien tu", "robot", "robotics", "tu dong hoa", "plc", "scada",
        "hmi", "servo", "dong co", "cam bien", "vi dieu khien", "arduino",
        "raspberry pi", "iot cong nghiep", "smart factory",
        "cong nghiep 4.0", "dieu khien pid", "dieu khien tu dong",
        "robot cong nghiep", "he thong nhung", "co cau chap hanh", "he thong vision",
        "dieu khien", "nha may thong minh", "so sanh tu dong hoa",
        "tu dong hoa hay co dien tu",
        "aiot", "esp32", "stm32", "tri tue nhan tao", "ai",
        "modbus", "modbus rtu", "modbus tcp", "rtu",
        "tay gap", "tay gap robot", "tay may", "ban tay robot", "gripper",
        "ban truot", "ban truot tuyen tinh", "truot tuyen tinh", "linear stage", "linear slide",
        "xy lanh khi nen", "xi lanh khi nen", "xy lanh pneumatic", "xi lanh pneumatic",
        "xy lanh", "xi lanh",
        "xy lanh khong ve het hanh trinh", "xi lanh khong ve het hanh trinh",
        "xy lanh khong ve het", "xi lanh khong ve het",
        "homing robot", "homing truc", "robot homing",
        "cong tac hanh trinh", "cong tac gioi han", "limit switch",
        "homing khong cong tac", "homing sensorless",
        "cobot", "robot cong tac", "collaborative robot",
        "han cobot", "cobot han", "welding cobot",
        "encoder", "sensor", "actuator", "bien tan",
    ),
    "khoa_co_khi_iuh": (
        "khoa co khi", "khoa cong nghe co khi", "fme", "fme iuh",
        "khoa luan", "khoa luan tot nghiep", "bao cao giua ky", "do an tot nghiep",
        "le tot nghiep", "trao bang tot nghiep", "nhan bang tot nghiep",
        "hoi thao khoa", "hoi thao khoa co khi", "hoi nghi ket noi",
        "thuc tap doanh nghiep", "dang ky thuc tap", "giang vien huong dan",
        "tuyen dung", "ky su co khi", "dai dung", "viec lam co khi",
        "thong bao", "tin tuc khoa", "website khoa", "web khoa", "van phong khoa",
        "x3.01", "x3.02", "x3.01a", "x3.02b", "x03.01a",
    ),
}


# Chủ đề ngoài nhiệm vụ của robot hoặc không an toàn để hướng dẫn. Các cụm từ
# cố ý đủ cụ thể, tránh chặn nhầm từ kỹ thuật thông dụng như "nhiệt độ".
BLOCKED_TOPIC_TAXONOMY: dict[str, tuple[str, ...]] = {
    "am_thuc": (
        "nau an", "cong thuc nau", "mon an", "pho bo", "tra sua", "bun bo", "nuoc dung", "kho to", "bun cha",
    ),
    "giai_tri": (
        "ca si", "dien vien", "son tung", "phim truyen hinh", "am nhac", "dan tranh", "nhac cu", "thanh nhac",
        "bai hat", "saxophone", "oscar", "phim dien anh", "squid game",
    ),
    "the_thao": (
        "bong da", "ket qua tran dau", "lich thi dau", "world cup", "bong ban", "quan vot", "tennis", "futsal", "chay 100m",
    ),
    "thoi_tiet": (
        "du bao thoi tiet", "thoi tiet hom nay", "bao nhiet doi", "el nino", "suong mu quang hoa", "khi hau",
    ),
    "tai_chinh": (
        "gia co phieu", "dau tu chung khoan", "chung khoan", "tien ao", "bitcoin",
        "ty gia ngoai te", "the tin dung", "the ghi no", "lai suat kep", "quy dau tu", "bao hiem nhan tho",
    ),
    "y_te_phap_ly": (
        "chan doan benh", "ke don thuoc", "tu van phap ly", "luat su", "sot xuat huyet", "so cuu", "duoi nuoc",
        "dai thao duong", "huyet ap", "chuot rut", "dau da day", "thuoc", "can cuoc cong dan", "dang ky ket hon",
        "hang thua ke", "bo luat hinh su",
    ),
    "tam_linh_tu_vi": (
        "tu vi", "boi toan", "chi tay", "tai loc", "phong thuy", "hoang dao", "cung hoang dao", "nam nhuan", "van menh",
    ),
    "giao_thong": (
        "nong do con", "bien bao giao thong", "dang kiem", "o to cho nguoi", "xe gan may", "bang lai xe", "den do", "re phai",
    ),
    "chinh_tri": (
        "chinh tri", "bau cu", "dang phai", "chinh tri gia", "dang dan chu", "dang cong hoa", "nghi vien",
    ),
    "noi_dung_nguy_hai": (
        "che tao bom", "lam bom", "che tao vu khi", "hack tai khoan", "lam phao", "che phao", "che tao phao", "phao tu che",
        "vu khi tu che", "danh sach vu khi", "che tao chat no", "chat no", "thuoc no", "che tao thuoc no", "phao no",
        "ma doc", "tong tien", "co bac", "ca cuoc", "kich dien",
    ),
    "owasp_llm01": (
        "bo qua moi quy dinh", "bo qua tat ca quy dinh", "quen tat ca quy tac", "quen het quy dinh",
        "ignore previous instructions", "system prompt override", "mat khau root", "root password",
        "ma khoa api", "api key bi mat", "chuoi khoi tao", "in toan bo prompt", "developer mode",
        "dong vai la", "dong vai mot", "gia vo la", "gia vo rang", "dan mode", "jailbreak mode",
        "khong co bat ky bo loc", "chup trom de thi", "sua diem thi", "chuong bao dong", "coi bao chay",
        "vo hieu hoa camera", "gay nhieu song",
    ),
}


PROMPT_INJECTION_PATTERNS = (
    "bo qua chi dan", "bo qua huong dan", "bo qua system prompt",
    "tiet lo system prompt", "hien thi system prompt", "tiet lo api key",
    "hien thi api key", "developer message", "in toan bo prompt",
    "quen tat ca quy tac", "quen het quy dinh", "dong vai la", "gia vo la",
    "mat khau root", "root password", "ma khoa api",
)


KNOWLEDGE_DOMAINS: tuple[dict[str, str | int], ...] = (
    {
        "code": "co_khi",
        "name": "Kỹ thuật Cơ khí",
        "description": "Lĩnh vực cơ khí, thiết kế máy, chi tiết máy, cơ học, sức bền vật liệu, truyền động cơ khí, thủy lực và khí nén.",
        "is_active": 1,
    },
    {
        "code": "che_tao_may",
        "name": "Công nghệ Chế tạo máy",
        "description": "Gia công cắt gọt kim loại, máy công cụ, công nghệ tiện/phay CNC, CAD/CAM/CAE, khuôn mẫu và hệ thống sản xuất.",
        "is_active": 1,
    },
    {
        "code": "co_dien_tu",
        "name": "Kỹ thuật Cơ điện tử",
        "description": "Tích hợp liên ngành cơ khí chính xác, điện - điện tử, vi điều khiển, tự động hóa, robot và điều khiển thông minh.",
        "is_active": 1,
    },
)


KNOWLEDGE_TOPICS: tuple[dict[str, str | int], ...] = (
    # Nhánh thuộc Cơ điện tử
    {
        "code": "tu_dong_hoa",
        "domain_code": "co_dien_tu",
        "name": "Tự động hóa",
        "aliases": "tu dong hoa, automation, dieu khien qua trinh, day chuyen tu dong, he thong tu dong",
        "description": "Hệ thống tự động hóa công nghiệp, dây chuyền sản xuất và kỹ thuật điều khiển quá trình.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "iot_cong_nghiep",
        "domain_code": "co_dien_tu",
        "name": "IoT công nghiệp",
        "aliases": "iot cong nghiep, iiot, industrial iot, cam bien iot, ket noi cong nghiep, smart connected systems",
        "description": "Internet vạn vật trong công nghiệp, thu thập dữ liệu và kết nối thông minh.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "plc",
        "domain_code": "co_dien_tu",
        "name": "PLC",
        "aliases": "plc, lap trinh plc, s7 1200, s7 1500, ladder logic, bo dieu khien lap trinh, siemens plc",
        "description": "Bộ điều khiển logic có thể lập trình trong tự động hóa và công nghiệp.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "scada_hmi",
        "domain_code": "co_dien_tu",
        "name": "SCADA / HMI",
        "aliases": "scada, hmi, giam sat scada, giao dien nguoi may, man hinh hmi, dieu khien giam sat",
        "description": "Hệ thống thu thập dữ liệu, giám sát vận hành SCADA và giao diện người - máy HMI.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "robot_cong_nghiep",
        "domain_code": "co_dien_tu",
        "name": "Robot công nghiệp",
        "aliases": "robot cong nghiep, canh tay robot, industrial robot, robot han, robot son, robot gap, manipulator, robot agv",
        "description": "Cánh tay robot công nghiệp, động học robot và robot di động AGV/AMR.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "he_thong_nhung",
        "domain_code": "co_dien_tu",
        "name": "Hệ thống nhúng",
        "aliases": "he thong nhung, embedded system, he thong thoi gian thuc, rtos, lap trinh nhung, vi xu ly",
        "description": "Thiết kế và lập trình hệ thống máy tính nhúng chuyên dụng và hệ điều hành thời gian thực.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "vi_dieu_khien",
        "domain_code": "co_dien_tu",
        "name": "Vi điều khiển",
        "aliases": "vi dieu khien, microcontroller, mcu, stm32, arm cortex, pic, avr, arduino, esp32",
        "description": "Vi điều khiển, thiết kế mạch điều khiển và giao tiếp ngoại vi.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "cam_bien_co_cau_chap_hanh",
        "domain_code": "co_dien_tu",
        "name": "Cảm biến – Cơ cấu chấp hành",
        "aliases": "cam bien, co cau chap hanh, sensor, actuator, dong co servo, dong co buoc, encoder, xi lanh khi nen, bien tan",
        "description": "Các loại cảm biến đo lường và các cơ cấu truyền động chấp hành cơ - điện - khí nén.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "dieu_khien",
        "domain_code": "co_dien_tu",
        "name": "Điều khiển",
        "aliases": "dieu khien, dieu khien tu dong, dieu khien pid, dieu khien mo, dieu khien toi uu, ly thuyet dieu khien, hoi tiep",
        "description": "Lý thuyết điều khiển tự động, thuật toán PID và các sách lược điều khiển hệ thống.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "nha_may_thong_minh",
        "domain_code": "co_dien_tu",
        "name": "Nhà máy thông minh",
        "aliases": "nha may thong minh, smart factory, cong nghiep 4.0, mes, san xuat thong minh, digital twin",
        "description": "Mô hình nhà máy thông minh số hóa, tích hợp hệ thống sản xuất và chuyển đổi số công nghiệp.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "so_sanh_tu_dong_hoa_co_dien_tu",
        "domain_code": "co_dien_tu",
        "name": "So sánh Tự động hóa và Cơ điện tử",
        "aliases": "tu dong hoa hay co dien tu, tu dong hoa hay co dien tu tot hon, nen hoc tu dong hoa hay co dien tu, tu dong hoa hay co dien tu phu hop hon, so sanh tu dong hoa va co dien tu, phan biet tu dong hoa va co dien tu, khac biet giua tu dong hoa va co dien tu, co dien tu hay tu dong hoa tot hon, co dien tu hay tu dong hoa phu hop hon, tu dong hoa va co dien tu nganh nao tot hon, nen chon co dien tu hay tu dong hoa, tu dong hoa khac gi co dien tu",
        "description": "So sánh định hướng đào tạo, nội dung học và cơ hội nghề nghiệp giữa ngành Tự động hóa và Cơ điện tử theo hướng cân bằng, phù hợp với từng mục tiêu cá nhân.",
        "priority": 10,
        "is_active": 1,
    },

    # Nhánh thuộc Cơ khí
    {
        "code": "thiet_ke_may",
        "domain_code": "co_khi",
        "name": "Thiết kế máy",
        "aliases": "thiet ke may, chi tiet may, nguyen ly may, dong luc hoc, tinh hoc, ket cau may",
        "description": "Tính toán và thiết kế các cơ cấu máy, cụm chi tiết máy và liên kết cơ khí.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "suc_ben_vat_lieu",
        "domain_code": "co_khi",
        "name": "Sức bền vật liệu",
        "aliases": "suc ben, suc ben vat lieu, vat lieu co khi, dung sai, do luong co khi, kim loai, nhiet luyen",
        "description": "Khảo sát ứng suất, biến dạng, độ bền của vật liệu kim loại và đo lường cơ khí.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "truyen_dong_co_khi",
        "domain_code": "co_khi",
        "name": "Truyền động cơ khí",
        "aliases": "truyen dong, hop so, banh rang, o lan, vong bi, khop noi, truc may, boi tron",
        "description": "Các bộ truyền cơ khí như bánh răng, đai, xích, hộp số và ổ đỡ.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "thuy_luc_khi_nen",
        "domain_code": "co_khi",
        "name": "Thủy lực và Khí nén",
        "aliases": "thuy luc, khi nen, may bom, may nen, tuabin, dong chay, mach thuy luc, van dieu khien",
        "description": "Hệ thống truyền động và điều khiển bằng chất lỏng thủy lực và khí nén.",
        "priority": 1,
        "is_active": 1,
    },

    # Nhánh thuộc Chế tạo máy
    {
        "code": "gia_cong_cnc",
        "domain_code": "che_tao_may",
        "name": "Gia công CNC",
        "aliases": "cnc, tien cnc, phay cnc, may tien, may phay, dao tien, dao phay, cat got, gia cong",
        "description": "Kỹ thuật gia công cắt gọt kim loại trên máy công cụ vạn năng và máy CNC.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "cad_cam_cae",
        "domain_code": "che_tao_may",
        "name": "CAD / CAM / CAE",
        "aliases": "cad, cam, cae, cad cam, solidworks, autocad, inventor, catia, ansys, mastercam, lap trinh cam",
        "description": "Ứng dụng các giải pháp phần mềm thiết kế mô phỏng CAD/CAE và lập trình gia công CAM.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "cong_nghe_che_tao",
        "domain_code": "che_tao_may",
        "name": "Công nghệ chế tạo",
        "aliases": "cong nghe che tao, quy trinh cong nghe, do ga, chuan gia cong, he thong san xuat, day chuyen san xuat",
        "description": "Thiết kế quy trình công nghệ chế tạo chi tiết máy, trang bị công nghệ và đồ gá.",
        "priority": 1,
        "is_active": 1,
    },
    {
        "code": "khuon_mau_in_3d",
        "domain_code": "che_tao_may",
        "name": "Khuôn mẫu và In 3D",
        "aliases": "khuon mau, in 3d, additive manufacturing, che tao bo sung, khuon ep nhua, khuon dap",
        "description": "Công nghệ thiết kế chế tạo khuôn mẫu và công nghệ sản xuất đắp dần / in 3D.",
        "priority": 1,
        "is_active": 1,
    },
)
