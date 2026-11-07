# Context ba lỗi sau E2E .121 — 14/10

Phạm vi user: sửa tham chiếu ngành/trả đủ ý; tối ưu tên sản phẩm và thuật ngữ cơ điện tử; sửa một lần có tiếng nhưng phụ đề không chạy. GPT plan/review, Gemini chính backend, DeepSeek coding tuần tự. Chưa deploy hoặc phát loa; E2E cùng user sau bàn giao.

Evidence `artifacts/e2e_dialogue_live_20261014_121_210144/REPORT.md`, raw backend/tablet/journal trong cùng thư mục. M1 kết luận rõ chọn Cơ điện tử. M2 hỏi mức lập trình/PLC + dự án, chỉ được đáp dự án dò line. M3 hỏi ngành bạn vừa khuyên cùng session, bị clarify không rõ ngành. ContextResolver._find_recommended_major_in_history chỉ xét assistant cuối, M2 không nhắc lại ngành; cần giữ continuity an toàn, không đào qua phủ định/đổi khuyến nghị/topic/reset.

M5 raw có Redmi thay Raspberry Pi, giày vải lạnh thay gửi lệnh; LLM chuyển sang Android. Cần canonical từ có bằng chứng và hỏi rõ trường hợp xung đột, không thay mọi Redmi thành Raspberry Pi. Giữ raw/original, phủ định, alternatives, confidence. Mở rộng native lexicon hiện có, không thêm thư viện hoặc khử ồn.

Phụ đề: M1 segment3 ready21:04:50.487, started21:05:08.563, completed08.672; segment4 ready21:04:51.358, started21:05:08.674, completed08.728. Có tiếng nhưng hai caption gần như thoáng109ms/54ms. Terminal24/24 không chứng minh timing. Cần đối chiếu Pi ACK real timestamps và callback/WS lock; tests mô phỏng ACK/state/publish cạnh tranh, không fake mouth hoặc kéo dài caption sau audio để che lỗi. Không sửa timer5s/45s, Vision/gain/VAD/sourceguard. Nếu evidence cho thấy cần Flutter thì giao riêng sau backend, không hai coding agents đồng thời.

Implementation evidence: Gemini đã sửa prompt trả đủ ý, nhận câu chốt ngành, phân biệt phần cơ khí với tên ngành, guard thuật ngữ và WS concurrent/FIFO/timeout. DeepSeek viết bounded history, lexicon và regression qua guarded executor. Adapter coding native dùng key coding tách runtime; không dùng helper read-only làm executor. Response/model/usage/snapshot lưu artifacts/post_live_repair_20261014; một coding batch mỗi lúc.

GPT tái hiện head-of-line bằng check_ws_head_of_line.py trước sửa (REPRODUCED), sau sửa PASS; 4 regression WS mới đã qua. Replay LLM thật 4 lượt qua production assistant/context + fixture retrieval rỗng đạt: chọn Cơ điện tử; trả mức lập trình/PLC + robot; tham chiếu Cơ điện tử; Raspberry Pi không lệch Android. Không có loa/mic/camera trong replay này. Không gọi đây là E2E vật lý.

Replay đầu bắt thêm lỗi: M2 nói “Phần cơ khí tự vẽ để luyện chế tạo” bị coi là ngành Cơ khí; đã sửa qualifier ngành, check_actual_context.py PASS. check_terms_boundaries.py tái hiện full-alternative mất số/phủ định/vế câu trước sửa và PASS sau guard Gemini. Redmi phần cứng mơ hồ luôn clarify, không tự suy đoán Pi từ alternatives. Full cuối1468PASS/3skip cũ/111subtests, Gemini READ-ONLY review PASS. Report artifacts/post_live_repair_20261014/REPORT.md. Chưa rollout/E2E vật lý.
