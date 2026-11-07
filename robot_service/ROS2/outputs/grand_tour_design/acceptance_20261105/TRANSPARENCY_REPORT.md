# Grand Tour — bảng minh bạch toàn bộ lần chạy

Tổng cộng **11 phiên / 11 vòng có dữ liệu**: 9 phiên lịch sử và mọi phiên mới. Không chọn riêng vòng tốt. **Chưa có chuỗi R1 → R2 → R3 hợp lệ.**

Bộ chấm được chạy lại trên `scenario.json` đã ghi của từng vòng; không sinh lại kịch bản cho dữ liệu cũ. Các run cũ dùng TF map nhưng gắn nhãn world và thiếu telemetry actor, nên không thể ký số đo vật lý hồi tố. Cột số cũ chỉ mang tính đối chiếu; trạng thái thiếu chứng cứ không được tính PASS.

| # | Phiên | Vòng | Verdict gốc | Checkpoint | Home cm | Hộp m | Người m | Tường m | Chấm lại / chứng cứ |
|---:|---|---|---|---|---:|---:|---:|---:|---|
| 1 | 20261105_172223 | round_1 | FAIL | 2/10 | — | 0.114 | — | 0.196 | KHÔNG HỢP LỆ / thiếu world+actor |
| 2 | 20261105_173021 | round_1 | PASS | 10/10 | 5.880 | 0.085 | — | 0.071 | KHÔNG HỢP LỆ / thiếu world+actor |
| 3 | 20261105_174125 | round_2 | FAIL | 0/10 | — | — | — | — | KHÔNG HỢP LỆ / thiếu world+actor |
| 4 | 20261105_174412 | round_2 | FAIL | 2/10 | — | 0.065 | — | 0.192 | KHÔNG HỢP LỆ / thiếu world+actor |
| 5 | 20261105_175525 | round_2 | FAIL | 5/10 | — | 0.022 | — | 0.013 | KHÔNG HỢP LỆ / thiếu world+actor |
| 6 | 20261105_182812 | round_2 | PASS | 10/10 | 16.780 | 0.080 | — | 0.039 | KHÔNG HỢP LỆ / thiếu world+actor |
| 7 | 20261105_184421 | round_3 | FAIL | 2/11 | — | 0.947 | — | 0.000 | KHÔNG HỢP LỆ / thiếu world+actor |
| 8 | 20261105_185743 | round_3 | FAIL | 8/11 | — | 0.052 | — | 0.025 | KHÔNG HỢP LỆ / thiếu world+actor |
| 9 | 20261105_191509 | round_3 | PASS | 11/11 | 14.580 | 0.076 | — | 0.000 | KHÔNG HỢP LỆ / thiếu world+actor |
| 10 | 20261105_235948 | round_1 | FAIL | 0/9 | — | 5.202 | 2.058 | 0.410 | FAIL |
| 11 | 20261106_001219 | round_1 | FAIL | 9/9 | 8.849 | 0.119 | 0.071 | 0.043 | FAIL |

## Hai phiên mới

- Phiên 10 (20261105_235948): R1 FAIL ngay P01 do đích trùng spawn D2; R2/R3 NOT_RUN. Đã xác nhận toàn bộ 110 hash/mtime giữ nguyên khi chạy.
- Người dùng sau đó phê duyệt P01=(-3.5,11.025); Claude REVIEW4b APPROVE; manifest mới khóa trước phiên 11.
- Phiên 11 (20261106_001219): R1 đủ 9/9 checkpoint; Home 8.85cm; hộp 11.90cm; quãng đường97.04m; thời gian263.94s. FAIL vì người7.13cm, tường4.34cm; M4 và M5; D2/D5. R2/R3 NOT_RUN theo luật reset chuỗi.
- Không có nguồn/config/thư viện khóa nào được sửa trong hai phiên. Các kết quả FAIL giữ nguyên, không dùng số đo Home đạt để thay cho verdict toàn vòng.

## Hồ sơ

- `ALL_ATTEMPTS.json`: từng phiên, từng vòng, nguồn scenario và SHA256, kết quả gốc/chấm lại, lỗi chứng cứ.
- `reaudit/`: kết quả bộ chấm cho mọi vòng, giữ nguyên dữ liệu gốc.
- `review_3/` và `review_4b/`: duyệt code; đây không phải ký nghiệm thu thực tế.
- ACCEPTANCE/FINAL chỉ được APPROVE sau khi đủ tiêu chí và chuỗi 3 vòng thực tế. Hiện chưa đạt.
