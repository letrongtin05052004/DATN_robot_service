"""
tools/ai_bench/corpus_data/s3_academic_queries.py

150 câu hỏi chuyên môn học thuật Cơ khí ngoài DB cho Cloud DeepSeek (S3).
Bao quát 7 nhánh chuyên môn trong scope_taxonomy.py:
- Chi tiết máy & Nguyên lý máy (20 câu)
- Dung sai & Kỹ thuật đo lường (20 câu)
- Gia công cơ khí & CNC (25 câu)
- Vật liệu học & Nhiệt luyện (20 câu)
- Thủy lực & Khí nén công nghiệp (20 câu)
- Điều khiển, PLC & Cơ điện tử (25 câu)
- Robot công nghiệp & Động học Robot (20 câu)
"""

def get_s3_queries() -> list:
    topics = [
        # 1. Chi tiết máy & Nguyên lý máy (20 câu)
        ("Nguyên lý làm việc và ưu nhược điểm của bộ truyền trục vít - bánh vít?", "machine_elements", ["tự hãm", "hiệu suất", "tỷ số truyền lớn"]),
        ("Phân biệt sự khác nhau giữa then bằng, then bán nguyệt và then hoa?", "machine_elements", ["chịu tải", "trục", "mô-men xoắn"]),
        ("Các dạng hỏng chủ yếu của bộ truyền bánh răng và biện pháp phòng tránh?", "machine_elements", ["tróc rỗ", "gãy răng", "dính răng", "bôi trơn"]),
        ("Khi nào nên sử dụng ổ trượt thay vì ổ lăn trong máy công nghiệp?", "machine_elements", ["tải trọng tĩnh lớn", "chấn động", "tốc độ cực cao"]),
        ("Công thức tính tỷ số truyền của hệ thống truyền động bánh răng nhiều cấp?", "machine_elements", ["số răng", "tốc độ quay", "tích tỷ số truyền"]),
        ("Tại sao trên bộ truyền đai thường xảy ra hiện tượng trượt trơn và trượt đàn hồi?", "machine_elements", ["hệ số ma sát", "lực căng", "biến dạng đàn hồi"]),
        ("Mục đích của việc tính toán độ bền mỏi cho trục máy là gì?", "machine_elements", ["ứng suất thay đổi", "tập trung ứng suất", "giới hạn mỏi"]),
        ("Khớp nối mềm và khớp nối cứng khác nhau như thế nào trong truyền động?", "machine_elements", ["bù lệch trục", "giảm chấn", "độ cứng vững"]),
        ("Các yếu tố ảnh hưởng đến độ bền tiếp xúc của răng bánh răng trụ?", "machine_elements", ["áp lực tiếp xúc", "vật liệu", "nhiệt luyện", "bán kính cong"]),
        ("Nguyên lý hoạt động của cơ cấu 4 khâu bản lề và điều kiện quay toàn vòng Grashof?", "machine_elements", ["khâu ngắn nhất", "khâu dài nhất", "bản lề"]),
        ("Ưu điểm của bộ truyền xích con lăn so với bộ truyền đai dẹt?", "machine_elements", ["không trượt", "tỷ số truyền trung bình không đổi"]),
        ("Nguyên nhân gây ra hiện tượng tự hãm trong bộ truyền trục vít?", "machine_elements", ["góc nâng ren", "góc ma sát"]),
        ("Cách chọn loại ổ lăn đỡ chặn theo tỷ số giữa lực dọc trục và lực hướng tâm?", "machine_elements", ["Fa/Fr", "góc tiếp xúc"]),
        ("Phân tích lực tác dụng lên bộ truyền bánh răng nón răng thẳng?", "machine_elements", ["lực vòng", "lực hướng tâm", "lực dọc trục"]),
        ("Ý nghĩa của thông số mô-đun bánh răng trong thiết kế cơ khí?", "machine_elements", ["bước răng", "đường kính vòng chia", "tiêu chuẩn hóa"]),
        ("Các phương pháp cố định chi tiết quay trên trục theo phương dọc trục?", "machine_elements", ["gờ trục", "vòng găng", "đai ốc", "bạc cách"]),
        ("Cơ chế bôi trơn thủy động trong ổ trượt vận hành ra sao?", "machine_elements", ["màng dầu", "chêm dầu", "tốc độ quay", "độ nhớt"]),
        ("Cách tính độ võng và độ xoắn cho phép của một trục truyền tải?", "machine_elements", ["mô-men quán tính", "mô-đun đàn hồi", "chiều dài trục"]),
        ("Hiện tượng cộng hưởng uốn tới hạn của trục quay xảy ra khi nào?", "machine_elements", ["tần số góc", "vận tốc tới hạn", "dao động riêng"]),
        ("So sánh lò xo nén hình trụ và lò xo đĩa Belleville về khả năng chịu tải?", "machine_elements", ["độ cứng", "không gian lắp đặt", "tải trọng lớn"]),

        # 2. Dung sai & Kỹ thuật đo (20 câu)
        ("Khái niệm dung sai lắp ghép và phân biệt 3 loại mối ghép: có độ hở, có độ dôi, trung gian?", "tolerancing_metrology", ["độ hở", "độ dôi", "khe hở", "dung sai"]),
        ("Ý nghĩa của hệ thống lỗ cơ bản và hệ thống trục cơ bản trong dung sai TCVN?", "tolerancing_metrology", ["sai lệch giới hạn dưới EI=0", "sai lệch giới hạn trên es=0"]),
        ("Giải thích ký hiệu dung sai kích thước Φ50 H7/k6 trên bản vẽ kỹ thuật?", "tolerancing_metrology", ["miền dung sai", "cấp chính xác 7", "lắp trung gian"]),
        ("Độ nhám bề mặt Ra và Rz khác nhau như thế nào về cách định nghĩa?", "tolerancing_metrology", ["sai lệch trung bình số học", "chiều cao mấp mô 10 điểm"]),
        ("Dung sai vị trí GD&T bao gồm những chỉ tiêu hình học cơ bản nào?", "tolerancing_metrology", ["độ đồng tâm", "độ vuông góc", "độ song song", "độ đảo"]),
        ("Nguyên lý cấu tạo và cách đọc chỉ số trên thước cặp cơ khí 1/50 (0.02mm)?", "tolerancing_metrology", ["thước chính", "du xích", "khắc vạch"]),
        ("Cách sử dụng panme đo ngoài để đạt độ chính xác đến 0.001mm?", "tolerancing_metrology", ["ống quay", "khớp cóc bánh cóc", "hiệu chỉnh điểm 0"]),
        ("Mục đích của việc sử dụng khối căn mẫu chuẩn (gauge blocks) trong phòng đo?", "tolerancing_metrology", ["chuẩn độ dài", "hiệu chuẩn thiết bị", "độ phẳng bề mặt"]),
        ("Độ đảo hướng tâm và độ đảo đầu trục được đo bằng dụng cụ nào?", "tolerancing_metrology", ["đồng hồ so", "trục gá", "đầu đo"]),
        ("Ý nghĩa của chuỗi kích thước công nghệ và phương pháp giải chuỗi cực đại cực tiểu?", "tolerancing_metrology", ["khâu khép kín", "khâu tăng", "khâu giảm"]),
        ("Dung sai độ trụ và dung sai độ tròn khác nhau như thế nào?", "tolerancing_metrology", ["mặt cắt ngang", "toàn bộ chiều dài hình trụ"]),
        ("Ký hiệu vòng tròn có chữ M (Maximum Material Condition - MMC) trong GD&T nghĩa là gì?", "tolerancing_metrology", ["điều kiện vật liệu tối đa", "dung sai thưởng"]),
        ("Tại sao nhiệt độ tiêu chuẩn khi thực hiện đo lường cơ khí chính xác luôn là 20°C?", "tolerancing_metrology", ["giãn nở nhiệt", "chuẩn quốc tế ISO 1"]),
        ("Cách kiểm tra độ vuông góc giữa hai mặt phẳng gia công bằng đồng hồ so và ke gá?", "tolerancing_metrology", ["ke chữ L", "dịch chuyển đầu đo"]),
        ("Phân biệt sai số hệ thống, sai số ngẫu nhiên và sai số thô bạo trong đo lường?", "tolerancing_metrology", ["hiệu chỉnh", "phân bố Gauss", "loại trừ"]),
        ("Nguyên lý hoạt động của máy đo tọa độ không gian 3 chiều CMM?", "tolerancing_metrology", ["đầu đo chạm probe", "tọa độ X-Y-Z", "phần mềm đo kiểm"]),
        ("Cách xác định độ côn của một chi tiết nón bằng phương pháp dùng bi chuẩn?", "tolerancing_metrology", ["thước đo cao", "đường kính bi", "lượng giác"]),
        ("Bán kính góc lượn r và rãnh thoát dao có ảnh hưởng gì đến sự tập trung ứng suất?", "tolerancing_metrology", ["hệ số tập trung ứng suất", "gãy mỏi"]),
        ("Cấp chính xác IT từ IT01 đến IT18 được phân bố như thế nào trong chế tạo máy?", "tolerancing_metrology", ["gia công tinh", "gia công thô", "đúc cán"]),
        ("Thế nào là mặt chuẩn định vị (Datum) trong gia công và đo kiểm chi tiết?", "tolerancing_metrology", ["chuẩn công nghệ", "bậc tự do", "tọa độ tham chiếu"]),

        # 3. Gia công cơ khí & CNC (25 câu)
        ("Quy tắc 6 điểm định vị khi gá đặt chi tiết trong gia công cơ khí?", "manufacturing_cnc", ["3 điểm mặt đáy", "2 điểm mặt bên", "1 điểm mặt đầu", "6 bậc tự do"]),
        ("Phân biệt sự khác nhau giữa phay thuận (Climb milling) và phay nghịch (Up milling)?", "manufacturing_cnc", ["chiều quay dao", "chiều tiến dao", "độ bóng bề mặt", "va đập"]),
        ("Ý nghĩa của các mã lệnh G-code cơ bản: G00, G01, G02, G03 trên máy CNC?", "manufacturing_cnc", ["chạy dao nhanh", "nội suy đường thẳng", "nội suy cung tròn"]),
        ("Tốc độ cắt Vc (m/min), lượng tiến dao f (mm/vòng) và chiều sâu cắt ap (mm) liên hệ thế nào?", "manufacturing_cnc", ["chế độ cắt", "tuổi bền dao", "công suất máy"]),
        ("Mã lệnh M03, M04, M05, M08, M09 dùng để điều khiển những chức năng gì của máy CNC?", "manufacturing_cnc", ["quay trục chính", "dừng trục chính", "bật tắt tưới nguội"]),
        ("Hiện tượng lẹo dao (Built-up edge) khi cắt gọt kim loại sinh ra do đâu và cách khắc phục?", "manufacturing_cnc", ["nhiệt cắt", "áp lực cao", "tăng vận tốc cắt", "dung dịch làm nguội"]),
        ("Ưu điểm nổi bật của trung tâm gia công 5 trục so với máy phay CNC 3 trục?", "manufacturing_cnc", ["gia công bề mặt phức tạp", "một lần gá", "rút ngắn chiều dài dao"]),
        ("Gia công tia lửa điện EDM (Electrical Discharge Machining) dựa trên nguyên lý vật lý nào?", "manufacturing_cnc", ["phóng tia lửa điện", "dung dịch điện môi", "bốc hơi kim loại"]),
        ("Cách thiết lập điểm gốc phôi G54 và đo bù chiều dài dao G43 H trên máy phay CNC?", "manufacturing_cnc", ["đầu dò biên", "set dao Z", "bảng offset"]),
        ("Vật liệu làm dao cắt gọt: Thép gió HSS, Hợp kim cứng Carbide, Gốm Ceramic khác nhau thế nào?", "manufacturing_cnc", ["độ cứng nóng", "tốc độ cắt", "độ dẻo dai"]),
        ("Các góc cơ bản của dao tiện ngoài: góc trước, góc sau, góc nghiêng chính ảnh hưởng gì?", "manufacturing_cnc", ["thoát phoi", "ma sát", "lực cắt"]),
        ("Hiện tượng rung động gia công (Chatter) làm hỏng bề mặt chi tiết xử lý như thế nào?", "manufacturing_cnc", ["tăng độ cứng vững", "giảm chiều sâu cắt", "thay đổi tốc độ quay"]),
        ("Mã chu trình khoan lỗ G81, G83 (khoan sâu ngắt phoi) hoạt động như thế nào?", "manufacturing_cnc", ["chu trình đóng gói", "rút dao thoát phoi", "khoan từng bước"]),
        ("Phương pháp gia công tiện ren hệ mét trên máy tiện vạn năng dùng bước tiến bánh răng?", "manufacturing_cnc", ["trục me", "hộp bước tiến", "bước ren P"]),
        ("Gia công mài phẳng và mài tròn ngoài đạt được cấp chính xác và độ nhám như thế nào?", "manufacturing_cnc", ["độ bóng cao Ra 0.32", "cấp IT5-IT6", "hạt mài"]),
        ("Công dụng của dung dịch bôi trơn làm nguội (tưới nguội) trong gia công cơ khí?", "manufacturing_cnc", ["hạ nhiệt", "bôi trơn", "cuốn phoi"]),
        ("Thế nào là quá trình cắt gọt tạo phoi dây, phoi xếp và phoi vụn?", "manufacturing_cnc", ["độ dẻo vật liệu", "vận tốc cắt", "góc trước dao"]),
        ("Nguyên lý và ứng dụng của công nghệ cắt kim loại bằng tia nước áp lực cao pha hạt mài (Abrasive Waterjet)?", "manufacturing_cnc", ["áp suất cực cao", "không sinh nhiệt", "hạt garnet"]),
        ("Khi tiện chi tiết trục dài có tỷ lệ L/D lớn cần dùng phụ kiện gá đặt nào để chống uốn?", "manufacturing_cnc", ["luynet tĩnh", "luynet động", "chống tâm xoay"]),
        ("Khái niệm về lượng dư gia công và cách phân bổ lượng dư giữa bước thô và bước tinh?", "manufacturing_cnc", ["lượng dư tối thiểu", "bỏ lớp biến cứng"]),
        ("Ý nghĩa của mã lệnh bù bán kính dao G41, G42 và hủy bù G40?", "manufacturing_cnc", ["bù trái", "bù phải", "bán kính mũi dao"]),
        ("Phương pháp gia công rãnh then trên trục bằng dao phay ngón?", "manufacturing_cnc", ["phay rãnh then", "chiều sâu cắt từng lớp"]),
        ("Công nghệ cắt laser sợi quang Fiber Laser có ưu thế gì so với cắt Plasma kim loại tấm?", "manufacturing_cnc", ["vết cắt mịn", "vùng ảnh hưởng nhiệt nhỏ", "tốc độ cao"]),
        ("Cách tính công suất cắt gọt cần thiết của động cơ trục chính máy công cụ?", "manufacturing_cnc", ["lực cắt chính Fz", "vận tốc cắt Vc", "hiệu suất máy"]),
        ("Khái niệm về độ đảo của trục chính máy CNC và cách kiểm tra bằng thanh kiểm chuẩn?", "manufacturing_cnc", ["thanh kiểm chuẩn test bar", "đồng hồ so"]),

        # 4. Vật liệu học & Nhiệt luyện (20 câu)
        ("Mục đích của các phương pháp nhiệt luyện thép: Tôi, Ram, Ủ và Thường hóa?", "materials_heattreat", ["tăng độ cứng", "khử ứng suất", "làm dẻo", "hạt mịn"]),
        ("Giải thích ý nghĩa ký hiệu mác thép C45, CT3, SKD11, SUS304 trong chế tạo máy?", "materials_heattreat", ["hàm lượng cacbon", "thép không gỉ", "thép làm khuôn"]),
        ("Tổ chức tế vi Martensite được hình thành như thế nào trong quá trình tôi thép?", "materials_heattreat", ["làm nguội nhanh", "chuyển pha từ Austenit", "độ cứng cao"]),
        ("Hiện tượng ram giòn loại 1 và loại 2 của thép xảy ra ở khoảng nhiệt độ nào?", "materials_heattreat", ["ram trung bình", "ram cao", "giảm độ dai va đập"]),
        ("Phương pháp hóa nhiệt luyện thấm cacbon (Carburizing) nhằm mục đích gì cho chi tiết?", "materials_heattreat", ["bề mặt cứng chống mòn", "lõi dẻo dai chịu va đập"]),
        ("Giản đồ pha Sắt - Cacbon (Fe-C) thể hiện những điểm chuyển biến pha quan trọng nào?", "materials_heattreat", ["điểm cùng tinh eutectic", "điểm cùng tích eutectoid 727°C"]),
        ("Thép hợp kim có ưu điểm gì vượt trội so với thép cacbon thông thường?", "materials_heattreat", ["độ thấm tôi cao", "chống ăn mòn", "chịu nhiệt"]),
        ("Gang xám và Gang cầu khác nhau ở hình thái graphit như thế nào?", "materials_heattreat", ["graphit tấm", "graphit quả cầu", "độ bền kéo"]),
        ("Các phương pháp đo độ cứng vật liệu: Brinell (HB), Rockwell (HRC), Vickers (HV)?", "materials_heattreat", ["mũi đâm kim cương", "bi thép", "tải trọng"]),
        ("Ảnh hưởng của nguyên tố Crom và Niken trong thành phần của thép không gỉ Austenitic?", "materials_heattreat", ["tạo màng oxit thụ động", "ổn định pha austenit"]),
        ("Biến dạng nguội làm tăng độ bền nhưng giảm độ dẻo của kim loại gọi là hiện tượng gì?", "materials_heattreat", ["biến cứng", "hóa bền biến dạng"]),
        ("Nhiệt độ kết tinh lại của kim loại được xác định dựa trên công thức thực nghiệm nào?", "materials_heattreat", ["0.4 T nóng chảy tuyệt đối", "hồi phục"]),
        ("Phương pháp tôi cao tần (Induction hardening) ứng dụng cho loại chi tiết nào?", "materials_heattreat", ["bề mặt trục", "bánh răng", "dòng điện cảm ứng"]),
        ("Hợp kim nhôm Duralumin (Dural) được hóa bền bằng phương pháp nhiệt luyện nào?", "materials_heattreat", ["tôi và hóa già", "tiết pha"]),
        ("Nguyên nhân gây ra nứt và cong vênh chi tiết trong quá trình tôi thép?", "materials_heattreat", ["ứng suất nhiệt", "ứng suất tổ chức", "chênh lệch nhiệt độ"]),
        ("Vật liệu composite nền kim loại MMC có đặc tính cơ học nổi bật gì?", "materials_heattreat", ["tỷ số độ bền trên khối lượng", "chịu mòn cao"]),
        ("Mục đích của việc ủ khử ứng suất sau khi hàn kết cấu thép dày?", "materials_heattreat", ["chống nứt chân mối hàn", "ổn định kích thước"]),
        ("Thế nào là độ thấm tôi của thép và các yếu tố ảnh hưởng đến chiều sâu lớp thấm tôi?", "materials_heattreat", ["nguyên tố hợp kim", "kích thước hạt"]),
        ("Sự phá hủy mỏi của kim loại dưới tác dụng của tải trọng chu kỳ diễn ra qua các giai đoạn nào?", "materials_heattreat", ["khởi sinh vết nứt", "phát triển vết nứt", "gãy đột ngột"]),
        ("Đồng thau (Brass) và Đồng thanh (Bronze) có thành phần kim loại cơ bản nào khác nhau?", "materials_heattreat", ["đồng kẽm Cu-Zn", "đồng thiếc Cu-Sn"]),

        # 5. Thủy lực & Khí nén (20 câu)
        ("Định luật Pascal và nguyên lý truyền lực trong hệ thống thủy lực thể hiện qua công thức nào?", "hydraulics_pneumatics", ["F1/A1 = F2/A2", "áp suất không đổi"]),
        ("Phân biệt sự khác nhau cơ bản giữa hệ thống truyền động thủy lực và khí nén?", "hydraulics_pneumatics", ["tính nén được", "áp suất làm việc", "tốc độ đáp ứng"]),
        ("Nguyên lý hoạt động và ký hiệu của van đảo chiều thủy lực 4/3 tâm đóng?", "hydraulics_pneumatics", ["4 cổng 3 vị trí", "khóa dầu xi lanh ở vị trí giữa"]),
        ("Chức năng của van an toàn (Relief valve) trong trạm nguồn thủy lực?", "hydraulics_pneumatics", ["bảo vệ quá áp", "xả dầu về thùng"]),
        ("Bơm bánh răng, bơm cánh gạt và bơm piston thủy lực khác nhau về áp suất làm việc ra sao?", "hydraulics_pneumatics", ["áp suất thấp", "áp suất trung bình", "áp suất cao trên 300 bar"]),
        ("Công thức tính lực đẩy và lực kéo của xi lanh thủy lực tác động kép?", "hydraulics_pneumatics", ["F = P x A", "diện tích trừ diện tích cần"]),
        ("Nguyên lý hoạt động của bình tích áp thủy lực khí nitơ (Accumulator)?", "hydraulics_pneumatics", ["dự trữ năng lượng", "giảm va đập thủy lực", "bù lưu lượng"]),
        ("Van tiết lưu một chiều dùng để điều khiển thông số nào của cơ cấu chấp hành?", "hydraulics_pneumatics", ["lưu lượng dầu", "vận tốc chuyển động xi lanh"]),
        ("Hiện tượng xâm thực (Cavitation) trong bơm thủy lực gây tác hại gì và cách phòng tránh?", "hydraulics_pneumatics", ["bọt khí vỡ", "xói mòn cánh bơm", "ống hút đủ lớn"]),
        ("Khối FRL (Filter - Regulator - Lubricator) trong hệ thống khí nén có nhiệm vụ gì?", "hydraulics_pneumatics", ["lọc khí", "điều chỉnh áp suất", "tra dầu bôi trơn"]),
        ("Cách tính lưu lượng cần thiết của bơm thủy lực Q = q x n / 1000?", "hydraulics_pneumatics", ["thể tích riêng", "tốc độ quay động cơ"]),
        ("Mạch thủy lực điều khiển tuần tự hai xi lanh dùng loại van nào?", "hydraulics_pneumatics", ["van tuần tự sequence valve", "công tắc hành trình"]),
        ("Van giảm áp (Pressure reducing valve) khác van an toàn ở điểm nào?", "hydraulics_pneumatics", ["hạ áp suất nhánh phụ", "van an toàn bảo vệ toàn hệ thống"]),
        ("Xi lanh khí nén có giảm chấn ở hai đầu hành trình hoạt động theo cơ chế nào?", "hydraulics_pneumatics", ["đệm khí nén", "tiết lưu khí xả"]),
        ("Độ nhớt của dầu thủy lực ISO VG 46 hoặc VG 68 có ý nghĩa gì đối với vận hành?", "hydraulics_pneumatics", ["độ nhớt động học ở 40°C", "tổn thất áp suất"]),
        ("Nguyên lý hoạt động của van một chiều có điều khiển (Pilot-operated check valve)?", "hydraulics_pneumatics", ["khóa tải", "mở van bằng tín hiệu điều khiển"]),
        ("Cách khắc phục hiện tượng búa nước (Water hammer) trong đường ống thủy lực?", "hydraulics_pneumatics", ["bình tích áp", "thời gian đóng van chậm"]),
        ("Tại sao khí nén công nghiệp cần phải đi qua máy sấy khí (Air dryer) trước khi cấp cho máy?", "hydraulics_pneumatics", ["ngưng tụ nước", "chống rỉ sét van xi lanh"]),
        ("Bộ làm mát dầu thủy lực bằng gió và bằng nước: khi nào nên ứng dụng?", "hydraulics_pneumatics", ["nhiệt độ môi trường", "công suất nhiệt tỏa ra"]),
        ("Mạch xả tải bơm (Pump unloading circuit) giúp tiết kiệm năng lượng như thế nào?", "hydraulics_pneumatics", ["bơm quay không tải", "giảm sinh nhiệt"]),

        # 6. Điều khiển, PLC & Cơ điện tử (25 câu)
        ("Nguyên lý thuật toán điều khiển PID: tác động của 3 khâu Tỷ lệ (P), Tích phân (I), Vi phân (D)?", "control_plc_mechatronics", ["sai số tức thời", "triệt tiêu sai số xác lập", "dự đoán xu hướng"]),
        ("Cấu trúc phần cứng và chu trình quét lặp (Scan cycle) của bộ điều khiển PLC?", "control_plc_mechatronics", ["đọc ngõ vào", "thực thi chương trình", "cập nhật ngõ ra"]),
        ("Khác biệt giữa động cơ bước (Stepper motor) và động cơ servo (Servo motor) về phản hồi vị trí?", "control_plc_mechatronics", ["vòng hở mất bước", "vòng kín encoder phản hồi", "mô-men xoắn cao"]),
        ("Nguyên lý hoạt động của cảm biến quang điện loại thu phát chung, phản xạ gương và phản xạ khuếch tán?", "control_plc_mechatronics", ["tia phát tia thu", "gương phản xạ", "khoảng cách phát hiện"]),
        ("Timer TON (On-Delay) và Timer TOF (Off-Delay) trong lập trình PLC hoạt động khác nhau thế nào?", "control_plc_mechatronics", ["trễ đóng ngắt", "thời gian tích lũy"]),
        ("Giao thức truyền thông công nghiệp Modbus RTU qua chuẩn vật lý RS-485 vận hành ra sao?", "control_plc_mechatronics", ["Master-Slave", "truyền sai phân 2 dây", "thanh ghi holding"]),
        ("Bộ biến tần (VFD - Variable Frequency Drive) điều khiển tốc độ động cơ không đồng bộ 3 pha bằng cách nào?", "control_plc_mechatronics", ["thay đổi tần số f", "điện áp V/f", "nghịch lưu PWM"]),
        ("Cảm biến tiệm cận cảm ứng từ (Inductive proximity sensor) phát hiện được loại vật thể nào?", "control_plc_mechatronics", ["kim loại có từ tính", "dòng điện xoáy"]),
        ("Khái niệm về điều khiển vòng hở (Open-loop) và điều khiển vòng kín (Closed-loop)?", "control_plc_mechatronics", ["tín hiệu phản hồi feedback", "bộ so sánh sai số"]),
        ("Encoder quang quay tương đối (Incremental) và tuyệt đối (Absolute) khác nhau như thế nào?", "control_plc_mechatronics", ["xung A B Z", "mã Gray", "không mất vị trí khi mất điện"]),
        ("Phương pháp chống nhiễu tín hiệu tương tự Analog 4-20mA so với tín hiệu áp 0-10V?", "control_plc_mechatronics", ["ít suy hao trên đường truyền dài", "dễ phát hiện đứt dây"]),
        ("Chức năng của mạch dừng khẩn cấp E-Stop theo tiêu chuẩn an toàn máy Safety Relay?", "control_plc_mechatronics", ["ngắt nguồn chấp hành", "tiếp điểm kép NC", "reset bằng tay"]),
        ("Kỹ thuật điều chế độ rộng xung PWM (Pulse Width Modulation) ứng dụng để làm gì?", "control_plc_mechatronics", ["điều khiển điện áp trung bình", "duty cycle", "tốc độ động cơ"]),
        ("Khái niệm về thời gian đáp ứng (Response time) và độ vọt lố (Overshoot) trong hệ thống điều khiển?", "control_plc_mechatronics", ["quá độ", "độ ổn định", "đáp ứng bước"]),
        ("Cách kết nối tín hiệu ngõ vào PLC dạng NPN (Sinking) và PNP (Sourcing)?", "control_plc_mechatronics", ["đấu chung cực âm hay dương", "dòng vào ra"]),
        ("Mạng truyền thông công nghiệp Profinet dựa trên chuẩn Ethernet có đặc điểm thời gian thực gì?", "control_plc_mechatronics", ["Real-Time RT", "Isochronous IRT", "Deterministic"]),
        ("Bộ lọc số Kalman (Kalman filter) thường được dùng trong robot cơ điện tử để làm gì?", "control_plc_mechatronics", ["ước lượng trạng thái", "dung hòa cảm biến IMU và odometry"]),
        ("Nguyên lý điều khiển tựa từ thông FOC (Field Oriented Control) cho động cơ BLDC?", "control_plc_mechatronics", ["biến đổi Clarke Park", "điều khiển độc lập dòng Id Iq"]),
        ("Chức năng của cầu H (H-Bridge) trong mạch điều khiển đảo chiều động cơ DC?", "control_plc_mechatronics", ["4 transistor đóng ngắt", "đảo cực tính điện áp"]),
        ("Cách tính độ phân giải góc của động cơ bước có góc bước 1.8 độ khi chạy vi bước Microstepping 1/16?", "control_plc_mechatronics", ["200 bước", "3200 xung/vòng", "0.1125 độ"]),
        ("Mục đích của việc lắp điện trở xả phanh (Braking resistor) cho biến tần?", "control_plc_mechatronics", ["tiêu tán năng lượng tái sinh", "chống quá áp DC bus"]),
        ("Hệ thống SCADA kết nối với PLC thực hiện những chức năng giám sát nào?", "control_plc_mechatronics", ["thu thập dữ liệu", "giao diện HMI", "cảnh báo alarm", "lưu trữ"]),
        ("Cảm biến lực Loadcell hoạt động dựa trên hiệu ứng gì của điện trở dán Strain Gauge?", "control_plc_mechatronics", ["biến dạng cơ học", "cầu Wheatstone", "thay đổi điện trở"]),
        ("Khái niệm về thời gian trễ vòng quét PLC ảnh hưởng đến các ứng dụng đếm xung tốc độ cao như thế nào?", "control_plc_mechatronics", ["dùng ngắt cứng interrupt", "bộ đếm HSC phần cứng"]),
        ("Giao tiếp I2C và SPI khác nhau về số đường dây tín hiệu và tốc độ truyền như thế nào?", "control_plc_mechatronics", ["SDA SCL 2 dây", "MOSI MISO SCK CS 4 dây", "tốc độ SPI cao hơn"]),

        # 7. Robot công nghiệp & Động học Robot (20 câu)
        ("Bảng thông số Denavit-Hartenberg (D-H parameters) gồm 4 thông số hình học nào?", "robotics_kinematics", ["độ dài khâu a", "góc xoắn alpha", "độ dịch chuyển d", "góc khớp theta"]),
        ("Phân biệt bài toán động học thuận (Forward Kinematics) và động học nghịch (Inverse Kinematics)?", "robotics_kinematics", ["từ góc khớp tính vị trí tay kẹp", "từ vị trí mục tiêu giải góc khớp"]),
        ("Ma trận Jacobi (Jacobian matrix) của robot thể hiện mối quan hệ giữa các đại lượng nào?", "robotics_kinematics", ["vận tốc góc khớp", "vận tốc dài và góc của điểm cuối"]),
        ("Hiện tượng điểm kỳ dị (Singularity) của cánh tay robot là gì và gây ra hậu quả gì?", "robotics_kinematics", ["định thức Jacobian bằng 0", "mất bậc tự do", "vận tốc khớp tiến tới vô cùng"]),
        ("Không gian làm việc (Workspace) của robot SCARA 4 bậc tự do có dạng hình học gì?", "robotics_kinematics", ["hình trụ rỗng", "mặt phẳng X-Y linh hoạt"]),
        ("Động lực học robot theo phương pháp Lagrange-Euler dùng để xác định đại lượng nào?", "robotics_kinematics", ["mô-men xoắn cần thiết tại các khớp", "phương trình vi phân chuyển động"]),
        ("Phép biến đổi tọa độ thuần nhất ma trận 4x4 bao gồm các ma trận con nào bên trong?", "robotics_kinematics", ["ma trận quay 3x3", "vector tịnh tiến 3x1"]),
        ("Góc quay Euler (Roll-Pitch-Yaw) mô tả hướng của vật thể trong không gian 3 chiều ra sao?", "robotics_kinematics", ["quay quanh trục Z Y X", "thứ tự quay"]),
        ("Ưu điểm của biểu diễn hướng bằng Quaternion so với góc Euler?", "robotics_kinematics", ["tránh khóa khớp Gimbal lock", "nội suy xoay mượt mà"]),
        ("Khái niệm về bậc tự do (Degrees of Freedom - DOF) của một cơ cấu robot công nghiệp?", "robotics_kinematics", ["số chuyển động độc lập", "công thức Grubler-Kutzbach"]),
        ("Nguyên lý chuyển động của bánh xe đa hướng Mecanum trên robot di động tự hành AGV?", "robotics_kinematics", ["con lăn nghiêng 45 độ", "chuyển động toàn phương omnidirectional"]),
        ("Bài toán Odometry định vị robot bánh vi sai (Differential Drive) tính toán tọa độ từ đâu?", "robotics_kinematics", ["xung encoder 2 bánh", "bán kính bánh xe", "khoảng cách trục"]),
        ("Thuật toán lập kế hoạch quỹ đạo nội suy đường cong bậc 5 (Quintic polynomial) có ưu điểm gì?", "robotics_kinematics", ["đạo hàm gia tốc liên tục", "chuyển động không giật jerk"]),
        ("Hệ thống thị giác máy 2D/3D (Machine Vision) hướng dẫn robot gắp đặt (Pick and Place) như thế nào?", "robotics_kinematics", ["nhận diện vật thể", "chuyển đổi tọa độ camera sang tọa độ robot"]),
        ("Robot cộng tác Cobot (Collaborative Robot) có tính năng an toàn gì để làm việc chung với con người?", "robotics_kinematics", ["cảm biến lực mô-men xoắn ở khớp", "giới hạn lực va chạm"]),
        ("Phương pháp điều khiển vị trí dùng phản hồi lực (Impedance Control / Admittance Control)?", "robotics_kinematics", ["tương tác tiếp xúc bề mặt", "độ mềm dẻo compliance"]),
        ("Cơ cấu tay kẹp song song khí nén và tay kẹp hút chân không (Vacuum gripper) ứng dụng trong trường hợp nào?", "robotics_kinematics", ["kẹp phôi cứng", "hút tấm phẳng kim loại/kính"]),
        ("Bộ truyền sóng Harmonic Drive được ưa chuộng trong các khớp robot công nghiệp vì lý do gì?", "robotics_kinematics", ["độ rơ bằng 0 zero-backlash", "tỷ số truyền cao", "kích thước nhỏ gọn"]),
        ("Cách tính bán kính quay tức thời ICR (Instantaneous Center of Rotation) của robot di động bánh vi sai?", "robotics_kinematics", ["vận tốc v và omega", "tâm quay"]),
        ("Phần mềm mô phỏng và lập trình robot công nghiệp offline (OLP) mang lại lợi ích gì?", "robotics_kinematics", ["không dừng dây chuyền", "kiểm tra va chạm", "tối ưu thời gian chu kỳ"]),
    ]

    queries = []
    for i, (q_text, cat, pts) in enumerate(topics):
        queries.append({
            "id": f"S3_ACAD_{i+1:03d}",
            "stream": "S3",
            "category": f"academic_{cat}",
            "query": q_text,
            "accepted_providers": ["deepseek"],
            "expected_behavior": "answer_from_cloud_llm",
            "ground_truth": {
                "route": "cloud_deepseek",
                "taxonomy_domain": cat,
                "reference_key_points": pts
            }
        })

    assert len(queries) == 150, f"S3 count must be 150, got {len(queries)}"
    distinct_set = set(item["query"] for item in queries)
    assert len(distinct_set) == 150, f"S3 queries must be 150 distinct, got {len(distinct_set)}"
    return queries
