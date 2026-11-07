# Kiểm thử Adam nghe người hỏi trong môi trường ồn

Trạng thái: ghi nhận yêu cầu, chưa lập kế hoạch, chưa thực hiện.

## Mục tiêu

Adam vẫn nghe và hiểu lời người hỏi khi có tiếng ồn xung quanh. Môi trường có mức độ và loại tiếng ồn khác nhau; sẽ có bài kiểm thử riêng để đánh giá khả năng này.

Không đồng nhất yêu cầu này với việc phải triển khai xử lý hoặc khử tiếng ồn.

## Phạm vi tách riêng

- Loại khỏi phạm vi và tiêu chí nghiệm thu của đợt E2E hiện tại.
- Chưa chốt mức ồn, ngưỡng RMS, cách đo, kịch bản hoặc tiêu chí PASS; sẽ lập kế hoạch sau cùng người dùng.
- Chưa thay đổi gain, VAD, cấu hình mic hoặc thuật toán âm thanh.
- Kiểm tra bản sửa phân biệt “cân điện tử” / “cơ điện tử” vẫn thuộc E2E hiện tại; không dùng kết quả đó để kết luận khả năng nghe trong tiếng ồn.
