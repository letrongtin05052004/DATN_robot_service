PASS

# Báo cáo Cross-Review Độc lập (Gemini) - Inspected Diff Resume Repair56

Đánh giá read-only trên diff do DeepSeek triển khai theo hợp đồng `.ai-flow/RESUME_20261017_PLAN.md` và nhiệm vụ `.ai-flow/GEMINI_RESUME_REVIEW_TASK.md`. Đây là kết luận trên diff đã kiểm tra, không phải verdict E2E vật lý cuối cùng (do GPT đảm nhiệm).

---

## 1. Đối chiếu Diff với Baseline Snapshot

### 1.1. `AI ADAM/src/language_policy.py` vs `candidate55/language_policy.snapshot.py`
- **Import linh hoạt**: Bổ sung khối `try ... from . import speech_terms ... except ImportError: import speech_terms as _speech_terms`, bảo đảm hoạt động ở cả 2 chế độ (chạy dạng package `src.language_policy` và top-level `language_policy`).
- **Catalog kỹ thuật**: `_build_technical_name_catalog()` nạp `_speech_terms.ENGLISH_TERMS` (tuple 23 thuật ngữ) kết hợp danh sách mở rộng tối thiểu theo yêu cầu (`python`, `ai`, `aiot`, `iot`, `plc`, `scada`, `c++`, `c#`, `ros`).
- **Phân tách an toàn**: `_TECH_NAME_SEPARATORS = frozenset(" \t\r\n,.;:!?/|&()[]{}<>-_'“”‘’")`.
- **Hàm kiểm tra `_is_technical_name_list`**:
  - Chặn ngay khi có URL (`_URL_RE`), Email (`_EMAIL_RE`) hoặc chữ số (`any(ch.isdigit())`).
  - Giới hạn độ dài chuỗi tối đa 200 ký tự.
  - Sử dụng thuật toán dynamic reachability trên candidate string: toàn bộ chuỗi bắt buộc phải khớp hoàn toàn với các token trong catalog và dấu phân cách an toàn.
- **Vị trí ngoại lệ**: Đặt tại bước 1a ngay sau `_has_foreign_script(stripped)` (bước 1). Nhờ đó, bất kỳ script ngoại ngữ nào (Cyrillic, Devanagari, Greek, Han, Hangul, v.v.) đều bị chặn tuyệt đối trước khi xét ngoại lệ kỹ thuật.
- **Bảo toàn guards**: Không nới lỏng ngưỡng chung của câu tiếng Việt, không làm suy yếu output guards hay safety filters.

### 1.2. `AI ADAM/src/ws_server.py` vs `ws_server.pre_resume56.py`
- **Kiểm soát `send_subtitle`**: Bổ sung đúng 4 dòng:
  ```python
  if decision.reason == "technical_name_list" and typing:
      # Con trỏ gõ cho tên kỹ thuật chưa phải caption đầy đủ; caption
      # đầy đủ đã gửi với typing=False nên không ghi đè.
      return
  ```
- **Xử lý hồi quy typing**: Chặn việc broadcast typing cursor khi `typing=True` chưa prevalidated và thuộc `technical_name_list`. Điều này ngăn việc chuỗi gõ tạm thời ghi đè lên caption đầy đủ đã gửi trước đó (bảo vệ ca test di sản `test_ws_server_send_subtitle_typing_prefix_insufficient_signal_is_skipped`). Khi `typing=False` (caption chốt) hoặc `prevalidated=True`, subtitle vẫn được broadcast bình thường.

### 1.3. `Audio_service/config.py`
- `SPEAKER_VOLUME_BOOST = 0.6` (đã giảm từ `1.0` xuống `0.6` tại một tầng duy nhất để chống vỡ tiếng playback loa Adam).
- `MIC_GAIN = 1.1` được giữ nguyên vẹn.

### 1.4. Catalog `AI ADAM/src/speech_terms.py` (first65)
- Định nghĩa `ENGLISH_TERM_IPA` gồm 23 thuật ngữ: `AIoT`, `AI`, `Raspberry Pi`, `Arduino`, `ESP32`, `Jetson`, `STM32`, `Redmi`, `BlackBerry`, `Linux`, `Python`, `GPIO`, `PLC`, `PID`, `SCADA`, `CAD`, `CAM`, `CAE`, `CNC`, `Modbus`, `Ethernet`, `IoT`, `EDM`.
- `ENGLISH_TERMS: Tuple[str, ...]` sắp xếp theo độ dài giảm dần để ưu tiên ghép multi-word (`Raspberry Pi` > `Pi`, `AIoT` > `AI`/`IoT`).
- Toàn bộ là thư viện chuẩn Python (stdlib-only), không có phụ thuộc ngoài.

---

## 2. Phân tích Khả năng Khái quát hóa (Generalization Challenges)

