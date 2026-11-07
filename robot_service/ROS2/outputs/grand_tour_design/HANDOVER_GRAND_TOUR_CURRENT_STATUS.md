# Bàn giao Grand Tour — 06/11/2026

## Trạng thái bàn giao

**CHƯA NGHIỆM THU. Claude ACCEPTANCE: BLOCKED. 0 vòng PASS liên tiếp.**
Người dùng yêu cầu bàn giao, nên dừng triển khai tại đây. Không chạy tiếp simulation, không sửa cấu hình bảo vệ. Kiểm tra tiến trình lúc bàn giao không thấy runner Grand Tour, Gazebo, RViz, Claude checkpoint hoặc re-audit còn chạy.

Workspace: `/home/tinle/DATN/robot_service/ROS2`.
Vai trò đã chốt: chỉ Codex GPT thực hiện code/test/build/GUI; Claude Code CLI first-party làm kiến trúc, phản biện, checkpoint và duyệt cuối. Không qua 9Router, không thêm AI khác. Hướng dẫn phối hợp: `/home/tinle/Documents/Codex/2026-11-05/b-n-v-c/outputs/claude-codex/WORKFLOW.md`.

## Bốn bước checklist

1. **Code/test/build:** đã thực hiện; Claude REVIEW4b APPROVE. Hồ sơ kiểm thử đã lưu: Python 34/34, supplemental 13/13; gate C++ 16/16; kết quả package 116 test không lỗi. Đây là kết quả đã ghi của lượt trước, không phải test chạy mới khi bàn giao. Không suy từ unit test thành simulation PASS.
2. **Khóa manifest:** đã khóa 110 file trước attempt 11; hash/mtime sau chạy khớp. Manifest hiện tại `outputs/grand_tour_design/GRAND_TOUR_MANIFEST.json`, SHA256 `ae3409d1b019b8bd61ace2a9b66d0ee78e99c525ea275f1594d6bc2282d2c978`.
3. **Chạy R1 → R2 → R3:** chưa đạt. Attempt 10 lỗi P01 trùng spawn D2. Sau sửa và được người dùng duyệt, attempt 11 hoàn tất R1 9/9 điểm nhưng FAIL; R2/R3 NOT_RUN đúng quy tắc dừng chuỗi khi FAIL.
4. **Bảng minh bạch / đồng ký:** bảng đã tổng hợp đủ 11 phiên / 11 vòng có dữ liệu, chấm lại nghiêm ngặt 0 PASS. Claude ACCEPTANCE BLOCKED; chưa có FINAL APPROVE.

## Kết quả thực attempt 11

Thư mục: `outputs/grand_tour_acceptance_20261106_001219/`.

| Tiêu chí | Kết quả |
|---|---|
| Checkpoint | 9/9 SUCCEEDED |
| Home | 8.849 cm — PASS |
| Đường đi | 97.036 m ≤ 108.384 m — PASS |
| Thời gian | 263.935 s ≤ 420 s — PASS |
| Khoảng hở hộp nhỏ nhất | 0.1190 m — PASS |
| Khoảng hở người nhỏ nhất | 0.07127 m ở D2 — FAIL sàn 0.10 m |
| Khoảng hở tường nhỏ nhất | 0.04341 m trong D4 — FAIL sàn 0.10 m |
| Recovery | 27, manifest yêu cầu 0 — FAIL; chưa xác minh đầy đủ loại từng recovery |
| Tốc độ M5 | FAIL: crawl, speed_data, straight_speed, straight_window |
| Sự kiện | D1/D3/D4 PASS; D2/D5 FAIL; cả 5 có telemetry hợp lệ |

Không có giao hình học/actor contact được ghi nhận, nhưng khoảng hở vẫn FAIL. Không đổi nhãn các attempt cũ thành PASS. Các phiên lịch sử thiếu world/actor telemetry không đủ chứng cứ ký số đo vật lý hồi tố.

## Phạm vi đã sửa và phê duyệt

5 file production:
- `scripts/run_grand_tour.py`
- `scripts/grand_tour_director.py`
- `scripts/grand_tour_scenario.py`
- `scripts/grand_tour_metrics.py`
- `src/adam_corridor_controller/include/adam_corridor_controller/detour_gate_logic.hpp`

Người dùng đã cho phép sửa đúng 2 file test: `tests/test_grand_tour_metrics.py`, `tests/test_grand_tour_scenario.py`.
Người dùng đã đồng ý P01=(-3.5,11.025); giữ spawn D2=(-2,11.025). Không cần xin lại hai quyết định này.
Không commit/merge; baseline, diff và snapshot review ở thư mục acceptance. Workspace thuộc cây Git cha có thay đổi khác, tránh reset/clean toàn bộ.

