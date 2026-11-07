# 79A — bất định phải đối xứng, không đoán PLC từ CNC

Codex baseline độc lập `review_resume79.py`: 8 FAIL, 16 PASS. Ca canonical CNC có same-frame alt tnc/pnc đang trả lời CNC; unknown tnc có alt CNC đã hỏi lại. Bất định không biến mất chỉ vì provider xếp canonical lên đầu.

DeepSeek owner duy nhất `AI ADAM/src/session_speech_context.py`, chỉ `_bounded_uncertain_acronym_span` và comment mô tả detector. Mở chiều đối xứng existing test: primary canonical consonant-only, alternative unknown consonant-only cùng độ dài, Hamming1, duy nhất một token khác cùng frame. Trả về token nghe ở primary để hỏi lại; không chọn thuật ngữ thay thế. Chiều unknown-primary hiện tại giữ nguyên. Dùng shared catalog hiện có, không thêm alias/helper/provider/state mới.

Giữ URL/email, repeated span, unique heard, one differing position, 2–6 ASCII consonants; không coi canonical vs canonical là lỗi theo luật này. Giữ correction/bio/PCPOC guards và raw/alts/confidence. Correct CNC với cùng noisy alts cũng phải hỏi rõ, không tuyên bố CNC sai. Known CNC không có bất định vẫn trả lời bình thường. Không sửa app khác, tests cũ, gain/VAD/timer/IPA; không restart/deploy trong executor.

Gemini backend lead phản biện thiết kế read-only; Codex quyết định acceptance, DeepSeek coding qua guarded executor, rồi Gemini/Codex kiểm độc lập. Bản này chỉ chặn một loại tự tin sai, không giải quyết mọi canonical conflict hay dropped term. G01–G12 vẫn OPEN đến đủ nghiệm thu thực tế.

Validation chính xác ở DEEPSEEK_RESUME79A_TASK.json, tests độc lập bất biến. Full backend sau khi dừng backend đúng identity và idle; không chạy cùng runtime dùng chung log. Sau code review và full regression mới nạp backend mới để acoustic test. Không complete tại batch PASS.
