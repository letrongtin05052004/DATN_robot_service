# Báo cáo Đánh giá Read-only Review (Gemini repair58)

**Kết luận thẩm định source:** `PASS`

---

## 1. Phân tích Logic & Mã nguồn

### a. `AI ADAM/src/session_speech_context.py` (L250 - L375)
- **`_primary_span_from_same_frame`**:
  - Tách chuẩn xác `prefix` và `suffix` bao quanh marker âm mơ hồ (`bio-c`, `bioc`, `bai-o-c`) từ alternative.
  - Sử dụng regex pattern với `(?P<term>[^\s]+)` đối chiếu với `primary.strip()`, chỉ chấp nhận khi hai câu khớp hoàn toàn trừ duy nhất một từ khác biệt (term).
  - Trả về đúng token nghe được (`poc`, `doc`, `zoc`...) thay vì mapping cứng hoặc ép toàn cục `poc -> PLC`.
- **`detect_academic_ambiguity`**:
  - Bảo toàn câu sửa lỗi người dùng (`_CORRECTION`, `_ANCHORED`).
  - Bảo toàn thuật ngữ sinh học / y sinh hợp lệ (`_LEGITIMATE_BIO_RE`) và thuật ngữ viết tắt đã nêu rõ định nghĩa (`_EXPLICIT_PC_POC_RE`: *POC là proof of concept*, *PC là máy tính cá nhân*).
  - Ràng buộc ngữ cảnh kỹ thuật/đào tạo qua `_ACADEMIC_CONTEXT_RE` trước khi gắn cờ mập mờ, loại bỏ báo động giả trong giao tiếp thông thường.

### b. `AI ADAM/src/assistant.py` (L137 - L250)
- **`_is_iuh_curriculum_query`**:
  - Ngắt sớm ngay khi `detect_academic_ambiguity` trả về `heard_term` để ưu tiên clarification flow thay vì vội vàng từ chối hay quy chụp chương trình học.
  - Loại trừ triệt để trường khác (`_OTHER_SCHOOL_MARKERS`), kiến thức ngành tổng quát (`_GENERAL_INDUSTRY_MARKERS`), lộ trình tự học cá nhân (`_PERSONAL_STUDY_MARKERS`) và năng lực học tập (`co the hoc`, `can learn`).
  - Ngăn chặn co học quá rộng: Chỉ xác định là câu hỏi chương trình IUH khi có từ khóa chương trình rõ ràng, hoặc có dạng giảng dạy (`teaching_form`) kết hợp chủ đề ngành (`academic_subject` / `explicit_iuh`), hoặc câu rút gọn không chủ ngữ khớp hoàn toàn mẫu `co (?:hoc|day) [\w ]+ khong(?: a)?`.

### c. `AI ADAM/tests/test_academic_context_generalization_20261017.py`
- Chạy thực tế bằng Python venv: **43/43 tests PASS** trong 1.77 giây.
- Luồng `test_backend_local_clarify_then_correction` kiểm thử đủ 4 đích hiệu chỉnh (`PLC`, `SCADA`, `IoT`, `Python`), xác nhận lưu trữ `raw_stt` đầy đủ trong transcript mà không can thiệp mock semantic repair.

---

## 2. Phản biện & Bộ 3 Counterexamples Mới

| STT | Câu hỏi kiểm tra / Kịch bản | Dự đoán & Kết quả | Đánh giá logic |
| :--- | :--- | :--- | :--- |
| **CE 1 (Negative)** | *"Môn học PLC gồm những gì?"* | `_is_iuh_curriculum_query` = `False` | **ĐÚNG**: Người dùng hỏi nội dung/kiến thức chuyên môn môn học, không hỏi IUH có dạy hay không; hệ thống không kích hoạt phản hồi từ chối thiếu tài liệu IUH. |
| **CE 2 (Negative)** | *"Tôi có học được PLC không?"* | `_is_iuh_curriculum_query` = `False` | **ĐÚNG**: Hỏi năng lực cá nhân. Bị chặn bởi kiểm tra bắt đầu bằng chủ từ "Tôi" (không khớp `fullmatch` câu rút gọn) và không có chủ từ ngành. |
| **CE 3 (Positive)** | *"Ngành mình có dạy PLC không?"* | `_is_iuh_curriculum_query` = `True` | **ĐÚNG**: Kết hợp từ khóa ngành (`academic_subject`: "nganh") và hình thức đào tạo ("co day"), xác định đúng câu hỏi chương trình học của trường/khoa. |

---

## 3. Rủi ro & Lưu ý Loa - Mic Thực tế (Pi 175, Playback 0.6)

1. **Source PASS ≠ Physical PASS**:
   - `_primary_span_from_same_frame` phụ thuộc vào việc STT trả về `prefix` và `suffix` giống hệt nhau giữa `primary` và `alternatives`.
   - Trong điều kiện thực tế (Pi 175, tiếng ồn, tốc độ phát 0.6), nếu STT ngắt câu hoặc lệch dấu câu / khoảng trắng giữa các alternative, phép căn chỉnh `exact fullmatch` có thể trả về `None`.
2. **Không claim 100% mọi tình huống**:
   - Việc không mapping toàn cục `poc -> PLC` là quyết định đúng đắn về mặt kiến trúc; các câu hỏi `poc` ngoài học thuật sẽ được giữ nguyên vẹn để LLM tự xử lý.
