# BÀN GIAO TOÀN BỘ PHIÊN LÀM VIỆC & NGỮ CẢNH TỪ CLAUDE SANG CODEX (GPT-6.1 SOL)

## 1. Vai trò của Codex (cx/gpt-6.1-sol)
Theo quy chế phối hợp đa agent tại `AGENTS.md` và `GEMINI.md`:
- **Codex (`cx/gpt-6.1-sol`)**: Đảm nhiệm vị trí **Senior Architect, Reviewer & Critic** thay thế Claude Code (vừa chạm hạn mức token/quota). Codex chịu trách nhiệm phản biện độc lập, đánh giá thiết kế thuật toán, chỉ đạo các quyết định kiến trúc và nghiệm thu code.
- **Gemini**: Host Orchestrator & Implementer trong Antigravity IDE (khảo sát codebase, viết code, chạy build/test/simulation, thu thập dữ liệu ROSBag thực tế).

---

## 2. Bối cảnh Hệ thống & Mục tiêu Đề tài
- **Môi trường**: Robot ADAM hoạt động trong mô phỏng Gazebo Harmonic + ROS 2 Jazzy, bản đồ thực tế Hành lang Tầng 3 Nhà X (IUH X03).
  - Chiều rộng hành lang: ~1.8 m (tường Nam tại $y \approx 10.0$ m, tường Bắc tại $y \approx 11.8$ m, tim đường $y \approx 10.9$ m).
- **Trạng thái Kịch bản**:
  - **Case 1 (Đối đầu - Opposing Pedestrian)**: ĐÃ HOÀN THÀNH 100% VÀ NGHIỆM THU CHÍNH THỨC (vượt qua 3/3 run liên tiếp đạt chuẩn bit-exact).
  - **Case 2 (Cắt ngang - Crossing Pedestrian)**: Đang trong giai đoạn nghiệm thu thực nghiệm.

---

## 3. Tiêu chí Nghiệm thu Khắt khe Case 2 (Locked Acceptance Gates)
1. **Phanh nhường đường chủ động (`crossing_yield['pass'] == True`)**:
   - Robot phải phanh giảm tốc/dừng nhường đường khi người đi bộ cắt ngang hành lang.
   - Sau khi người rời khỏi hành lang va chạm (`clear_sim_s`), robot phải phục hồi vận tốc $\ge 0.30$ m/s trong vòng $\le 3.0$ s (`recovery_sim_s <= 3.0`).
2. **Khoảng cách an toàn (`clearance >= 0.25 m`)**:
   - Khoảng cách hình học 2D thực tế giữa footprint robot và người không được dưới $0.25$ m (Sàn hợp đồng tuyệt đối $\ge 0.10$ m).
3. **Tiếp xúc vật lý**: Tuyệt đối `contact_samples == 0`.
4. **Vận tốc**: `speed_pass == True`, không crawl ngoài cửa sổ nhường đường.
5. **Độ chính xác Navigation**: Sai số vị trí tại đích `pho_truong_khoa_b` và trạm `home` $< 10.0$ cm.
6. **Tính ổn định**: Đạt liên tiếp 3 run sạch (Consistency Gate).

---

## 4. Nâng cấp Kiến trúc v1.4 vừa thực hiện
- File trung tâm: `scripts/dynamic_speed_guard.py`
  1. `YieldLatch`: Nâng cấp cơ chế tính clearance sang **2D Rotated Footprint Clearance** thực thụ dựa trên góc yaw của robot:
     $$bx = c \cdot dx + s \cdot dy, \quad by = -s \cdot dx + c \cdot dy$$
     $$clr = \sqrt{\max(|bx| - 0.27, 0)^2 + \max(|by| - 0.265, 0)^2} - 0.25$$
     Cơ chế nhả phanh sớm an toàn:
     `cleared = (not (inside or approaching)) or (has_crossed and moving_away and abs(lateral) >= 0.52 and clr >= 0.25)`
  2. `AdvisoryLimiter`: Tăng tốc độ xả trần `rate` từ $0.4$ lên $1.0$ m/s$^2$ trong node production để tránh độ trễ nhân đôi với Nav2 MPPI controller.
- Hợp đồng tĩnh v1.4: Lưu tại `outputs/STATIC_ACCEPTANCE_CONTRACT_v1.4.json` (SHA-256 `06ea844f2d79cc7eb8400a511f42189389095ac9eced75d22f4e86354aca8abd`).
- Kết quả test kiểm chứng:
  - Unit test `test_v13.py`: PASS.
  - Scenario test: 147/147 test scenarios PASS (8.58s).
  - Replay fixtures: 9/9 PASS (bảo toàn 0 false imminent trên 5 fixture Case 1 Opposing).

---

## 5. Kết quả Thực nghiệm Nghiệm thu v1.4
- **Run 1 (`acceptance_v14_run1`) - PASS 100% HOÀN HẢO**:
  - `Overall Pass: True` (Exit code 0).
  - `Crossing Yield: True` (Thời gian phục hồi: **2.264 s** $\le 3.0$ s, vượt chuẩn $0.74$ s).
  - `Clearance: 0.2646 m` (**26.46 cm** $\ge 25.0$ cm).
  - `Contacts: 0`.
  - `Goal XY Error: 5.46 cm`, `Home XY Error: 2.81 cm`.
- **Run 2 (`acceptance_v14_run2`) - SUÝT SOÁT**:
  - `Clearance: 0.3649 m` (**36.49 cm** - rất an toàn).
  - `Contacts: 0`, Goal Error: $5.93$ cm, Home Error: $3.16$ cm.
  - `Crossing Yield: False` do `recovery_sim_s = 3.722 s` (> 3.0 s).

---

## 6. Phân tích Hiện tượng Run 2 & Vấn đề Cần Codex Quyết định
- **Quan sát chi tiết Run 1 vs Run 2**:
  - Ở cả 2 run, `YieldLatch` và `dynamic_speed_guard` đều nhả trần tốc độ rất sớm (Run 1 nhả lúc $26.84$ s, Run 2 nhả lúc $27.44$ s — đều $\le 0.8$ s sau khi người rời hành lang).
  - Tuy nhiên, trong Run 2, robot dừng ở $y = 10.75$ (gần tim đường hơn). Khi nhả phanh, người đi bộ đã đi tới mép tường Nam ($y \approx 10.10$) và dừng lại.
  - MPPI Controller nhìn thấy track người đứng yên ở mép tường Nam nên kích hoạt `AdamPredictiveCritic`. MPPI bẻ lái sang phía Bắc ($w \approx -0.25$ rad/s) trong khoảng thời gian $t = 28.46 \to 29.50$ s để tạo clearance cực lớn ($36.49$ cm). Cú đánh lái này kìm vận tốc tịnh tiến ở mức $0.05$ m/s trong $1.0$ s trước khi tăng tốc vọt lên $0.306$ m/s tại $t = 30.379$ s.
- **Vấn đề Codex cần thẩm định**:
  1. Trong `dynamic_speed_guard.py`: Khi track người cắt ngang đã hoàn thành crossing (`has_crossed == True`) và đã dừng lại sát tường (`vx, vy < 0.12`), nó có nên tiếp tục xuất bản `body_cloud` ($0.80$ m) hoặc `cloud` ($1.5$ m) lớn đẩy vào MPPI không? Hay nên giảm bán kính ảo của track đã dừng sang trạng thái chướng ngại tĩnh tiêu chuẩn?
  2. Định hướng kỹ thuật tối ưu nhất để chuỗi 3 run đạt $100\%$ PASS liên tiếp: Recovery $\le 3.0$ s và Clearance $\ge 0.25$ m.