| Thách thức | Cơ chế kiểm soát | Đánh giá & Kết quả thực tế |
|---|---|---|
| **1. Whole-string list unknown / mixed / concatenated** | `_is_technical_name_list` duyệt chuỗi reachability. Nếu gặp từ không thuộc catalog hoặc ghép dính (`PythonAI`, `PLCSCADA`, `Python and AI`) sẽ không reach tới cuối chuỗi. | Đạt. Chuỗi ghép dính hoặc xen từ tiếng Anh lạ bị trả về nhánh chính và từ chối (`insufficient_vietnamese_signal` hoặc `foreign_language_markers`). |
| **2. Foreign scripts / URL / numbers** | Bị chặn bởi `_has_foreign_script` (bước 1), `_URL_RE`, `_EMAIL_RE` và `any(ch.isdigit())`. | Đạt. `Питон` (Cyrillic), `https://python.org`, `123 456` đều bị từ chối triệt để. |
| **3. Package / top-level import** | Khối `try ... except ImportError` tại đầu `language_policy.py`. | Đạt. Import `src.language_policy` và `import language_policy` đều nạp đúng `ENGLISH_TERMS`. |
| **4. Actual stream guards & no retry** | `test_stream_answer_technical_name_no_language_retry` chạy `make_assistant(FakeDeepSeek('Python.'))` với câu hỏi taxonomy thật. | Đạt. LLM trả về `Python.`, lọt qua policy với `reason='technical_name_list'`, không kích hoạt retry vòng lặp ngôn ngữ, số lần gọi fake LLM đúng 1 lần (`len(fake.calls) == 1`). |
| **5. Unvalidated typing vs full / prevalidated** | Nhánh chặn `ws_server.py:374`: `decision.reason == "technical_name_list" and typing -> return`. | Đạt. `send_subtitle('PLC', typing=True)` bị bỏ qua; `send_subtitle('PLC', typing=False)` broadcast đầy đủ; `send_subtitle('PLC', typing=True, prevalidated=True)` broadcast bình thường. Test di sản `test_ws_server_send_subtitle_typing_prefix_insufficient_signal_is_skipped` PASS. |

---

## 3. Spot-Check Listener & Rủi ro Snapshot Context (`paired_user_query`)

- **Vị trí kiểm tra**: `AI ADAM/src/voice_listener.py` (dòng 1593 - 1630).
- **Phân tích logic**:
  - `paired_user_query` được lấy từ câu hỏi user liền kề với câu trả lời assistant gần nhất: `prev_item = history[latest_asst_idx - 1]` hoặc `ctx.get("last_query")`.
  - Điều kiện nối ngữ cảnh: `has_prior_python = bool(re.search(r"python", last_assistant))` và `has_prior_ai = _is_technical_ai_antecedent(last_assistant) or (_is_technical_ai_antecedent(paired_user_query))`.
  - Trong sự cố `candidate55`: Assistant sinh ra `"Python."` nhưng bị `language_policy` từ chối (`insufficient_vietnamese_signal`) dẫn đến retry và fallback câu khác. Do đó, `last_assistant` trong history bị mất từ khóa `"Python."`, khiến lượt người dùng tiếp theo không thể liên kết ngữ cảnh (mất antecedent).
  - Với diff mới: `"Python."` được chấp nhận hợp lệ -> `last_assistant` lưu đúng `"Python."` -> Listener nhận diện đúng antecedent `has_assistant_python_ai_choice`.
- **Rủi ro snapshot lệch/cũ (stale/mismatched snapshot risk)**:
  - `latest_asst_idx - 1` giả định cấu trúc history đan xen chẵn lẻ `[user, assistant, user, assistant]`. Nếu history có message hệ thống hoặc lỗi xen ngang, `paired_user_query` có thể bị lệch turn.
  - Nếu session chuyển chủ đề (topic shift) hoặc câu hỏi mới không đi qua reset, `ctx.get("last_query")` có nguy cơ giữ giá trị cũ nếu backend không dọn sạch state giữa các session.
  - Cần duy trì nguyên tắc: **Không giả định toàn bộ vấn đề bộ nhớ đã được giải quyết triệt để chỉ bằng việc sửa policy**, cần kiểm tra E2E thực tế trên session transport.

---

## 4. Ba Nhóm Phản Ví Dụ Held-Out (Held-Out Counterexamples)

Đã chạy assertion thực nghiệm bằng script read-only trên diff hiện tại:

### Phản ví dụ 1: Tên phần cứng chứa chữ số đứng độc lập (`ESP32.`, `STM32.`)
- **Đầu vào**: `"ESP32."` hoặc `"STM32."`.
- **Kết quả thực tế**: `allowed=False, reason='no_measurable_tokens'`.
- **Bản chất**: `ESP32` và `STM32` có trong `speech_terms.ENGLISH_TERMS`. Tuy nhiên, vì `_is_technical_name_list` quy định chặt chẽ `if any(ch.isdigit() for ch in text): return False`, các thuật ngữ có số bị từ chối khỏi exception; sau đó regex phòng/số `_ROOM_CODE_RE` nhận diện và xóa token, dẫn đến rỗng (`no_measurable_tokens`).
- **Tác động**: Nếu trợ lý hoặc người dùng trả lời cộc lốc chỉ 1 từ `"ESP32."` hoặc `"STM32."`, câu trả lời vẫn sẽ bị từ chối ngôn ngữ. Đây là đánh đổi có chủ đích để ngăn chặn injection số/mã, nhưng là một giới hạn cần ghi nhận.