## Ràng buộc còn giữ nguyên

Không sửa YAML bảo vệ, hai .so bảo vệ hoặc vị trí S1–S8. Hash ban đầu:
- `src/adam_bringup/config/nav2_iuh_centered.yaml`: `86a2b47cd7e8fe8d4af9bb266b4341ffbc815b6b9366832b41ce866fc45f44ce`
- `build/adam_corridor_controller/libadam_predictive_critic.so`: `48c8ce1547cbccf2cf825cd34c476f9fe20d771a98828404e6dce17037fd70c9`
- `build/adam_corridor_controller/libadam_dynamic_prediction_layer.so`: `03e35aba6ce8bcf8ddb8f125983c0c87d02b3656211d80d179e1db3bcae1e88a`

## Điểm chặn và việc tiếp theo

Đọc nguyên văn `outputs/grand_tour_design/acceptance_20261105/acceptance/verdict.md` trước khi tiếp tục. Claude đề xuất P12, **chưa được người dùng duyệt, chưa áp dụng**:

1. Kiểm hình học offline trước: padding đề xuất 0.15 m có đi được qua khe S1–S8, ban công, D3, D5, Home không; đối chiếu độ phân giải. Chưa thực hiện cổng G1, chưa chứng minh tính khả thi.
2. Nếu khả thi, trình người dùng duyệt mở khóa đúng hai `footprint_padding` local/global từ 0.01 lên 0.15. Handover gốc cấm sửa YAML nên không tự thực hiện, kể cả override tham số lúc chạy.
3. Người dùng chọn cho các attempt mới: giữ recovery=0 hay đăng ký trước chỉ cho phép Wait. Nếu Wait phải có BT XML được hash và log từng loại recovery theo sim time. Không sửa verdict attempt 11.
4. Sửa tuyến D2 theo bên robot, kiểm tra API actor hỗ trợ trước; spawn không đổi. Tuyến hiện vòng Bắc cố định đã cắt phía robot. Đề xuất Claude chọn phía đối diện chưa phải giải pháp đã kiểm thử.
5. Sửa adapter M5 theo E1 đã có trong DESIGN; phân loại startup/turn/yield có chứng cứ. Không miễn D2/D5 crawl hoặc speed_data thiếu. Chấm lại attempt 11 vẫn phải FAIL vì người/tường.
6. Nếu YAML thay đổi: hồi quy tĩnh + pilot có GUI; TDD, Claude REVIEW; khóa manifest mới rồi bắt đầu lại R1 → R2 → R3. Mọi lượt mới thêm bảng minh bạch. Chỉ xin FINAL sau 3 vòng thật PASS liên tiếp.

Không hạ sàn khoảng hở, không bỏ telemetry, không sửa metric để hợp thức hóa lượt FAIL. Đề xuất padding có rủi ro không còn đường hợp lệ, D3 không vượt được và D5 vẫn crawl; cần kiểm chứng, chưa có cam kết thành công.

## Hồ sơ cần đọc

Tất cả đường dẫn bên dưới tính từ workspace:
- Handover gốc: `outputs/grand_tour_design/HANDOVER_GRAND_TOUR_ACTION_PLAN.md`
- Ledger: `outputs/grand_tour_design/acceptance_20261105/progress.md`
- REVIEW APPROVE: `outputs/grand_tour_design/acceptance_20261105/review_4b/verdict.md`
- ACCEPTANCE BLOCKED: `outputs/grand_tour_design/acceptance_20261105/acceptance/verdict.md`
- Bảng đủ 11 phiên: `outputs/grand_tour_design/acceptance_20261105/TRANSPARENCY_REPORT.md`
- Dữ liệu bảng / re-audit: `outputs/grand_tour_design/acceptance_20261105/ALL_ATTEMPTS.json`, `reaudit/` cùng thư mục.
- Chẩn đoán: `outputs/grand_tour_design/acceptance_20261105/attempt11_failure_locations.json`
- Dữ liệu gốc attempt 11: `outputs/grand_tour_acceptance_20261106_001219/round_1/` (`trajectory.jsonl`, `events.jsonl`, `result.json`, `round_summary.json`, `scenario.json`); `launch.log` ở thư mục cha.
- GUI: ảnh `gui_*.png` trong thư mục attempt 11; pilot `outputs/grand_tour_design/acceptance_20261105/pilot_2/gui.png`.
- Baseline/patch/build/test/manifest/snapshot Claude: `outputs/grand_tour_design/acceptance_20261105/`.

Bảng minh bạch được tái tạo thành công lúc bàn giao từ cache re-audit đầy đủ: `Registered 11 attempts; 11 rounds; strict passes 0`. Không chạy thêm simulation trong lúc bàn giao.
