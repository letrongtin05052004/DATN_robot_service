**Kết luận ngắn:** Attempt 11 ở vòng R1 là **FAIL**. Bản thân lần chạy này có thể chấm được, kết quả đã rõ. Tôi ghi BLOCKED vì chưa có cách sửa nào nằm trong các ràng buộc hiện tại mà *chắc chắn* đưa khoảng hở tường về ≥ 0.10 m. Việc đó cần chủ sở hữu (owner) quyết định có gỡ khóa YAML hay không.

```text
CHECKPOINT: ACCEPTANCE
VERDICT: BLOCKED
REVIEWER: Claude Code
MODEL: claude-opus-5-5
REVIEW_ID: grand-tour-acceptance
SOURCE: source_manifest_sha256 = be0e174be6a5b667c31ba06804ea050429151943ee769de7805969ffcf8800ea (bên gọi cung cấp, tôi không tính lại)
EVIDENCE_MANIFEST_SHA256: 646016de13fce58c96aac9ba1f4c0ac9c0ae57663571bafb5ec48fe05f9eaa13 (bên gọi cung cấp, tôi không tính lại)
```

## CRITERIA (attempt 11, R1, CCW)

| ID | Kết quả | Chứng cứ |
|---|---|---|
| M1 | PASS | 9/9 SUCCEEDED (handover đã bỏ P09); Home 8.849 cm ≤ 10; trục 6.73 / 5.75 ≤ 15 cm |
| M2 | **FAIL** | tường 0.0434 m < 0.10; người 0.0713 m < 0.10; hộp 0.1190 m PASS. Không tìm thấy va chạm: hình học không giao nhau và bộ đếm của actor = 0. Nhưng không đạt sàn 0.10 m |
| M3 | PASS | 97.036 ≤ 108.384 m. Vế "không chạy plan vòng" chỉ suy ra gián tiếp từ chiều dài |
| M4 | **FAIL** | 263.9 s ≤ 420 PASS; số recovery = 27 > 0. Manifest đóng băng yêu cầu 0 (`grand_tour_metrics.py:298`) |
| M5 | **FAIL** | lỗi crawl, speed_data, straight_speed, straight_window |
| E-valid D1–D5 | PASS | cả 5 đều valid, sync_missing = 0 |
| D1 | PASS | khoảng hở 0.332, recovery 1.85 s |
| D2 | **FAIL** | person_clearance 0.071, opposing_crawl, passing_side_changed |
| D3 | PASS | khoảng hở 0.286; locked metric PASS |
| D4 (sự kiện) | PASS | khoảng hở người 0.986; \|Δyaw\| 0.568 rad < π/2. Mẫu vi phạm tường nằm *trong* cửa sổ D4, đã tính vào M2 |
| D5 | **FAIL** | opposing_crawl; khoảng hở 0.2506 PASS, chỉ sát mức thiết kế 0.25 |
| Static stall | PASS | — |
| R2, R3 | NOT_RUN | R1 fail nên chuỗi bị reset |
| 3 vòng liên tiếp | FAIL | chưa có vòng nào PASS |

## FINDINGS

**F1 – HIGH – Khoảng hở tường ban công (M2)**
- Theo DESIGN §0, ban công nằm trong khoảng y −14.675 đến −13.325, bề rộng 1.35 m. Tâm robot ở y −13.714, lệch Bắc 0.286 m so với tâm ban công. Yaw +0.374 rad.
- Với footprint vật lý 0.54×0.53, độ vươn theo trục y ≈ 0.27·sin(0.374) + 0.265·cos(0.374) ≈ 0.345 m. Mép robot ở khoảng −13.369, tức cách mặt tường Bắc của ban công 0.044 m. Số này khớp với 0.0434 đo được. Vậy bức tường bị sát là **mặt trong (phía Bắc)** của ban công, không phải lan can.
- Cơ chế: robot lệch sang bên khi bám sau D4 (người đứng ở tâm, y −14.0). Ban công không đủ rộng để vượt. P06 có độ lệch ngang lớn nhất 0.11 m. P07/P08 cũng lệch 3–4 s, giống hiện tượng drift E2 / Issue P1 vẫn còn mở.
- YAML khóa có `footprint_padding: 0.01` (dòng 222 và 264). CostDiagCritic chỉ chặn khi chạm ô lethal. Nghĩa là **không có cơ chế cứng nào giữ sàn 0.10 m với tường**.
- Trong 5 file production chỉ giảm được xác suất, không bảo đảm được. Nếu `run_grand_tour.py` đổi `footprint_padding` lúc chạy bằng `param set`, thì thực chất đó là sửa YAML khóa, vẫn bị cấm.
- **Kết luận: không thể bảo đảm trong phạm vi 5 file. Cần owner gỡ khóa YAML.**

