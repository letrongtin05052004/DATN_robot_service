# Kế hoạch đóng toàn bộ checklist — Codex / Gemini / DeepSeek

## Phân công và thứ tự

- Codex: chốt phạm vi, acceptance, manifest; kiểm thử độc lập; quản lý checklist và quyết định PASS/CHANGES_REQUIRED; nạp bản đã kiểm.
- Gemini: lead backend, phân tích nguyên nhân và thiết kế thay đổi nhỏ nhất; review code; cùng Codex đánh giá dữ liệu thực tế. Không đồng thời ghi code với DeepSeek.
- DeepSeek: coding owner trong allowed_files từng batch; thêm regression; chạy validation; sau lỗi tham gia phản biện từ evidence, không tự quyết định PASS.
- Một coding executor tại một thời điểm. Backend code chỉ qua guarded executor. Flutter chưa có ownership mới; nếu cần sửa, Codex phân file rõ cho DeepSeek theo quyền coding mới nhất, vẫn guarded và kiểm Flutter riêng, không tự gọi thêm coding agent.

Skill điều phối dùng cho manifest, bàn giao và verification; phân công mới nhất của người dùng có ưu tiên. Không tạo alias gắn với clip, không đổi acceptance để làm xanh test.

## Các gate bắt buộc

| Gate | Nội dung nghiệm thu | Hiện tại |
|---|---|---|
| G01 | PLC/CNC và thuật ngữ hợp lệ khác không bị tự tráo; bất định hỏi lại bằng lời, xác nhận xong hiểu đúng câu gốc | OPEN, đã có FAIL |
| G02 | Python/AI/AIoT/IoT/SCADA/PLC/Encoder: nhận các cách đọc chuẩn và biến thể Việt hợp lệ, không ép từ đời thường thành thuật ngữ | OPEN, đã có FAIL |
| G03 | Phụ đề viết đúng thuật ngữ; AI không bị thành ai kỹ thuật và đại từ ai không bị sửa thành AI | OPEN, cần kiểm đủ bản mới |
| G04 | Đính chính sau hỏi lại giữ intent, đối tượng và ràng buộc; không outside-scope sai, không hỏi trường thừa tại IUH | OPEN |
| G05 | Lưu nguyên văn user/assistant trong phiên; dùng ngữ cảnh khi hỏi nối tiếp, quay lại chủ đề đầu, truy hồi nguyên văn hai phía | OPEN; chỉ một ca raw recall đã PASS |
| G06 | Phiên dài trên100 lượt không mất archive; kết thúc thật/new session reset đúng, không rò lịch sử | OPEN; chưa nghiệm thu thực tế đầy đủ |
| G07 | Câu so sánh đủ hai vế; thiếu thực thể phải hỏi rõ, không chỉ trả lời vế còn nghe được | OPEN, Encoder FAIL |
| G08 | Giữ số lượng/ràng buộc kỹ thuật như robot hai khớp, không chuyển sang cấu hình khác | OPEN, hai khớp PARTIAL |
| G09 | Phụ đề tăng dần, audio/viseme đúng segment, ngắt/hủy đúng; video tablet + log segment theo chấp thuận mới của người dùng | OPEN; visual progressive PASS riêng |
| G10 | Ma trận cơ bản/trung cấp/nâng cao, nhiều điều kiện nền ồn; đủ dữ liệu thực tế và các ca phủ định | OPEN |
| G11 | Không hồi quy safety/source guard, vai trò IUH, voice-only, câu trả lời gọn đủ ý, timer và session isolation | OPEN; safety riêng một ca PASS |
| G12 | Nạp bản cuối đúng hash/version, khởi động và kiểm lại smoke thực tế; giữ MQTT | Chờ G01–G11 |

Mỗi gate chỉ đóng khi có đường dẫn source version, lệnh/kịch bản, raw evidence và verdict. UNKNOWN, PARTIAL, invalid trial, timeout hay không nhận WAV không được đổi thành PASS.

## Cách kiểm và điều kiện PASS

