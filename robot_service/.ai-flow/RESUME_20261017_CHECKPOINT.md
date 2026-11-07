# Checkpoint 17/10 — chưa nghiệm thu

## Đã sửa và kiểm chứng mã nguồn

- Đính chính không còn phụ thuộc Adam đã hỏi rõ hay chưa. Giữ khung câu liền trước; thuật ngữ chưa rõ thì hỏi lại bằng lời nói, không tự đoán TLC thành PLC.
- Đính chính lặp hoặc đổi thuật ngữ dùng metadata của đúng lượt người dùng gần nhất. Lịch sử thô giữ nguyên, không mượn chủ đề cũ sau lượt xen ngang.
- Hỗ trợ các khung “có học/dạy/môn/học phần”, catalogue thuật ngữ và cụm “trí tuệ nhân tạo” sau bước mở rộng AI. Không đổi đại từ “ai” toàn cục.
- Bảo vệ câu hỏi chương trình IUH khi tên ngành điện tử bị nghe méo. Không dùng tài liệu RAG phòng ban chung làm bằng chứng cho chương trình học. Giữ nguồn SQLite đã xác minh và RAG cho kiến thức kỹ thuật công khai.
- Giới hạn có chủ đích: câu chương trình hiện dựa vào nguồn SQLite có cấu trúc; bổ sung truy xuất tài liệu chương trình khi có bộ nguồn đã kiểm duyệt. Giới hạn ghi bằng chú thích `ponytail:`.
- Giọng hỏi dùng IPA chung, nguồn nguyên gain rồi phát ở 0.6 đúng một lần. Giọng Adam giữ nguyên, playback 0.6; mic 1.1, VAD và timer chưa đổi.

DeepSeek sửa backend qua executor kiểm soát ownership. Gemini phản biện mã nguồn; GPT tự đối chiếu, bác các kết luận quá rộng và chạy kiểm thử độc lập.

Kết quả cuối trên source63D: **1959 passed, 4 skipped cũ, 132 subtests**. Thêm 21 test Audio, 18 nhóm kiểm tra độc lập và các phản chứng đường truy xuất thật đều PASS. Bằng chứng: `pytest_resume63d.xml`, `RESUME63_SOURCE_VERIFICATION.md`, `GEMINI_RESUME63D_REVIEW.md`.

## Kết quả loa–mic thật

| Ca | Kết quả |
|---|---|
| Bản62, đính chính BLC thành PLC cùng phiên | Giữ ý câu trước, không từ chối ngoài phạm vi. Nhưng bịa nội dung chương trình khi tên ngành bị nghe méo; FAIL này dẫn tới sửa source63. |
| Bản63, kiểm lại cặp đính chính | STT không hiểu WAV đầu, chưa mở được phiên. Chưa chứng minh sửa source63 đạt E2E. |
| Cascade servo, mức nâng cao | Đáp án đúng thứ tự vòng dòng điện, tốc độ, vị trí. Hai gói âm thanh có ACK played và native timeline. Chỉ PASS nội dung và delivery ca này, chưa nghiệm thu đồng bộ nghe–nhìn tổng thể. |
| PLC cơ bản, encoder, luồng Python | Còn lỗi nhận âm hoặc không có primer hợp lệ. Không PASS. Các ca ma trận còn lại chưa chạy đủ trên bản cuối. |

Đối chiếu cùng WAV bằng Azure Speech nhận được primer Google bỏ lỡ, nhưng Azure cũng nghe sai hoặc NoMatch ở ca khác. Chưa đổi provider. Chi tiết `RESUME64_ASR_PROBE.md`.

## Cần chốt chính sách phiên

**Cập nhật:** user đã xác nhận “cho phép”. Chính sách ownerless45s idle thực được duyệt; đang sửa và test theo RESUME64_PLAN.md/RESUME64_FEEDBACK.md. Không còn chờ user chốt. Mô tả bên dưới giữ làm lịch sử trước quyền mới.

Hiện tại **45 giây vắng mặt sẽ xóa phiên, kể cả hội thoại đang diễn ra**. Điều này không tương đương 45 giây không tương tác. Hợp đồng hiện hành cấm đổi giá trị lẫn điều kiện timer.

Đề nghị cho phép phiên không có mặt chỉ hết sau 45 giây không tương tác thực sự; không tính lúc Adam đang xử lý hoặc phát giọng. Chưa tự áp dụng thay đổi này, chưa giả mặt hay tạo keepalive để vượt timer.

## Trạng thái bàn giao

Chưa nạp bản cuối; chưa `complete`. Backend kiểm thử đã dừng, MQTT Windows PID4924 và Pi PID1608 giữ nguyên. Audio PID2367 giữ gain 0.6/mic 1.1. Tablet vẫn 1.0.15+22; Vision chưa khởi động lại từ đầu phiên. Không có coding agent hoặc observer còn chạy.

Phase `repair`, iteration64, status `in_progress`. Sau quyết định timer: tiếp tục đánh giá STT, review và ma trận E2E; chỉ nạp bản cuối khi các tiêu chí thực tế đạt.