**F2 – HIGH – Tuyến D2**
- S1 nằm ngay tâm hành lang, (2.0, 11.025) (`grand_tour_scenario.py:84`).
- Tuyến của D2 bị mã cứng luôn vòng lên phía Bắc (`:497-513`), bất kể robot đang ở bên nào. Điều này trái DESIGN §2 ("dọc tâm") và trái quy tắc R2 ("bên vượt = bên robot đang đứng").
- Về đề xuất cho người đi tâm trước, tại (0, 11.025): mép người ở 11.275. Robot chỉ đạt khoảng hở tối đa ≈ 0.32 m nếu ép sát đúng sàn tường 0.10. Như vậy D2 bị buộc vào lỗi F1. **Tôi không khuyến nghị cách này.**

**F3 – MED – M4**
- Manifest đóng băng yêu cầu recovery = 0, nên FAIL vẫn giữ nguyên. Không được chấm lại cho attempt 11.
- Nếu quay về đúng câu chữ của DESIGN ("không có recovery nào ngoài Wait"), đó là **thay đổi tiêu chí cho các attempt sau**. Cần owner đăng ký trước một cách tường minh.
- Nhận định "27 lần đều là Wait" **chưa kiểm chứng được**:
  - `official_run_11.log` và `runtime_observer11.log` không có dòng Wait/Spin/BackUp nào.
  - Snapshot không có file BT XML.
- 12 lần recovery ở P06 trùng với vùng F1, nên đây có thể là triệu chứng của F1, không phải lỗi riêng.

**F4 – MED – M5: phân loại lỗi**
- **straight_window:** DESIGN M5 đã viết sẵn "E1 áp dụng như hợp đồng tĩnh". Áp dụng E1 (miễn yêu cầu căn hàng, vẫn đòi tốc độ ≥ 0.5 m/s liên tục ≥ 3 s) là quy tắc đã được duyệt, không phải miễn trừ mới. Nhưng metric đóng băng chưa cài E1, nên attempt 11 vẫn FAIL. Dù có E1, P05 và P07 còn lỗi `straight_speed` chưa giải thích được. Nếu áp E1 thì P04 (4.50 s) có thể đạt, còn điều đó chưa được kiểm.
- **crawl:** phải gán từng mẫu vào đúng một trong các nhóm sau:
  - (a) cửa sổ yield đã khóa của D1/D3/D4: được miễn;
  - (b) 1.5 s khởi động;
  - (c) miễn trừ khi xoay;
  - (d) crawl thật.
- **E2 không áp dụng cho lúc gặp D2/D5.** E2 chỉ là một vi phạm đã ghi nhận ở hành lang trống sau khi xoay.
- **speed_data** ở P03 và P10 là lỗi toàn vẹn dữ liệu, không bao giờ được miễn.

**F5 – MED – D5 crawl**
- Theo DESIGN, cửa sổ cho tâm robot là x ∈ [10.44, 10.835]. Critic khóa có `preferred_clearance` 0.5, lớn hơn khoảng trống thực tế có được.
- Rất có thể lỗi này lặp lại, vì nằm trong `.so` khóa. Chưa có bằng chứng về nguyên nhân.

**F6 – LOW – Hash YAML lệch nhau**
- Handover khóa YAML với hash `86a2b4…`, còn hợp đồng tĩnh được ký trên `4044a6…`.
- Câu "E1 như hợp đồng tĩnh" vì vậy dựa trên một cấu hình khác. Tôi chưa tính hash YAML trong snapshot.

## LIMITATIONS
- Không tính lại hash nào.
- Không thấy launch log hay BT XML nên không kiểm được loại recovery.
- Không xem ảnh hay video.
- Chưa đọc định nghĩa `straight_speed` / `crawl` trong `speed_audit`.
- Không biết kích thước S1 và độ phân giải costmap.
- Trạng thái freeze ("110 file khớp") là bên gọi tự báo.
- A1/A2/B2 ở mức toàn cục vẫn chưa đóng.