1. Giữ dữ liệu lỗi cũ làm regression. Thêm ca đối chứng có ý nghĩa khác: PLC đúng/CNC đúng; AI kỹ thuật/ai đại từ; Python/người tên gần âm; Encoder/từ đời thường; hai khớp/nhiều khớp. Không hardcode mọi từ mơ hồ về PLC/Python.
2. Logic: test thuần, transport/session, guards; full backend không chạy cùng backend live vì dùng chung voice log. Không xfail/skip mới cho gate yêu cầu. Bốn skip cũ phải được đối chiếu và không dùng làm bằng chứng đã kiểm.
3. Nguồn phát: đúng thuật ngữ, original gain1, replay0.65 một lần. Tách nguồn tổng hợp, recorded-human và người nói trực tiếp. Không dùng thành công ASR làm bằng chứng duy nhất phát âm chuẩn. Không cố đọc méo để ép một clip qua test.
4. Thực tế: mỗi kịch bản đóng gate phải lặp ba lượt hợp lệ ở phiên mới; chuỗi context giữ cùng session ID; câu đính chính là âm thanh thật. Ca sai ngữ nghĩa không được tính PASS chỉ vì ACK played. Để nghiệm thu, cả ba lượt gần nhất trên bản cuối phải đạt, nhưng vẫn giữ/giải thích toàn bộ ca lỗi trước đó.
5. Ma trận: dùng RESUME_20261017_MATRIX.md, thêm đủ bảy thuật ngữ G02, đối chứng G03, so sánh và ràng buộc G07/G08. Phủ nền yên tĩnh/ồn ổn định/ồn thay đổi với mức RMS và nguồn ghi rõ; không gọi synthetic noise là người nói thực. Không chỉnh gain/mic/VAD để tạo PASS.
6. Nhớ phiên: kiểm nguyên văn cả user và assistant, không chỉ câu cuối; hỏi lại chủ đề cũ sau chuyển đề; phiên >100 lượt và reset. Lưu archive không đồng nghĩa gửi vô hạn token vào LLM; kiểm đúng truy hồi và dùng ngữ cảnh, không hứa trí nhớ vô hạn ngoài hệ thống đã kiểm.
7. Sync — điều kiện mới do người dùng chấp thuận trong hội thoại: video quay màn hình tablet + log audio/subtitle/viseme khớp từng segment. Kiểm ID, hash audio, native word/viseme timing, trạng thái playback, caption tăng dần, miệng mở/đóng và hủy đúng. Yêu cầu cũ đo vật lý p95 <=300ms với sai số <=50ms được thay bằng phương thức này; độ lệch âm-hình vật lý vẫn ghi NOT_MEASURED, không suy từ ACK/timer/MP4 creation_time.
8. Review ba bên: Codex viết lỗi và phản chứng; Gemini giải thích backend/rủi ro; DeepSeek phản biện phương án/test. Codex chốt batch nhỏ tiếp, DeepSeek sửa, rồi lặp logic → review → thực tế → review. Mỗi lần lỗi tăng iteration theo AGENTS.md; không che lỗi bằng chạy lại tới khi gặp một lần đẹp.

## Batching thực thi

- 79A: Gemini chốt thiết kế bất định ASR/canonical conflict; DeepSeek coding tối thiểu sau manifest. Reuse Azure/Google và candidate guards đang có; không chọn provider nào luôn đúng. Timeout/offline/stale phải hỏi lại hoặc giữ hành vi an toàn, không đoán.
- 79B: dropped term, câu so sánh và ràng buộc; tìm lỗi tầng audio/ASR/semantic trước khi sửa. Không dùng luật literal em-cô-đơn→Encoder hoặc thay-khớp→hai-khớp.
- 79C: context, memory/reset và voice-only/IUH; chỉ sửa phần được phản chứng, không viết lại module đang đạt.
- 79D: đo sync thực tế rồi phân owner backend/Flutter nếu có lỗi; không đổi giao thức/clock khi chưa đo.
- 79E: chạy đủ ma trận và lặp các biến thể/điều kiện ồn. Lỗi quay về batch phù hợp, không nhảy sang G12.
- 79F: full regression + final rollout + smoke. Chỉ khi G01–G12 đều PASS mới đổi STATE thành complete.

## File và validation

Ứng viên chưa phải quyền ghi: `AI ADAM/src/{voice_listener.py,azure_stt_fallback.py,session_speech_context.py,assistant.py}`, `AI ADAM/robot_backend.py`, tests liên quan; Flutter chỉ khi evidence G09 yêu cầu. Mỗi manifest chốt allowed_files/function và test argv riêng, không giao cả repo.

Backend full: chạy đúng lệnh ở RESUME78_SOURCE_VERIFICATION.md, cộng test mới của từng batch; giữ --runxfail và XML/log mới. Audio: `AI ADAM/venv/Scripts/python.exe -X utf8 -m pytest Audio_service/tests/test_adaptive_vad.py -q --tb=short`. Driver: `AI ADAM/venv/Scripts/python.exe -X utf8 artifacts/session_context_20261017/physical_pair.py --self-check`. Flutter nếu đổi: từ Adam_face_tablet/apptest chạy `C:/src/flutter/flutter/bin/flutter.bat analyze --no-pub` và `C:/src/flutter/flutter/bin/flutter.bat test --no-pub`.

Giữ hai gain0.65, mic1.1, MQTT, dữ liệu người dùng và thay đổi không liên quan. Không Git phá hủy, không nâng OS/dependency, không lộ khóa. Quyền full access không thay kiểm an toàn hoặc cho phép bịa bằng chứng.
