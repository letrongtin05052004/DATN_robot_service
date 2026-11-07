# Implementation — thuật ngữ giọng nói 07/10/2026

- DeepSeek backend sửa `AI ADAM/src/assistant.py`, `AI ADAM/src/scope_taxonomy.py` và thêm `AI ADAM/tests/test_voice_technical_terms.py` theo `PLAN.md`.
- Chuẩn hóa transcript AI, AIoT, ESP32, STM32; thêm domain alias có giới hạn. Không có Flutter track, không bật Pi/service.
- Batch backend cuối: `pytest tests/test_voice_technical_terms.py tests/test_plc_voice_terms.py -q`: PASS. Codex tự chạy bộ verification trong PLAN.