## ĐỀ XUẤT KIẾN TRÚC P12 (một phương án, cần owner duyệt)

**Các quyết định owner phải đưa ra (đang chặn):**
- **OD1:** gỡ khóa YAML cho **đúng 2 khóa**: `local_costmap` và `global_costmap` `footprint_padding` từ 0.01 lên 0.15 (footprint ≈ 0.82×0.80).
  - Lý do: 0.10 sàn + sai lệch map/world 2–4 cm + nửa ô costmap. Nếu độ phân giải > 0.05 m thì phải tính lại con số này.
  - Không đổi `.so`, không dời hộp, không hạ sàn 0.10.
- **OD2:** M4 giữ recovery = 0, hoặc đăng ký trước quy tắc "chỉ cho phép Wait". Nếu chọn quy tắc Wait thì bắt buộc đi kèm hash BT XML và log của behavior_server cho từng lần recovery, ghi theo sim time.
- **OD3:** đăng ký trước adapter E1 cho straight_window theo F4.
- **OD4:** xác nhận hợp đồng tĩnh phải chạy hồi quy lại, vì cấu hình đã đổi.

**File cần sửa (5 file production + YAML nếu OD1 được duyệt):**
- YAML: chỉ 2 khóa padding.
- `grand_tour_director.py` + `grand_tour_scenario.py`: quy tắc bên đi của D2.
  - Lúc trigger, đọc y thật của robot (pose world).
  - Người đi phía đối diện, ở y = 10.30 hoặc 11.75, giữ nguyên đến khi x của người lớn hơn x của robot ít nhất 1.0 m.
  - Spawn giữ (−2, 11.025); hộp giữ nguyên. Áp dụng gương cho R3.
  - Ghi quyết định chọn bên vào `events.jsonl`.
- `grand_tour_metrics.py`: gán crawl theo từng mẫu như F4; tách đếm recovery theo loại.
- `run_grand_tour.py`: ghi loại recovery và hash YAML vào manifest.
- Test: `test_grand_tour_scenario.py`, `test_grand_tour_metrics.py`.

**Các cổng phải qua trước khi freeze:**
1. **G1, kiểm hình học offline:** đặt footprint đã padding vào khe của S1–S8, ban công (biên dư 0.55 m), khe vượt D3 1.195 m, cửa sổ D5, và đường dock Home. Khe nào nhỏ hơn bề rộng padding + 2× độ phân giải thì dừng lại và báo cáo.
2. **G2, test unit cho D2:** đường của người cách S1 và tường ≥ 0.10; mutation test chứng minh khi robot ở bên kia thì người không cắt vào bên robot.
3. **G3, test metric:**
   - crawl trong cửa sổ brake của D4 được miễn;
   - crawl trong lúc gặp D2/D5 thì FAIL;
   - thiếu speed_data thì FAIL;
   - chạy lại dữ liệu attempt 11 qua metric mới **vẫn phải ra overall FAIL** (tường, người).
4. **G4:** chạy hồi quy tĩnh 1 lần với YAML mới, sau đó 1 pilot. Cả hai đều ghi vào bảng minh bạch.
5. Freeze mới, rồi chạy R1 → R2 → R3. Ngưỡng giữ nguyên.

**Rủi ro:**
- Với padding 0.15, MPPI có thể không còn quỹ đạo hợp lệ khi bám sau người ở ban công. Hệ quả là thêm Wait hoặc timeout.
- D3 có thể từ chối vượt và quá hạn 15 s.
- D5 vẫn có thể crawl.

## RATIONALE
- M2, M4, M5, D2, D5 đều FAIL trên chứng cứ thực. Không có cơ sở nào để PASS, kể cả PASS có điều kiện.
- D2 sửa được trong phạm vi 5 file.
- Sàn tường 0.10 m thì không bảo đảm được nếu không đổi cấu hình khóa. Đây là quyết định của owner, nên verdict là **BLOCKED**, chứ không phải REQUEST_CHANGES thuần.
- Chỉ xin FINAL khi có cấu hình mới đã đăng ký trước và chạy đủ 3 vòng liên tiếp PASS.