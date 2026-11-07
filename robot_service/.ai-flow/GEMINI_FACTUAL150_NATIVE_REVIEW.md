# Phản biện native150 — read-only

Agent `01a15259-1456-7b53-85a9-f20900e46035`, kết quả nhận19/10 lúc14:40. Gemini kết luận chưa thêm native plumbing vào app: ProHIGH timeout30s là lỗi khả dụng, không được che bằng tăng timeout. Đề xuất đối chứng `reasoning_effort=medium` trên cùng model/prompt/budget, giữ dữ liệu fail và nghiệm thu cũ. Không appwrite. Review dựa trên evidence đã cung cấp, không chứng minh agent tự chạy phần cứng.

Codex đối chiếu: ProHIGH general0/1/2 timeout32.11/32.02/32.063s, degenerate1/2 timeout32.047s. Chưa gọi kết quả hoàn tất khi heldouts còn chạy. Rule14/reasoner heldout equal_interior140.9° so với acos(-7/9)=141.0576°; DIRECT có hai extras sai đã reject. Gemini dùng chữ “luôn” cho flash bỏ ngoại lệ là quá mức: các explicitdegenerate có đáp án đúng, chỉ các response lỗi đã chỉ định mới là counterexample. Không lấy model đồng thuận thay verdict.

Đối chứng medium giới hạn9calls (general/boundaries/redundant x3), không chạy chồng probeHigh để tránh thêm tải gây nhiễu latency. Tool self-check offline chặn `_open`, xác minh hai payload high/medium cùng model2048/thinking enabled và messages giống nhau, không gọi API trong self-check. Nếu screen còn lỗi, không appmanifest; nếu đạt vẫn phải heldouts và kiểm tích hợp trước rollout.
