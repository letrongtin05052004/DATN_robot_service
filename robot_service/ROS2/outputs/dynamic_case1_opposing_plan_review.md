# Claude phản biện phương án Case 1 (người đi đối đầu), 2026-11-03

Kết luận: khung 5 bước dùng được, nhưng CHƯA trình user được. Có 3 lỗi chặn (B1–B3) và 6 bổ sung.

## Lỗi chặn
B1. "Đã từng PASS opposing_far_cruise" không kế thừa được. far_opposing_summary.json có mtime 03/11 01:32, TRƯỚC
    static cruise / L1 / L2 / L1.1. Codebase hiện tại (9 hash) chưa từng chạy với người thật. Đặc biệt L1.1
    (cổng free-space + hạ cấp) mới chỉ được replay trên fixture, chưa chạy live với người.
B2. Tiêu chí bị hạ so với lần đã đăng ký trước:
    - far_runtime_gate.md: clearance ≥ 0.25 m (lần đó đo được 0.265), kèm ghi chú "không hạ gap". Phương án
      dùng 0.10 m (mặc định clearance_pass của script).
    - Sai số Goal/Home: hợp đồng tĩnh < 10 cm; phương án dùng ≤ 15 cm.
    → Giữ 0.25 m và < 10 cm, hoặc user phải duyệt hạ tiêu chí MỘT CÁCH TƯỜNG MINH trước khi chạy.
B3. Tiêu chí "speed min near obstacle ≥ 0.30" mâu thuẫn với thiết kế: risk_limit chủ động hạ trần 0.35 / 0.45,
    và 0.001 khi va chạm sắp xảy ra. Tiêu chí đúng: speed audit strict của script (phase 'conflict' / 'brake' được
    miễn), stationary_near_obstacle_sim_s, native fails = 0, proactive_pass, coverage / sync PASS. Tức là đúng bộ
    tiêu chí của far gate, không tự nghĩ thêm.

## Bổ sung
1. Khóa cấu hình: chạy `sha256sum -c` cho 9 file của hợp đồng §2 TRƯỚC và SAU (lưu vào thư mục run). Không build.
2. Cô lập phiên: ROS_DOMAIN_ID và GZ_PARTITION riêng (environment_far.sh dùng 76; nên tạo mới), DISPLAY=:1.
   Bước 3 không tự khởi động sim (script không launch) → giữ bước 2, nhưng dùng manage_far_sim.py hoặc env
   hiện có để có dump tham số runtime + hash lib đã install.
3. Ghi rosbag (script KHÔNG ghi): /scan /tf /tf_static /odom /plan /cmd_vel /dynamic_obstacle_tracks
   /dynamic_obstacle_bodies /dynamic_speed_guard/state /speed_limit. Lưu launch log để đếm predict active /
   passing commit / Optimizer fail / Start occupied.
4. Metric mới cho L1.1 (rủi ro lớn nhất): độ trễ từ lúc người vào tầm (scan hit đầu tiên trong FOV 200°, ≤ 5 m)
   tới body / track được publish lần đầu; so với baseline pre-L1.1 (far_opposing / motion_opposing_fixture).
   Ngưỡng đề xuất: trễ thêm ≤ 0.3 s. Đồng thời: không có body giả nào ở chỗ không có người.
5. Ghi rõ đích: --north-destination pho_truong_khoa_b (lần PASS cũ dùng _b; mặc định của script là _a).
6. Phân loại theo ngoại lệ đã ký: crawl sau xoay tại chỗ, ngoài vùng có người → E2 (ghi lại, không tính FAIL
   Case 1); straight_window do hình học → E1. Crawl hoặc dừng trong vùng tương tác với người → tính là FAIL.
   Ghi chú: speed_audit của script chạy chế độ legacy (không có restart_grace 1.5 / latest-plan) → ghi rõ trong
   báo cáo, hoặc bật đúng chế độ như audit tĩnh.

## Quy trình đề xuất
0. sha256 -c (9 file) + gate offline: test_l11 (L11_UNIT_PASS), check_l11_replay (L11_REPLAY_PASS, có
   motion_opposing), check_dynamic_scenarios (146), implementation/check_far_gate.py (lưu ý: KHÔNG nằm trong
   scripts/).
1. Sim + bag + dump tham số. 2. Một run CHẨN ĐOÁN opposing. 3. Nếu PASS theo tiêu chí đã chốt trước: 3 run liên
   tiếp, config không đổi (giống tiêu chuẩn tĩnh). 4. Dọn dẹp; sha256 -c lần nữa; flush bag.
FAIL → giữ nguyên bằng chứng, KHÔNG chỉnh code / tham số trong cùng phiên; gửi Claude phân tích.