### Phản ví dụ 2: Cụm từ nối tiếng Anh hoặc quan hệ từ không nằm trong dấu phân cách (`Python vs C++.`, `Only Python.`)
- **Đầu vào**: `"Python vs C++."`, `"Python and ROS."`, `"Only Python."`.
- **Kết quả thực tế**:
  - `"Python vs C++.": allowed=False, reason='insufficient_vietnamese_signal'` (do `vs` không phải dấu phân cách và không nằm trong catalog).
  - `"Python and ROS.": allowed=False, reason='foreign_language_markers'` (bị chặn bởi marker tiếng Anh `and`).
  - `"Python / C++.": allowed=True, reason='technical_name_list'` (dấu `/` là separator hợp lệ).
- **Tác động**: Hoạt động đúng thiết kế siết chặt, không cho phép câu tiếng Anh tự do lọt qua.

### Phản ví dụ 3: Câu tiếng Việt siêu ngắn kết hợp từ lịch sự / liên từ với tên kỹ thuật (`Dạ Python.`, `Python và AI.`, `Học Python.`)
- **Đầu vào**: `"Dạ Python."`, `"Python và AI."`, `"Học Python."`.
- **Kết quả thực tế**: Toàn bộ trả về `allowed=False, reason='insufficient_vietnamese_signal'`.
- **Bản chất**:
  - `_is_technical_name_list` chỉ chấp nhận chuỗi 100% gồm tên catalog và ký tự phân cách (không chấp nhận từ tiếng Việt).
  - Khi rơi xuống bộ đo tiếng Việt thông thường: `"và"` hay `"dạ"` chỉ mang dấu Latin dùng chung (`\u00e0`, dấu nặng), không có ký tự đặc trưng riêng của tiếng Việt (`ă, â, đ, ê, ô, ơ, ư`) và số lượng từ chức năng tiếng Việt `< 2`, nên bị luật di sản dòng 583 đánh giá là không đủ tín hiệu tiếng Việt.
- **Tác động**: Exception này giải quyết hoàn hảo ca trợ lý trả lời đúng tên cộc lốc (`"Python."`, `"PLC, SCADA."`), nhưng chưa bao quát các câu trả lời ngắn 2-3 từ pha trộn từ xưng hô Việt.

---

## 5. Lệnh Kiểm Thử và Kết Quả Thực Thi

1. **Kiểm thử bộ test kỹ thuật & chính sách ngôn ngữ**:
   - Lệnh: `D:/robot_service/AI ADAM/venv/Scripts/python.exe -X utf8 -m pytest tests/test_technical_name_language_20261017.py tests/test_vietnamese_language_policy.py tests/test_scope_routing.py tests/test_session_transport_20261017.py -q --tb=short` (tại thư mục `AI ADAM`).
   - Kết quả: **317 passed, 2 warnings, 65 subtests passed in 4.14s** (Exit code: 0).
2. **Kiểm thử hồi quy legacy subtitle typing**:
   - Lệnh: `pytest tests/test_vietnamese_language_policy.py -k "test_ws_server_send_subtitle_typing_prefix_insufficient_signal_is_skipped" -v`.
   - Kết quả: **1 passed, 203 deselected** (Exit code: 0).
3. **Kiểm thử Audio Service**:
   - Lệnh: `D:/robot_service/AI ADAM/venv/Scripts/python.exe -X utf8 -m pytest Audio_service/tests/test_systemd_service.py -q` (tại thư mục root).
   - Kết quả: **21 passed in 0.08s** (Exit code: 0).

---

## 6. Rủi ro Còn lại Chưa Kiểm Thử (Remaining Untested Risks)

1. **Thiết bị phần cứng có số**: Như chỉ ra ở phản ví dụ 1, các câu trả lời độc lập chỉ chứa `"ESP32"` hoặc `"STM32"` sẽ không được hưởng ngoại lệ kỹ thuật do quy tắc cấm chữ số.
2. **Đồng bộ đa luồng thực tế (Live WebSocket & Audio Playback ACK)**: Unit tests đã xác nhận logic callback và broadcast, nhưng trễ thực tế giữa gói tin TTS và hiển thị phụ đề trên tablet qua mạng Wi-Fi/Tethering của robot cần được nghiệm thu E2E vật lý.
3. **Biến thiên câu trả lời của LLM DeepSeek thật**: Trong môi trường thật, nếu DeepSeek không trả lời duy nhất `"Python."` mà trả lời `"Dạ là Python ạ."` hoặc `"Dạ Python."`, cần kiểm tra xem các dạng biến thể này có vượt qua được language policy hay không.
