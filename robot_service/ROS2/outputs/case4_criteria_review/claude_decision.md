# Claude: Case 4 block_start criteria 0.55 → 0.765 (2026-11-04)

Quyết định: DUYỆT có điều kiện, dưới dạng criteria phiên bản mới, đăng ký TRƯỚC các run tiếp theo.
sim_regression_1 / Case 4 vẫn ghi FAIL (đã chạy với 0.55). Chấm lại offline KHÔNG được dùng làm bằng chứng PASS.

## Bằng chứng (reeval_balcony.py, chạy lại pipeline đúng như script đã khóa, chỉ thay ngưỡng)
Fidelity ở 0.55: tái hiện đúng kết quả đã ghi. sim_regression_1 speed_pass=False với 10 mẫu crawl (333.57–334.02 s); pilot và
round_1–3 PASS.

| Run | block_start (0.55) | block_start (0.765) | speed_pass (0.765) |
|---|---|---|---|
| pilot_balcony | 70.522 | 70.522 | PASS |
| round_1 | 341.533 | 341.533 | PASS |
| round_2 | 341.321 | 341.069 | PASS |
| round_3 | 296.317 | 296.317 | PASS |
| sim_regression_1 | 334.172 | 332.052 (= đầu outbound) | PASS |

## Đính chính mô tả của Anti
Robot KHÔNG "giảm tốc khi người bắt đầu chắn". Outbound bắt đầu lúc 332.052 s, khi người ĐÃ đứng yên ở lệch ngang 0.554,
cách 1.84 m phía trước. Robot tăng tốc từ 0 lên tối đa 0.227 m/s rồi giảm dần về phía người đứng yên. Người chỉ bắt đầu đi lúc
~334.0 s. 1.5 s đầu là start_grace; các mẫu crawl nằm ngay sau đó.

## Lý do duyệt
- Vị trí đặt người trong kịch bản nằm sát ngưỡng 0.55 (0.554 so với plan ban đầu, plan này dao động vài mm giữa các run). Vì vậy
  ngưỡng cũ cho kết quả gần như ngẫu nhiên, không đo hành vi robot.
- 0.765 = 0.265 (nửa bề rộng robot) + 0.25 (bán kính người) + 0.25 (clearance yêu cầu). Người nằm trong dải này thì robot không thể
  đi qua với clearance ≥ 0.25 → nhường / giảm tốc là hành vi đúng. Giá trị này trùng chuẩn 0.765 của Case 2.
- Cửa sổ dọc (0 < along ≤ 2.5) giữ nguyên. Chỉ ảnh hưởng balcony_yield_metrics; Case 1/2/3 không đổi.

## Rủi ro được chấp nhận
Cửa sổ miễn trừ crawl mở sớm hơn (ở sim_regression_1 sớm hơn 2.1 s). Robot bò khi người đứng sát làn ≤ 2.5 m sẽ không bị tính
crawl. Đây là chấp nhận có chủ đích: không có cách đi qua nhanh hợp lệ khi người đứng trong dải 0.765.

## Điều kiện
1. Chỉ đổi đúng 1 dòng (`abs(lat_prox)<=0.55` → `<=0.765`), comment ghi công thức. Không đổi gì khác trong script.
2. Cập nhật criteria (ghi rõ phiên bản, lý do, ngày); cập nhật SHA256 của script + criteria trong
   ACCEPTANCE_MANIFEST_ALL_CASES.json TRƯỚC run kế tiếp.
3. Sau khi sửa: `python3 -I outputs/case4_criteria_review/reeval_balcony.py scripts/test_dynamic_navigation.py 0.765 <5 thư mục balcony>`
   phải trùng cột 0.765 ở bảng trên (công cụ tự nhận ngưỡng hiện có trong script).
