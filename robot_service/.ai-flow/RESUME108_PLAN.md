# repair108 — sửa vị trí guard107, không mở scope

DS107 5FAIL66PASS1deselected2.89s. Source đặt mixed guard SAU `if missing_slot is None: return None`, chính early return gây lỗi; toàn bộ5positive không tới guard. Source thêm40lines không cần thiết và dùng identity `slot is a` cho string. Không deploy.

DeepSeek chỉ sửa `verify_comparison_operands`, thay block40lines bằng tối thiểu inline trước literal missing-slot early return (nên ngay sau a==b guard). Split clauses một lần. Loop hai cặp `(a,b),(b,a)` bằng tuple values, không stringidentity. Khi tồn tại clarify-clause có quote exact slot và nonclarify-clause có bounded other operand nhưng không có bounded slot, return slot. Chuẩn hóa whitespace, Unicode word boundaries. Giữ nguyên original pureclarify exception, bounded questionparser, helper khác. Không regex registry/newhelpers/wordcount heuristics. Mục tiêu khoảng10–15lines thay40lines.

Run toànfocused107 unchanged (context grammar test vẫn dành batch109, khôngskip/claimsolved). Codex independently reruns. Context109: actualunknown grammar bans pronouns; không socialguardchange. Gemini phải phảnbiện downstreamvalidator, không gọi pending data an toàn tuyệt đối hoặcinvent heard_span field (actual heard_term).
