# DeepSeek backend implementation

- Trạng thái: `ready_for_antigravity`
- Task: Repair ONLY test_voice_technical_terms.py. Import validate_vietnamese_text from src.language_policy, not src.assistant; call returns decision object with .allowed, not boolean. Remove five repeated POSITIVES tuples at end, keep original ten including uppercase AI and phonetic AIoT. No source edits. Return one compact exact replacement JSON edit.
- Vòng thực hiện: 1

## File đã thay đổi
- `AI ADAM/tests/test_voice_technical_terms.py`

## Tóm tắt
- Repair test_voice_technical_terms.py: import validate_vietnamese_text from src.language_policy, use decision.allowed, and remove five duplicated POSITIVES tuples.

## Kiểm thử
- `AI ADAM> D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest tests/test_voice_technical_terms.py tests/test_plc_voice_terms.py -q`: PASS (exit 0)
