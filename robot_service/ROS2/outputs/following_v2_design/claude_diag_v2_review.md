# Claude review: diagnostic_v2_headway_1 + đề xuất bỏ điểm dừng 1 (2026-11-04)

## Quyết định: KHÔNG chấp nhận bỏ điểm dừng 1
1. Trái quyết định user đã chốt ("vẫn giữ lần dừng thứ nhất ở x = 2.5 m").
2. Che giấu một lỗi kẹt thật: người dừng / đi lại là hành vi đời thực; robot kẹt 20 s là lỗi robustness.
3. Không xử lý cơ chế lỗi: robot kẹt ở điểm dừng 2 (chuyển đi → dừng), và kịch bản đề xuất VẪN giữ đúng chuyển đi → dừng ở x = 1.0.

## Bằng chứng (run diagnostic_v2_headway_1, guard 82a218ae, scenario cecdfec8)
- Global plan quanh người (x ∈ [0.5, 1.6]) vòng lên y ≈ 11.55 → cách tâm người (y 10.65) 0.90 m: đủ chỗ vượt.
- Kẹt ở front ≈ 0.8, lat ≈ 0.4: COSTDIAG coll 610 / 165 / 454 / 635 trên 1800 (45.5 / 49.5 / 51.5 / 53.5 s), vx1030 = 0 → bẫy hình học
  sát đĩa body (L2 r 0.4).
- Robot vào bẫy vì guard: 27–43 s chuyển following ↔ beside liên tục (lat 0.53–0.66 quanh BESIDE_LAT 0.60, không hysteresis) →
  trần 0.35 thay vì giữ khoảng cách 1.2 m khi người đang giảm tốc. Đến 44.3 s mới stopped_behind ở front 1.2, lat 0.59. Sau đó
  passing (khe 1.3) và giữ tới timeout 15 s (59.8 s) nhưng robot không thoát được.
- Critic không dẫn hướng vượt:
  (a) 18 / 20 dòng "lane blocked" có probe = tâm người → trục vượt (0, 0). Nguyên nhân: passingAxis cho body đang đi dùng
      corridorAxis(v) (đảo chiều v) → với người ĐI CÙNG CHIỀU, trục ngược path → passingAxisAligned = false → trục 0 → probe
      nằm trên đĩa LETHAL → cost 254. Xảy ra cả lúc người đang giảm tốc (ước lượng vẫn ≥ 0.15).
  (b) Người đã đứng yên: v1.5 chỉ commit khi path_dist < 0.65 và xóa commit khi ≥ 0.88. Plan đã vòng ra 0.90 → không có commit.
- Phân tích của Gemini đúng ở triệu chứng (cự ly 0.78, cost 254) nhưng sai nguyên nhân: không phải do "robot quay về tâm vì
  người đi tiếp sau điểm dừng 1".

## Hướng sửa đề xuất (đo trước, một thay đổi mỗi lần)
S1 (guard, Python, replay được, ưu tiên): sửa điều kiện 'beside'. Chỉ coi là ngang hàng khi robot đã THỰC SỰ ở làn vượt:
   |lat| ≥ 0.80 để vào và < 0.70 để ra (hysteresis; tiếp xúc 0.515 + clearance 0.25 ≈ 0.77), HOẶC robot đã ngang thân người
   (front ≤ 0.3). Còn lại áp luật bám / giữ khoảng 1.2 m. Mục tiêu: khi người dừng, robot đứng ở ~1.2 m sau lưng, còn đủ chỗ để
   MPPI lái theo plan vòng (đã có, y 11.55).
   Gate: unit (chuỗi lat 0.53–0.66 không chuyển beside); replay bag này: 27–44 s phải là follow / stopped_behind, không 0.35;
   Case 1 / 2 v1.9 giống hệt; Case 3 cũ không hồi quy.
S2 (critic C++, chỉ khi S1 chưa đủ): trục vượt cho body đi cùng chiều → dùng cardinal của path (như body đứng yên) thay vì 0;
   xem lại cổng path_dist cho body đứng yên khi plan đã vòng. Đổi file khóa → hợp đồng mới + gtest + replay critic.
Sau S1: 1 run chẩn đoán với kịch bản ĐÃ DUYỆT (dừng 1 ở 2.5, dừng 2 ở 1.0).
