"""
tools/ai_bench/corpus_data/recording_prompts.py

150 câu thoại độc lập hoàn toàn, không có bất kỳ tiền tố hay hậu tố khuôn mẫu nào.
Phục vụ thu âm thật:
- Calibration: 80 câu Standard
- Held-out: 70 câu (20 câu Standard Held-out + 50 câu Domain Technical Held-out)

Đảm bảo:
1. set(calibration) & set(held_out) == empty set (Zero data leakage).
2. Domain Technical Held-out đúng 50 câu độc lập (thỏa mãn min_samples = 50 cho gate WER).
3. 100% câu văn tự nhiên, phản ánh thực tế người nói.
"""

def get_recording_prompts() -> list:
    # 80 câu Standard Calibration (hoàn toàn phân biệt)
    std_calibration = [
        "Xin chào robot ADAM, bạn có khỏe không?",
        "Cho mình hỏi Văn phòng Giáo vụ Khoa Cơ khí nằm ở phòng nào?",
        "Làm sao để đi đến phòng làm việc của thầy Trưởng khoa Nguyễn Đức Nam?",
        "Tòa nhà X của khoa Công nghệ Cơ khí có bao nhiêu tầng vậy bạn?",
        "Mình muốn gặp thầy Phó Trưởng khoa Đường Công Truyền thì đến phòng nào?",
        "Khoa Cơ khí hiện đang đào tạo những ngành đại học chính quy nào?",
        "Thời gian đào tạo chương trình kỹ sư cơ khí là mấy năm?",
        "Thủ tục xin cấp giấy xác nhận sinh viên nộp ở đâu?",
        "Phòng X03.01A là phòng gì và có chức năng thế nào?",
        "Phòng X03.01B có phải là nơi làm việc của thầy Trưởng khoa không?",
        "Bạn có thể cho mình biết số điện thoại của Văn phòng Giáo vụ không?",
        "Khoa Cơ khí có bao nhiêu phòng ban được đặt trên Lầu 3?",
        "Chuyên viên giáo vụ khoa làm việc vào những khung giờ nào trong tuần?",
        "Thầy Phó Trưởng khoa Nguyễn Viễn Quốc làm việc tại phòng số mấy?",
        "Cho mình hỏi phòng thực hành máy tính CAD CAM ở vị trí nào?",
        "Làm thế nào để liên hệ trực tiếp với Ban chủ nhiệm khoa?",
        "Khoa Công nghệ Cơ khí nằm ở khu vực nào trong khuôn viên trường?",
        "Cảm ơn robot ADAM đã hướng dẫn tận tình nhé.",
        "Bạn có thể nhắc lại thông tin phòng ban vừa rồi giúp tôi được không?",
        "Chúc bạn một ngày làm việc thật vui vẻ và hiệu quả nhé robot.",
        "Phòng X03.02A là phòng làm việc của ai vậy bạn?",
        "Phòng X03.02B có chức năng quản lý mảng công tác nào của khoa?",
        "Thầy Nguyễn Đức Nam thuộc bộ môn nào trong khoa Cơ khí?",
        "Thầy Đường Công Truyền sinh hoạt chuyên môn tại bộ môn nào?",
        "Thầy Nguyễn Viễn Quốc phụ trách chuyên môn về mảng gì?",
        "Cho mình xin địa chỉ thư điện tử của thầy Trưởng khoa?",
        "Địa chỉ email của thầy Phó Trưởng khoa Đường Công Truyền là gì?",
        "Email công vụ của thầy Nguyễn Viễn Quốc là gì vậy bạn?",
        "Muốn nộp đơn xin hoãn thi học kỳ thì liên hệ phòng nào?",
        "Phòng X03.01A có giải đáp thắc mắc về lịch thi không?",
        "Phòng giáo vụ khoa có hỗ trợ sinh viên về lịch học không?",
        "Sinh viên muốn đăng ký học phần thì liên hệ ai tại khoa?",
        "Văn phòng Đoàn Hội sinh viên khoa Cơ khí nằm ở đâu?",
        "Khoa mình có bao nhiêu chuyên ngành đào tạo đại học?",
        "Ngành Công nghệ Kỹ thuật Cơ khí có mã ngành là bao nhiêu?",
        "Ngành Chế tạo máy có thời gian đào tạo bao nhiêu tín chỉ?",
        "Sinh viên ngành Cơ điện tử tốt nghiệp được cấp bằng gì?",
        "Khoa Cơ khí có chương trình đào tạo thạc sĩ không?",
        "Mã ngành của chương trình Thạc sĩ Kỹ thuật Cơ khí là gì?",
        "Phòng thí nghiệm Cơ Điện Tử có mã số phòng là bao nhiêu?",
        "Phòng X03.03 phục vụ cho những môn học thực hành nào?",
        "Phòng thí nghiệm Tự Động Hóa nằm ở vị trí nào trên Lầu 3?",
        "Mã phòng của Phòng Khí nén Thủy lực là phòng nào?",
        "Phòng X03.05 có những thiết bị thực hành chuyên ngành gì?",
        "Phòng Trưởng bộ môn Cơ điện tử có mã phòng là gì?",
        "Phòng X03.07 là phòng thí nghiệm gì của khoa Cơ khí?",
        "Phòng thí nghiệm Nhà Máy Thông Minh nghiên cứu công nghệ gì?",
        "Phòng thực hành CAD CAM CAE có mã hiệu phòng là gì?",
        "Phòng X03.08 trang bị những hệ thống máy tính như thế nào?",
        "Phòng thực hành CNC 1 nằm ở phòng số mấy của nhà X?",
        "Phòng X03.09 có những loại máy công cụ gia công nào?",
        "Phòng thí nghiệm Đo Lường nằm ở phòng nào trên tầng 3?",
        "Phòng X03.10 phục vụ đo kiểm những chỉ tiêu kỹ thuật nào?",
        "Phòng thực hành CNC 2 khác gì so với phòng CNC 1?",
        "Phòng X03.11 có những máy CNC nhiều trục nào?",
        "Phòng thực hành In 3D và Cắt dây EDM có mã phòng là gì?",
        "Phòng X03.12 có những công nghệ tạo mẫu nhanh nào?",
        "Phòng Bộ môn Cơ sở Thiết kế Máy đặt ở lầu mấy nhà X?",
        "Phòng X02.02 là văn phòng làm việc của những thầy cô nào?",
        "Thầy Đặng Hoàng Minh hiện giữ chức vụ gì trong bộ môn?",
        "Số điện thoại liên hệ của thầy Đặng Hoàng Minh là bao nhiêu?",
        "Thầy Đặng Hoàng Minh có học hàm học vị gì trong khoa?",
        "Khoa Cơ khí có những bộ môn chuyên môn trực thuộc nào?",
        "Muốn xin giấy giới thiệu thực tập tốt nghiệp thì gặp ai?",
        "Đơn xin chuyển ngành học nộp tại phòng nào của khoa?",
        "Làm sao để biết điểm rèn luyện học kỳ của sinh viên?",
        "Thời gian làm việc buổi sáng của văn phòng khoa từ mấy giờ?",
        "Buổi chiều văn phòng giáo vụ bắt đầu tiếp sinh viên lúc mấy giờ?",
        "Tòa nhà X có lối đi thang máy dành cho sinh viên không?",
        "Cầu thang bộ lên lầu 3 nhà X nằm ở hướng nào vậy bạn?",
        "Sảnh tầng 1 nhà X thường diễn ra những sự kiện gì của trường?",
        "Tôi muốn đăng ký đề tài nghiên cứu khoa học sinh viên thì gặp ai?",
        "Sinh viên năm cuối cần chuẩn bị những gì để bảo vệ đồ án tốt nghiệp?",
        "Thời hạn nộp học phí học kỳ này là ngày nào vậy robot?",
        "Làm thế nào để xin bảng điểm có dấu mộc của nhà trường?",
        "Tôi bị mất thẻ sinh viên thì phải đến phòng nào làm lại?",
        "Khoa mình có câu lạc bộ học thuật nào dành cho sinh viên cơ khí?",
        "Lễ tốt nghiệp và trao bằng kỹ sư thường được tổ chức vào tháng mấy?",
        "Cảm ơn bạn rất nhiều vì đã cung cấp thông tin hữu ích.",
        "Hẹn gặp lại bạn trong những lần ghé thăm trường tiếp theo.",
    ]
    assert len(std_calibration) == 80, f"std_calibration must be 80, got {len(std_calibration)}"
    assert len(set(std_calibration)) == 80, "std_calibration must be unique"

    # 20 câu Standard Held-out (hoàn toàn khác 80 câu calibration ở trên)
    std_held_out = [
        "Chào buổi sáng robot ADAM, hôm nay thời tiết sảnh nhà X thế nào?",
        "Chỉ đường giúp tôi từ sảnh chính lên Văn phòng Khoa Công nghệ Cơ khí?",
        "Tôi có hẹn công tác với thầy Trưởng khoa Nguyễn Đức Nam lúc chín giờ.",
        "Thầy Phó Trưởng khoa Đường Công Truyền có đang ở phòng X03.02A không?",
        "Tôi là phụ huynh muốn tìm hiểu thông tin tuyển sinh ngành Cơ điện tử.",
        "Ngành Công nghệ Kỹ thuật Chế tạo máy năm nay xét tuyển những tổ hợp nào?",
        "Văn phòng tiếp đón cựu sinh viên về thăm trường nằm ở khu vực nào?",
        "Sinh viên muốn liên hệ cố vấn học tập của khóa mới thì đến phòng nào?",
        "Tôi cần nộp giấy chứng nhận tạm hoãn nghĩa vụ quân sự tại bàn nào?",
        "Phòng X03.01B có tiếp khách ngoài giờ hành chính hay không bạn?",
        "Khoa Cơ khí có hỗ trợ sinh viên tìm kiếm học bổng doanh nghiệp không?",
        "Cho mình hỏi thủ tục phúc khảo điểm thi kết thúc học phần diễn ra thế nào?",
        "Lịch tiếp sinh viên của Ban chủ nhiệm khoa vào những ngày nào trong tuần?",
        "Phòng thực hành đo lường cơ khí có mở cửa cho sinh viên tự học không?",
        "Khoa mình có liên kết đào tạo với các doanh nghiệp sản xuất nào?",
        "Sinh viên có được mượn phòng thí nghiệm ngoài giờ để làm đồ án không?",
        "Muốn đăng ký tham gia hội thi tay nghề cơ khí thì liên hệ thầy cô nào?",
        "Khu vực xưởng thực hành cơ khí nặng đặt ở tòa nhà nào trong trường?",
        "Rất cảm ơn sự hỗ trợ nhiệt tình và chu đáo của robot ADAM.",
        "Tạm biệt robot ADAM, chúc bạn hoàn thành tốt ca trực hướng dẫn hôm nay.",
    ]
    assert len(std_held_out) == 20, f"std_held_out must be 20, got {len(std_held_out)}"
    assert len(set(std_held_out)) == 20, "std_held_out must be unique"
    assert len(set(std_calibration) & set(std_held_out)) == 0, "Leakage between std calibration and held-out!"

    # 50 câu Domain Technical Held-out (đủ N >= 50 cho gate WER, không trùng nhau)
    domain_held_out = [
        "Nguyên lý làm việc và ưu nhược điểm của bộ truyền trục vít bánh vít trong hộp giảm tốc?",
        "Giải thích ký hiệu dung sai kích thước phi 50 H7 trên k6 trên bản vẽ chi tiết máy?",
        "Phân biệt sự khác nhau giữa phương pháp phay thuận và phay nghịch trên máy phay CNC?",
        "Mục đích của các phương pháp nhiệt luyện thép gồm tôi, ram, ủ và thường hóa chi tiết?",
        "Định luật Pascal và nguyên lý truyền tải áp suất trong hệ thống truyền động thủy lực?",
        "Nguyên lý thuật toán điều khiển PID tác động của 3 khâu tỷ lệ, tích phân và vi phân?",
        "Bốn thông số hình học Denavit Hartenberg gồm những đại lượng nào của cánh tay robot?",
        "Ý nghĩa của độ nhám bề mặt Ra và Rz trong gia công cơ khí chính xác theo tiêu chuẩn?",
        "Động cơ bước và động cơ servo khác nhau ở đặc tính phản hồi vòng kín và vòng hở thế nào?",
        "Các dạng hỏng chủ yếu của bộ truyền bánh răng trụ răng nghiêng trong máy công nghiệp?",
        "Ý nghĩa của hệ thống lỗ cơ bản và hệ thống trục cơ bản theo tiêu chuẩn dung sai lắp ghép?",
        "Quy tắc 6 điểm định vị khi gá đặt chi tiết dạng hộp trong gia công cắt gọt kim loại?",
        "Tổ chức tế vi Martensite được hình thành như thế nào trong quá trình làm nguội tôi thép?",
        "Chức năng của van an toàn và van giảm áp trong trạm nguồn thủy lực áp suất cao?",
        "Khái niệm về điều khiển vòng hở và điều khiển vòng kín trong hệ thống điều khiển tự động?",
        "Ma trận Jacobi của robot thể hiện mối quan hệ giữa vận tốc góc khớp và điểm cuối?",
        "Tại sao trên bộ truyền đai dẹt thường xảy ra hiện tượng trượt trơn và trượt đàn hồi?",
        "Nguyên lý cấu tạo và cách đọc chỉ số trên thước cặp cơ khí có du xích chia vạch?",
        "Mối quan hệ giữa vận tốc cắt, lượng tiến dao và chiều sâu cắt với tuổi bền của dao tiện?",
        "Hiện tượng ram giòn loại một và loại hai của thép hợp kim xảy ra ở nhiệt độ nào?",
        "Khối FRL trong hệ thống khí nén công nghiệp thực hiện những chức năng lọc và bôi trơn gì?",
        "Sự khác biệt giữa Timer TON đóng trễ và Timer TOF ngắt trễ trong lập trình điều khiển PLC?",
        "Không gian làm việc của cánh tay robot công nghiệp được giới hạn bởi những thông số nào?",
        "Công thức tính tỷ số truyền của hệ thống bánh răng vi sai hành tinh nhiều cấp truyền động?",
        "Dung sai vị trí GD&T bao gồm những chỉ tiêu độ đồng tâm, độ vuông góc và độ song song nào?",
        "Khái niệm về cấp chính xác IT từ IT01 đến IT18 được áp dụng như thế nào trong chế tạo máy?",
        "Nguyên lý hoạt động của cảm biến quang điện loại phản xạ gương và phản xạ khuếch tán?",
        "Bộ biến tần điều khiển tốc độ động cơ không đồng bộ ba pha bằng cách biến đổi tần số ra sao?",
        "Phương pháp gia công tia lửa điện EDM dựa trên hiện tượng phóng điện cục bộ trong chất điện môi?",
        "Ý nghĩa của các mã lệnh G-code G00 chạy dao nhanh và G01 nội suy đường thẳng trên máy CNC?",
        "Cách khắc phục hiện tượng rung động gia công làm giảm độ bóng bề mặt chi tiết trên máy phay?",
        "Cơ chế bôi trơn thủy động trong ổ trượt chịu tải trọng hướng tâm lớn vận hành ra sao?",
        "Nguyên nhân gây ra hiện tượng tự hãm của bộ truyền trục vít khi góc nâng ren nhỏ hơn góc ma sát?",
        "Phân tích các thành phần lực cắt tác dụng lên dao tiện ngoài trong quá trình tiện dọc trục?",
        "Phương pháp đo độ cứng kim loại theo thang đo Rockwell HRC và thang đo Brinell HB khác nhau thế nào?",
        "Ảnh hưởng của nguyên tố Crom và Niken trong thành phần thép không gỉ Austenitic chống ăn mòn?",
        "Hiện tượng xâm thực bọt khí trong bơm dầu thủy lực gây ra tiếng ồn và hư hỏng như thế nào?",
        "Chức năng của bình tích áp thủy lực nạp khí nitơ trong việc giảm chấn và dự trữ áp suất?",
        "Nguyên lý cấu tạo của van đảo chiều khí nén năm cửa hai vị trí điều khiển bằng cuộn hút điện?",
        "Encoder quang quay tương đối phát ra các xung pha A, B và xung chuẩn Z như thế nào?",
        "Phương pháp chống nhiễu cho đường truyền tín hiệu dòng điện tương tự bốn đến hai mươi miliampe?",
        "Bài toán động học thuận và động học nghịch của robot nối tiếp sáu bậc tự do khác nhau ra sao?",
        "Hiện tượng điểm kỳ dị của cánh tay robot xảy ra khi định thức ma trận Jacobi bằng không?",
        "Cơ cấu tay kẹp song song dẫn động bằng khí nén ứng dụng trong dây chuyền gắp đặt tự động?",
        "Đặc điểm độ rơ bằng không và tỷ số truyền cao của hộp giảm tốc sóng Harmonic Drive trong robot?",
        "Khái niệm về chuỗi kích thước công nghệ và phương pháp giải chuỗi theo điều kiện cực đại cực tiểu?",
        "Ý nghĩa của ký hiệu miền dung sai lỗ H7 và miền dung sai trục h6 trong mối ghép tiêu chuẩn?",
        "Công nghệ cắt kim loại bằng tia nước áp lực cao pha hạt mài có ưu thế gì so với cắt nhiệt?",
        "Mã chu trình khoan sâu ngắt phoi G83 trên máy phay CNC hoạt động theo từng bước như thế nào?",
        "Nguyên lý điều khiển tựa từ thông FOC cho động cơ xoay chiều đồng bộ nam châm vĩnh cửu?",
    ]
    assert len(domain_held_out) == 50, f"domain_held_out must be 50, got {len(domain_held_out)}"
    assert len(set(domain_held_out)) == 50, "domain_held_out must be unique"
    assert len(set(std_calibration) & set(domain_held_out)) == 0, "Leakage with calibration!"
    assert len(set(std_held_out) & set(domain_held_out)) == 0, "Overlap in held-out!"

    prompts = []
    # Nạp 80 câu calibration
    for i, txt in enumerate(std_calibration):
        prompts.append({
            "prompt_id": f"REC_CAL_{i+1:03d}",
            "split": "calibration",
            "category": "standard_interaction",
            "text": txt
        })

    # Nạp 20 câu standard held-out
    for i, txt in enumerate(std_held_out):
        prompts.append({
            "prompt_id": f"REC_HLD_STD_{i+1:03d}",
            "split": "held_out",
            "category": "standard_held_out",
            "text": txt
        })

    # Nạp 50 câu domain technical held-out
    for i, txt in enumerate(domain_held_out):
        prompts.append({
            "prompt_id": f"REC_HLD_DOM_{i+1:03d}",
            "split": "held_out",
            "category": "domain_mechanical_held_out",
            "text": txt
        })

    assert len(prompts) == 150, f"Total prompts must be 150, got {len(prompts)}"
    all_texts = [p["text"] for p in prompts]
    assert len(set(all_texts)) == 150, "All 150 prompts must be strictly distinct!"
    return prompts
