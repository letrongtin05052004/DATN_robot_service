# Gemini Resume57 Review

**Verdict**: PASS (phạm vi source code & targeted unit tests; chưa kiểm thử E2E / physical gate)

## 1. Kết quả kiểm tra Grammar & Technical Name Catalog
- Đã kiểm tra `src/language_policy.py`: Catalog bao phủ toàn bộ `ENGLISH_TERMS` (kể cả ESP32, STM32) và các từ bổ sung.
- Regex `_TECH_NAME_LIST_RE` hỗ trợ tiền tố/hậu tố tiếng Việt ngắn hợp lệ (`Dạ Python.`, `Dạ là Python ạ.`, `Học Python.`, `Python và AI`) và dấu phân cách an toàn.
- Ngăn chặn triệt để injection và ngoại ngữ không an toàn: `Python is a language`, `Dạ Python banana`, `Python123`, `ESP32 999` đều bị từ chối (`allowed=False`).
- `tests/test_technical_name_language_20261017.py`: PASS toàn bộ 24/24 tests trong 1.55s.

## 2. Kết quả kiểm tra Boundary Adjacent QA & Semantic Repair
- Đã kiểm tra `src/voice_listener.py` (`repair_stt_semantic`):
  - Khi snapshot `last_assistant_answer` không khớp `latest_asst_content` trong `domain_history`, cờ `explicit_mismatch = True` ngăn chặn mượn `paired_user_query` từ lịch sử cũ.
  - Repro từ `RESUME_HELDOUT_FINDINGS.md`: `raw = 'mình muốn thiên về tay thật với ai thì sao'` giữ nguyên chính xác `normalized_query == raw` (reason: `clean_transcript`), không bị rewrite sai thành AI hay Python.
  - Test trường hợp `last_assistant_answer = 'Thịnh phụ trách.'`, câu `học với ai` giữ nguyên `học với ai`, không bị canonicalize nhầm sang AI.

## 3. Lưu ý & Giới hạn
- Kết quả PASS chỉ xác nhận đúng đắn logic source và unit tests được giao.
- Chưa bao gồm kiểm thử E2E microphone/âm thanh thực tế hoặc physical robot gate (do GPT/gate độc lập đánh giá).
