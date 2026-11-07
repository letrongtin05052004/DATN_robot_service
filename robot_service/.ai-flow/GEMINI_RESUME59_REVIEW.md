# GEMINI RESUME59 REVIEW - SOURCE ONLY

CHANGES_REQUIRED

## 1. Tổng quan kiểm tra source-only
- **Đối tượng xem xét**: Hàm `_is_iuh_curriculum_query` tại `AI ADAM/src/assistant.py` (dòng 193-258) và các test bổ sung tại `AI ADAM/tests/test_academic_context_generalization_20261017.py`.
- **Phạm vi verdict**: Source-only, không physical PASS, không chạy trùng lặp full test suite trong khi GPT fullsuite đang chạy.

## 2. Các điểm hạn chế và 3 phản ví dụ (Counterexamples với Exact Repro)

Hiện tại DeepSeek sử dụng regex cụm cứng trong `assistant.py`:
```python
embedded_purpose_clause = (
    not explicit_iuh
    and re.search(r'\bnao\b.*\bco (?:hoc|day)\b.*\bkhong de\b', n) is not None
)
```

### Phản ví dụ 1 (Bypass Guard chương trình đào tạo IUH thực tế):
- **Câu hỏi**: `"Ngành cơ điện tử có môn nào có dạy PLC không để sinh viên đăng ký?"`
- **Hành vi thực tế**: Trả về `False` (bị bypass qua `embedded_purpose_clause` do khớp `nao` ... `co day` ... `khong de`).
- **Hành vi đúng**: Phải trả về `True` (đây là câu hỏi tìm hiểu môn học thuộc chương trình IUH để đăng ký tín chỉ, cần guard dữ liệu chính thống).

### Phản ví dụ 2 (Bypass Guard chương trình IUH khi sinh viên hỏi môn có dạy Python):
- **Câu hỏi**: `"Khoa cơ điện tử có học phần nào có dạy Python không để em học?"`
- **Hành vi thực tế**: Trả về `False`.
- **Hành vi đúng**: Phải trả về `True` (câu hỏi rõ ràng về chương trình đào tạo của Khoa/IUH).

### Phản ví dụ 3 (Nhầm lẫn câu hỏi nghiên cứu/khám phá chung thành câu hỏi chương trình IUH khi dùng từ đồng nghĩa "gì"):
- **Câu hỏi**: `"Mình muốn hỏi cơ điện tử sẽ học những ngôn ngữ lập trình gì có học TiTan không để nghiên cứu về mảng AI"`
- **Hành vi thực tế**: Trả về `True` (mislabeled as curriculum query, bị chặn yêu cầu verified source).
- **Nguyên nhân**: DeepSeek chỉ hardcode bắt `\bnao\b` trong `embedded_purpose_clause`. Khi người dùng dùng "gì" thay vì "nào", regex không khớp và lọt xuống `academic_subject + teaching_form = True`.

## 3. Kiến nghị điều chỉnh tối thiểu cho DeepSeek (repair)
1. **Ranh giới Purpose Clause**: Không phụ thuộc vào từ `nao` đơn lẻ đi trước `co hoc/day`. Cần phân biệt rõ:
   - Câu hỏi khảo sát định hướng/nghiên cứu kỹ thuật (`ngôn ngữ lập trình [nào/gì] ... để nghiên cứu ...`) -> Không phải chương trình IUH.
   - Câu hỏi về môn học/học phần cụ thể của trường/ngành (`có môn [nào] có dạy ... không để [đăng ký / làm đồ án]`) -> Vẫn phải giữ guard chương trình IUH.
2. **Khái quát hóa từ nghi vấn**: Hỗ trợ linh hoạt cả `nào`, `gì`, hoặc cấu trúc `tìm hiểu/nghiên cứu về` thay vì regex cứng `\bnao\b.*\bco (?:hoc|day)\b.*\bkhong de\b`.