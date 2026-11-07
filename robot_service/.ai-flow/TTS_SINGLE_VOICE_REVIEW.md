PASS

Phạm vi: logic offline TTS một giọng; chưa nghiệm thu chất lượng nghe/cảm xúc thực tế.

- GPT khảo sát source, chốt hợp đồng, kiểm structured edits/hash và chạy validation cuối.
- Gemini phản biện read-only; GPT đối chiếu source, loại các giả định không có bằng chứng
  về voice fallback/volume ducking/dict API. Không thêm scope từ các giả định đó.
- DeepSeek ds/deepseek-v4-flash qua 9Router thực hiện structured edits tuần tự bằng
  native Python guarded executor. Batch B lớn timeout chưa áp dụng; đã tách nhỏ và hoàn tất.
  Giữ log lỗi/test FAIL cũ, không coi chúng là kết quả cuối.

Thay đổi: chỉ 6 file trong final_hashes.json; task.diff so trực tiếp snapshot đầu phiên,
không gộp các sửa tts_stream.py có sẵn trước task. Không sửa STATE/PLAN/REVIEW bàn giao
của task đang chạy, Flutter, Audio_service, gain, model/provider hội thoại.

Hợp đồng đạt:
- Edge, Azure REST và native timing dùng đúng vi-VN-NamMinhNeural. Bỏ EN constant chết.
- Locale khác, custom voice/voice_name và text chứa thẻ voice không đổi speaker.
- Volume trung tính +0% Edge/default Azure; retries không đổi volume.
- Rate [-10,+10]%, pitch [-4,+4]Hz ở cả hai adapters, kể cả duck-typed input.
  Chuỗi sai kiểu/đơn vị/markup/non-ASCII/quá32 ký tự về trung tính trước int.
- 7 affect/50 emotion profiles âm lượng trung tính; surprise/SURPRISED/AMAZED +2%,+4Hz.
  Happy fallback +6%,+3Hz; sad fallback -8%,-2Hz. Các override theo ngữ cảnh hiện có giữ
  trong giới hạn. Không viết lại lời thoại để giả cảm xúc.
- IPA/thuật ngữ giữ nguyên: Edge thiếu khả năng đọc mixed IPA thì fail-closed,
  chỉ fallback provider cùng NamMinh nếu cấu hình cho phép; không chèn giọng khác.

Validation cuối: verification_command.json và verification.log:
262 passed, 15 subtests passed, 2 warnings, 6.40s; 14 modules TTS/emotion/timing/delivery.
Hai warnings là PytestAssertRewriteWarning anyio/langsmith từ import trước pytest.
Offline harness chặn socket connect/connect_ex/create_connection; khi nạp robot_backend
chỉ bỏ hai lời gọi bootstrap top-level _ensure_project_python/_ensure_ollama_running,
giữ nguyên định nghĩa các hàm và source ứng dụng, tránh khởi động/chạm dịch vụ thật.
Test adapter dùng mock transports, gồm fallback cả hai chiều và native timing SSML.
Diff whitespace check trên 6 file đạt.

Giới hạn: chưa synthesize/phát mẫu mới, chưa deploy/restart robot hay test âm học.
Không khẳng định 3 cảm xúc nghe phân biệt rõ hoặc hai provider có loudness giống tuyệt đối
chỉ từ test logic. Cần nghe thực tế sau để đánh giá diễn cảm/chất giọng/âm lượng.
