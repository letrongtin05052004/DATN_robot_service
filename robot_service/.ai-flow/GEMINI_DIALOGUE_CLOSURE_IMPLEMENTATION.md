# Báo cáo triển khai Dialogue Closure & STT Phrase Segmentation (Gemini Backend)

## 1. Các file đã sửa / bổ sung
- `AI ADAM/src/assistant.py`:
  - Thêm quy tắc MCU vào `MECHANICAL_EXPERT_PROMPT`: vi điều khiển riêng không bắt buộc cho mọi robot (máy tính nhúng điều khiển qua GPIO/driver/bus).
  - Quy tắc ngữ pháp tham chiếu: cụm "với ngành X bạn vừa khuyên" chỉ tham chiếu ngành X; vế sau "em nên học Y..." là yêu cầu tư vấn mới, trả lời thẳng mức học/dự án, không phủ định thừa.
  - Sửa `_is_standalone_technical_question`: bổ sung dấu hiệu hồi chỉ `hướng đó`, `huong do`, `dùng nó`, `dung no`, `\b(?:nó|no)\b` để không nhận nhầm câu phụ thuộc thành standalone.
- `AI ADAM/tests/test_dialogue_closure.py`:
  - 6 tests kiểm tra prompt MCU, ngữ pháp tham chiếu, nhận diện standalone kỹ thuật độc lập và hồi chỉ.
- `AI ADAM/src/conversation/context_resolver.py`:
  - Sửa `DIRECT_SELECTION_PATTERNS`: nhánh `thi` bắt buộc đi kèm `(nen )?chon`, tránh nhận nhầm câu so sánh `thì Cơ điện tử học ít hơn`.
  - Sửa `_extract_recommended_major`: lọc `named_majors = direct_matches | in_sentence`. Bỏ qua câu không chứa tên ngành cụ thể (như `Mình chưa khuyên chọn ngành nào.`) trước khi xét phủ định/điều kiện, giải quyết triệt để lỗi poison khuyến nghị `Cơ điện tử` phía sau.
  - Sửa khôi phục dấu phẩy: giữ nguyên bất biến `original_query == raw_input`, chỉ `resolved_query` chứa dấu phẩy; trả về `is_follow_up=True` để bypass hoàn toàn `_semantic_context_resolution` và `_try_attach_followup_topic`, kích hoạt đúng log audit.
- `AI ADAM/tests/test_major_recommendation_reference.py`:
  - Thêm tests kiểm tra invariant `original_query`, negative controls (đã có dấu phẩy, câu khẳng định không có `với ngành`), negative test `Về PLC thì Cơ điện tử học ít hơn`, và test trích xuất full M2 text thật.
- `AI ADAM/src/voice_listener.py`:
  - Triển khai helper `_recognize_google_phrases`: tách audio 16k mono 16-bit thời lượng 10-30s tại midpoint khoảng lặng (RMS < 100, >= 400ms).
  - Thêm điều kiện `i > 0` chặn cắt khoảng lặng đầu câu (leading silence), chặn cắt trailing silence (`j < total_frames`), giới hạn tối đa 6 mảnh, bảo toàn 100% byte PCM gốc.
  - Thêm log audit `log(f"STT phrase segments: {segments!r}")` trước khi trả kết quả.
  - Tích hợp helper vào cả primary branch và weak-speech retry branch.
- `AI ADAM/tests/test_stt_phrase_segments.py`:
  - 9 tests kiểm tra: fallback một cuộc gọi cho audio ngắn/liên tục/sai định dạng; bảo toàn thứ tự, byte coverage và ghép nối; không cắt khoảng lặng đầu/đuôi; fail-closed khi mảnh rỗng hoặc lỗi; bảo toàn biến thể phủ định; log segments.

## 2. Kết quả kiểm thử Focused
- `test_dialogue_closure.py`: 6 passed
- `test_major_recommendation_reference.py`: 28 passed
- `test_stt_phrase_segments.py`: 9 passed
- `test_stt_major_conflict.py`: 28 passed
- `test_semantic_repair_and_memory.py`: 70 passed
- **Tổng focused**: 141 passed, 0 failed.

## 3. Review STT Helper (READ-ONLY Verification)
- Tính đúng:
  - Phân mảnh chính xác theo biên khoảng lặng RMS stdlib (không phụ thuộc pydub hay thư viện ngoài).
  - Không sinh mảnh rỗng ở đầu hoặc cuối câu nhờ guards `i > 0` và `j < total_frames`.
  - Ghép transcript tuyến tính và thay thế biến thể đơn lẻ, bảo toàn phủ định mà không bùng nổ tổ hợp Cartesian.
  - Fail-closed tuyệt đối: nếu bất kỳ mảnh nào không nhận dạng được hoặc lỗi mạng thì propagate lỗi ngay, không gửi truy vấn cụt.
  - Metadata byte ranges và raw result được ghi log chi tiết phục vụ audit.
- Bàn giao hoàn tất cho GPT chạy full backend và live replay WAV.
## 4. Single Regression Repair (`test_bldc_encoder_control_loop_7_turns`)
- **Nguyên nhân**: `_is_standalone_technical_question` nhận nhầm câu tóm tắt `"Em tóm tắt lại giúp anh các bước chọn động cơ BLDC cho bàn trượt này."` là standalone vì chứa cue `"động cơ"` nhưng thiếu guard kiểm tra `_is_summary_followup`.
- **Sửa chữa**: Thêm guard loại trừ explicit summary vào `_is_standalone_technical_question` trong `AI ADAM/src/assistant.py`:
  ```python
  if self._is_summary_followup(question):
      return False
  ```
- **Kiểm thử xác minh**:
  - `test_communication_long_matrix.py::test_bldc_encoder_control_loop_7_turns`: PASS (0.80s).
  - Toàn bộ suite `test_communication_long_matrix.py`, `test_communication_followup.py`, `test_dialogue_closure.py`: 296 passed (12.99s).
  - Focused closure tests: 46 passed (1.17s).