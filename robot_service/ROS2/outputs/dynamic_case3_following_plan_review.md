# Claude phản biện phương án Case 3 (người đi cùng chiều), 2026-11-04

Kết luận: CHƯA trình user. Có 2 việc chặn ở tầng nền tảng (A), 1 quyết định yêu cầu phải hỏi user (B), và phương án cần đảo
thứ tự thành "đo trước, thiết kế sau" (C), giống bài học Case 2.

## A. Nền tảng (chặn)
A1. Hồi quy tĩnh tồn đọng. Từ v1.0 tới v1.9 đã có 9 lần thay đổi, gồm v1.5 sửa C++ predictive_critic.cpp. Mục evidence của
    hợp đồng v1.9 vẫn chỉ là các run tĩnh của v1.0. Theo §8, phải chạy gate offline + 1 run chính thức thùng đơn + tổng duyệt L1.1
    trước khi đổi thêm bất kỳ file khóa nào cho Case 3.
A2. Changelog v1.6–v1.9 trống (file = None, reason = None). Phải bổ sung (file, diff, lý do, người duyệt) để hợp đồng còn
    truy vết được. Claude không review v1.4–v1.9 (giai đoạn Codex).
Ghi nhận: Case 2 v1.9 có 3 run liên tiếp PASS (00:17 / 00:20 / 00:22, clearance 0.34 / 0.34 / 0.30) → đáng tin.

## B. Quyết định của user: bám theo hay vượt?
Hành lang Bắc rộng 2.3 m. Vượt cần ~0.5 (người) + 0.53 (robot) + 2 × 0.25 (clearance) ≈ 1.53 m → khả thi. Code hiện tại
CHỦ ĐỘNG cho vượt người đứng yên: passingCorridor coi body đứng yên (speed < 0.15) phía trước ≤ 4.5 m, lệch ngang ≤ 1.1 m
là passing subject → có passing commit (đây là hành vi đã nghiệm thu cho fixture stopped_scan). Dự thảo "dừng sau người,
không lách vượt" mâu thuẫn trực tiếp với hành vi này. User phải chọn một trong ba:
 (i) luôn bám theo;
 (ii) bám theo khi người đang đi, vượt khi người đứng yên hoặc đi rất chậm (hành vi hiện tại);
 (iii) vượt khi đủ chỗ.

## C. Đánh giá kỹ thuật dự thảo
C1. Không đổi vx_max xuống 0.50: vx_max 0.59 thuộc file khóa và là nền của tiêu chí tĩnh 0.5–0.6. Muốn giới hạn khi bám thì
    dùng /speed_limit động của guard.
C2. Guard hiện đã có hành vi giống ACC thô: người phía trước cùng làn → closest nhỏ → trần 0.50 / 0.45 / 0.35 theo khoảng cách
    (2.6 / 1.4 m). Người dừng (speed < 0.12) bị loại khỏi risk_limit → chỉ còn costmap body (đĩa LETHAL r 0.4) + gap cost của
    MPPI → khoảng dừng do MPPI / inflation quyết định, chưa đo. Phải đo trước khi thêm luật ACC.
C3. Rủi ro L1.1 riêng của Case 3 (quan trọng nhất): người khởi động từ đứng yên ở x = 6.0 khi robot ở Home → static_seen.
    Khi người đi CÙNG CHIỀU ra xa, vùng trước mặt họ nằm trong bóng che của chính họ → chưa từng được quan sát trống →
    fresh_ok có thể không bao giờ True → track bị chặn (không body, không risk, không forecast). Onset v1.3 cũng cần fresh_ok.
    Phải kiểm bằng run chẩn đoán có ground truth.
C4. MPPI khi bám: nhánh dynamic chỉ bật cruise khi passing hoặc far_cruise. Người đi cùng chiều ở gần → conflictBeyondHorizon
    sai → không có cruise → tốc độ do gap cost quyết định. "Khống chế cruiseCost" có thể thừa; sửa C++ chỉ khi số đo chứng minh
    cần.
C5. Pha 4 (người rẽ thoát): cần một lối thoát thật trên tuyến Home → pho_truong_khoa_b. Ứng viên: cửa x = −1.25 (Bắc, rộng
    1.5 m) hoặc x = 4.75. Phải xác nhận cửa trong world đi qua được (link cửa có collision?) trước khi viết quỹ đạo proxy.
C6. Audit following_window: phải định nghĩa HẸP bằng ground truth và chốt TRƯỚC run chẩn đoán. Gợi ý: miễn crawl chỉ khi người
    ở phía trước, cùng làn (|lateral| ≤ 0.6), trong 2.5 m và (người đang dừng HOẶC robot ≥ v_người − 0.05). Ngoài cửa sổ đó áp
    tiêu chí cũ. Không được nới sau khi thấy kết quả.
C7. Tiêu chí đề xuất: clearance ≥ 0.25 m mọi lúc (cùng chuẩn Case 1 / 2); khi người dừng: robot dừng với clearance ≥ 0.50 m
    (tương đương tâm ≥ ~1.02 m), không va chạm; khi người đi: không bám sát dưới d_min (vd 0.8 m tâm); sau khi người thoát:
    v ≥ 0.50 trong ≤ 3 s; Goal / Home < 10 cm; hash 9/9.

## D. Quy trình đề xuất
0. Trả nợ A1 / A2.
1. User quyết B.
2. Hạ tầng test (không thuộc file khóa): thêm case 'following' vào dynamic_scenarios / test_dynamic_navigation (quỹ đạo 4 pha,
   lối thoát hợp lệ, ground truth cả chiều về), audit following_window, criteria.json + hash chốt trước.
3. Run chẩn đoán trên v1.9 KHÔNG đổi code → đo: thời điểm có track / body của người đi ra xa (C3), trần guard theo thời gian,
   khoảng cách bám và khoảng dừng, có passing commit / vượt hay không, cruise on / off.
4. Chỉ khi số đo cho thấy thiếu mới thiết kế MỘT thay đổi bounded + replay (Case 1, Case 2 v1.9, static) → hợp đồng v1.10.
5. 1 run chẩn đoán → 3 run liên tiếp.
