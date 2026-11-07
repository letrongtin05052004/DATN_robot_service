CHANGES_REQUIRED

# Báo cáo Rebuttal 61 — Đính chính sai lệch thực tế và Đề xuất giải pháp

## 1. Kết luận phán quyết (Verdict)
**CHANGES_REQUIRED**

Xác nhận tồn tại sai lệch thực tế nghiêm trọng trong Review61 Section 4 và trích dẫn output CE2 so với hành vi runtime thực tế và mã nguồn.

---

## 2. Đính chính các sai lệch thực tế trong Review61

### 2.1. Sai lệch tại Section 4 (Nhận định về Safe Slot và Mất Intent)
- **Review61 đã nhận định sai**: Cho rằng câu hỏi Turn 1 `"ngành cơ điện tử có môn bios không"` khớp với safe slot.
- **Thực tế mã nguồn và kiểm chứng stream FakeDeepSeek**:
  - Tại `AI ADAM/src/session_speech_context.py` (đoạn lines 305–365), biểu thức chính quy `_AVAILABILITY_SLOT` hiện chỉ định nghĩa cấu trúc với `học` và `dạy` (dạng `có\s+(?:học|dạy)`), hoàn toàn **không có** từ khóa `môn` hay `học phần`.
  - Khi người dùng hỏi: `"ngành cơ điện tử có môn bios không"`, hệ thống không nhận diện được `_AVAILABILITY_SLOT`, do đó Turn 1 rơi vào luồng `public generic` (câu trả lời chung chung do không đủ dữ liệu học phần), đồng thời **không lưu lại** `single_slot_intent` trong session context.
  - Khi người dùng thực hiện Turn 2: `"Ý tôi là PLC"`, do Turn 1 không được gán frame safe slot, parser không có context frame liền kề để bám nối, dẫn đến `last_resolved_query = 'Ý tôi là PLC'`. Toàn bộ intent ngữ cảnh ban đầu (`ngành cơ điện tử có môn ... không`) bị mất hoàn toàn (`full intent lost`).

### 2.2. Sai lệch trích dẫn output CE2
- **Review61 đã đưa ra output bịa đặt (invented output)**: Không phản ánh đúng câu trả lời thực tế đã được chuẩn hóa cố định.
- **Output thực tế cố định tại local**:
  ```text
  "Bạn cho Adam biết thuật ngữ đúng là gì nhé."
  ```

---

## 3. Khảo sát bộ chuẩn hóa lượt 1 (1st-turn Normalizer) loại bỏ từ 'thế'

- **Cơ chế hoạt động**: Bộ chuẩn hóa đầu vào tầng backend (`query normalizer` / `text clean`) có quy tắc bóc tách các thán từ/hư từ cuối câu nghi vấn tiếng Việt (như `thế`, `ạ`, `nhỉ`, `vậy`, `hả`, `sao`...).
- **Hành vi quan sát**:
  - Input thô: `"ngành cơ điện tử có môn bios không thế"`
  - Output chuẩn hóa: `"ngành cơ điện tử có môn bios không"` (từ `'thế'` ở vị trí đuôi câu bị loại bỏ độc lập bởi normalizer).
- **Hệ quả**: Mặc dù `'thế'` được loại bỏ sạch sẽ, câu hỏi chuẩn hóa vẫn thất bại khi đối chiếu với `_AVAILABILITY_SLOT` do thiếu hẳn khung từ vựng `môn` / `học phần`.

---

## 4. Kiểm chứng biến thể ngữ pháp (Grammar Variants Probe)

### 4.1. Biến thể dương tính (Positive Variants - Cần khớp Safe Availability Frame)
- `"ngành cơ điện tử có học bios không"`: **MATCH** (đã hỗ trợ bởi `có học`).
- `"ngành cơ điện tử có dạy bios không"`: **MATCH** (đã hỗ trợ bởi `có dạy`).
- `"ngành cơ điện tử có môn bios không"`: **FAIL hiện tại** (thiếu `có môn` trong `_AVAILABILITY_SLOT`).
- `"ngành cơ điện tử có học phần bios không"`: **FAIL hiện tại** (thiếu `có học phần` trong `_AVAILABILITY_SLOT`).
- `"ngành cơ điện tử có môn bios không thế"`: Sau khi normalizer loại bỏ `'thế'`, trở thành `"ngành cơ điện tử có môn bios không"` -> **FAIL hiện tại** do nguyên nhân trên.

### 4.2. Biến thể âm tính (Negative Variants - Không được bắt nhầm thành Availability Slot)
- `"ngành cơ điện tử học mấy năm"`: Hỏi thời gian/chương trình đào tạo -> **KHÔNG MATCH** availability slot.
- `"học phí ngành cơ điện tử"`: Hỏi về tài chính/học phí -> **KHÔNG MATCH** availability slot.
- `"môn này thi tự luận hay trắc nghiệm"`: Hỏi hình thức khảo thí -> **KHÔNG MATCH** availability slot.

---

## 5. Đề xuất giải pháp tổng quát nhỏ nhất (Smallest General Handling)

Không tạo thêm kiến trúc bộ nhớ mới, không quét lùi lịch sử tùy tiện và không đoán nhận token toàn cục:

1. **Mở rộng khung từ đồng nghĩa học thuật trong `_AVAILABILITY_SLOT`**:
   - Cập nhật regex tại `AI ADAM/src/session_speech_context.py` thành:
     ```python
     _AVAILABILITY_SLOT = r"(?:ngành|chương trình|khoa)?\s*(?P<major>[^?]+?)\s+có\s+(?:học|dạy|môn|học\s+phần)\s+(?P<term>[^?]+?)(?:\s+không|\s*\?|$)"
     ```
   - Đảm bảo bắt chuẩn cả `có môn` và `có học phần` mà vẫn duy trì biên giới ngữ pháp chặt chẽ cho single-term.

2. **Xử lý đính chính tường minh (Explicit Correction) bám theo Safe Frame liền kề**:
   - Khi Turn 2 xuất hiện mẫu đính chính tường minh (dạng `"Ý tôi là <TERM>"`, `"ý mình là <TERM>"`):
     - Chỉ đọc `provenance` metadata hợp lệ từ duy nhất lượt người dùng liền trước (`latest_user['metadata']` với `event: user_turn`, khớp `session_id`).
     - Nếu lượt trước là safe availability slot, trích xuất token thay thế và đối soát với catalog kỹ thuật sẵn có (`speech_terms.ENGLISH_TERMS` / native catalog) thay vì tự đoán token bừa bãi.
     - Tái cấu trúc câu truy vấn đầy đủ (`last_resolved_query`), ví dụ: `"ngành cơ điện tử có môn PLC không"`.

3. **Bảo toàn rào chắn an toàn (Sourceguard Integrity)**:
   - Giữ nguyên toàn bộ quy tắc kiểm tra curriculum/sourceguard.
   - Nếu thuật ngữ sau đính chính không nằm trong catalog hoặc không xác định được, phát câu làm rõ cố định đã chuẩn hóa: `"Bạn cho Adam biết thuật ngữ đúng là gì nhé."`
