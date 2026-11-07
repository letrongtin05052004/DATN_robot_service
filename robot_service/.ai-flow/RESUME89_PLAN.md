# repair89 — sửa tên class từ evidence thực

Codex đã chỉ sai tên ScopeGuard trong PLAN88. Actual scope_guard.py:190 định nghĩa `class InputScopeGuard`; INDUSTRIAL_CUES thuộc class này. Không có ScopeGuard. DeepSeek owner helper duy nhất, thay import relative/fallback và reference ScopeGuard thành InputScopeGuard trong _build_domain_correction_tokens. Không thay grammar/tests/security/candidate/config. Sau sửa chạy đúng bộ88; Codex chạy độc lập, phản biện mọi lỗi. Ghi rõ collection lỗi cũ, không claim PASS tới khi chạy thật. Gemini nhận root thực, không coi report suy luận là test.
