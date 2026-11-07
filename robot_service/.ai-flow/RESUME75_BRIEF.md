# Technical Context Brief — ASR mâu thuẫn thuật ngữ

## Bằng chứng

`resume71_basic_matrix/turn0.voice.log`: primary `pnc dùng làm gì trong dây chuyền cơ điện tử nói một câu ngắn`; alternatives có `CNC dùng làm gì...` cùng khung. Normalizer để clean_transcript, LLM tự định nghĩa PNC/CNC, sai ý PLC thực tế. Không có căn cứ đổi PNC thành PLC hay chọn CNC làm sự thật.

## Luồng hiện tại

voice_listener.repair_stt_semantic gọi session_speech_context.detect_academic_ambiguity(raw, alternatives), giữ raw/alternatives, trả needs_clarification và ambiguous_term. Envelope không chuyển ambiguous_term. Backend process_question có nhánh needs_clarification trước LLM, nhưng fallbackdetect(raw_stt) không truyền alternatives. Helper capture_pending/resolve_pending_correction đã giữ và thay một thuật ngữ trong câu gốc bất kỳ; select_asr_candidate_frame hỗ trợ pending tổng quát (không chỉ câu có học), kiểm đúng một occurrence, cùng session/revision. Không cần thêm loại intent hay đổi transport protocol.

## Phương án nhỏ để phản biện

Trong detect_academic_ambiguity, tận dụng domain guard/input validation sẵn có: một token primary viết tắt ASCII chỉ gồm phụ âm, 2–6 ký tự, chưa có trong shared catalogue; một alternative cùng toàn bộ khung chỉ khác đúng token này, thay bằng acronym có trong catalogue, cùng độ dài và khác đúng một ký tự. Hỏi rõ token primary, không tự sửa/chọn alternative. Giới hạn một token; nếu nhiều vị trí hoặc nhiều primary spans mâu thuẫn thì không chọn bừa. Giữ raw, confidence, alternatives nguyên trạng; biết thuật ngữ rồi không ép hỏi lại; đại từ ai, từ pin, tên Nam không đủ shape. Bảo vệ URL/email. Không thêm alias, phonetic scorer, provider, cấu hình hay dependency.

Backend needs_clarification fallback truyền alternatives vào detector để lấy đúng heard_term và capture pending câu gốc. Hai file ứng dụng dự kiến: session_speech_context.py, robot_backend.py. Voice listener đã gọi helper đúng; không sửa VAD/gain/giọng/timer/queue. Tests độc lập phải gồm semantic positives/negatives, transport envelope thật lưu pending + corrected PLC giữ đúng câu dùng-làm-gì, safety/source/session reset guards. Chưa chốt ownership/acceptance trước advisory và baseline.
