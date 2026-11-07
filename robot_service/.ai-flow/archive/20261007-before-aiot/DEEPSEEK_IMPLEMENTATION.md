# DeepSeek backend implementation

- Trạng thái: `ready_for_antigravity`
- Task: Repair batch PLC: code clean_voice_input đã thêm canonicalize và tests mới, nhưng test hiện 5 SKIPPED do import sai (InputScopeGuard nằm src.scope_guard), 3 FAILED vì validate_vietnamese_text trả LanguageDecision(allowed=True), không phải bool. Sửa tests/test_plc_voice_terms.py thành test rõ ràng, import trực tiếp `from src.assistant import clean_voice_input`, `from src.scope_guard import InputScopeGuard`, `from src.language_policy import validate_vietnamese_text`; instantiate InputScopeGuard() rồi `.classify(cleaned).allowed`, assert `validate_vietnamese_text(cleaned).allowed`. Không skip hoặc helper giả định API. Giữ test positive blc, bi eo si, bê lờ sê; negative BC/BMC/public và replacements cũ. Ở src/assistant.py chỉ nếu cần thay `\s*` thành `\s+` cho cụm nhiều âm nhằm không match từ dính, bỏ inline comment mới; không đổi logic ngoài PLC. Chạy lệnh test thật. Không sửa scope guard/taxonomy, STT, TTS, Flutter/Pi.
- Vòng thực hiện: 1

## File đã thay đổi
- `AI ADAM/src/assistant.py`
- `AI ADAM/tests/test_plc_voice_terms.py`

## Tóm tắt
- Sửa tests/test_plc_voice_terms.py dùng import trực tiếp src.assistant, src.scope_guard, src.language_policy; instantiate InputScopeGuard() và assert .classify(cleaned).allowed; assert validate_vietnamese_text(cleaned).allowed; giữ positive blc/bi eo si/bê lờ sê, negative BC/BMC/public và replacements cũ. Đổi \s* thành \s+ cho cụm nhiều âm trong assistant.py để không match từ dính.

## Kiểm thử
- `AI ADAM> D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest tests/test_plc_voice_terms.py tests/test_scope_routing.py tests/test_vietnamese_language_policy.py -q`: PASS (exit 0)
