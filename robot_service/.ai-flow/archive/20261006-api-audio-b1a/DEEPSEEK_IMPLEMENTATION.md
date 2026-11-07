# DeepSeek backend implementation

- Trạng thái: `blocked`
- Task: B1a tối thiểu: assistant.stream_answer hiện gọi get_context_str trước scope guard. Nếu scope ngoài phạm vi, phải từ chối ngay (trừ structured verified lookup nếu thực sự cần theo PLAN), không gọi DeepSeek/local. Giữ DB hit và chuyên môn trong scope nguyên hành vi; thêm một test chứng minh outside-scope không chạy truy hồi/model. Trả JSON ngắn, mỗi edit old/new <= 1600 ký tự, tối đa 2 edits. Không sửa khác.
- Vòng thực hiện: 1

## File đã thay đổi
- `AI ADAM/src/assistant.py`
- `AI ADAM/tests/test_scope_routing.py`

## Tóm tắt
- Move scope guard before retrieval so out-of-scope questions are rejected without calling get_context_str or any model; add test proving no retrieval/model runs for out-of-scope.

## Kiểm thử
- `.> D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest AI ADAM/tests/test_scope_routing.py -q`: FAIL (exit 2)

```text
=================================== ERRORS ====================================
____________ ERROR collecting AI ADAM/tests/test_scope_routing.py _____________
ImportError while importing test module 'D:\robot_service\AI ADAM\tests\test_scope_routing.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
C:\Users\acer\AppData\Local\Programs\Python\Python312\Lib\importlib\__init__.py:90: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AI ADAM\tests\test_scope_routing.py:3: in <module>
    from src.assistant import (
E   ModuleNotFoundError: No module named 'src'
=========================== short test summary info ===========================
ERROR AI ADAM/tests/test_scope_routing.py
!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
1 error in 0.29s
```

## Blocker

Backend tests chưa PASS sau số vòng repair cho phép.
