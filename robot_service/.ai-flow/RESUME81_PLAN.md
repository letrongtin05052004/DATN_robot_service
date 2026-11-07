# repair81 — giữ đối tượng so sánh và ràng buộc

Evidence liveprovider trước sửa: comparison80_baseline.jsonl, MECHANICAL_EXPERT_PROMPT hiện hành/modelds/deepseek-chat, rawso sánhméoâm bịtựthành côngtắchànhtrình dùinputkhôngcó; 5controlresponses lưu. Đây làdiagnostic API, KHÔNGE2E. Gemini lead đềxuấtobligationprompt, Codex bác literalclip vàassertmọi2khớptốiđa2nghiệm (chỉ2Rphẳngthường2,singularitycóthểvôsốnghiệm).

DeepSeek owner duy nhất AI ADAM/src/assistant.py: chỉ thêm một quy tắc ngắn vào MECHANICAL_EXPERT_PROMPT và SYSTEM_PROMPT. So sánh phải đối chiếu đủ đúng các đối tượng được hỏi; không tự thay hoặc bịa thêm đối tượng để lấp vế mơ hồ, không chỉ định nghĩa một vế. Nếu chưa rõ đối tượng, mời nói lại chính đối tượng đó trước khi so sánh. Giữ số lượng, số khớp, bậc tự do và điều kiện người dùng nêu; nếu thiếu/không rõ thì hỏi, không tự gán cấu hình khác. Giữ concise/voiceonly/IUH/source/safety/language existing. Không literal từclip, không blacklist/whitelist hoặc đổi catalog/ASR/IPA/timer/gain. Không helper/abstraction/DB rewrite.

Validation: independent promptcontract81 chỉ kiểm obligation và giữ guards, KHÔNGcoi fakeLLManswer hoặc promptstring làsemanticPASS. Sau DeepSeek bàn giao, Codex/Gemini kiểm diff, liveproviderprobe cùng6questions và mở rộngnegatives; fullbackend80+81 trước nạpbackend mới, rồi acoustic thật. Nếu mô hình tiếp tục bỏvế/thayđốitượng, cần evidence mới trước cân nhắc checker; khôngclaimprompt100%. Ceiling ghi một ponytail comment ngoài prompt, không phátcomment qua loa.

Ba bên review khi lỗi; G07/G08 chỉ đóng bằng thực tế, G01–G12 chưa complete.
