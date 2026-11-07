# PLAN — IMG_4823.MOV, 15/10/2026

## Context và evidence

Request `artifacts/user_video_review_20261015/REQUEST.md`; video12:03.28, creation16:30:23+07, tải đủ1,337,381,175byte. Đã khảo sát48frame15s trên4sheet, frame11:20 rõ câu đính chính, ASR năm trích đoạn video; log16:30–16:42 khớp diễn biến. Không tuyên bố xem mọi frame hoặc nghe chuẩn bằng ASR.

Các nhóm lỗi có timestamp tính từ đầu video, sai số căn mốc camera chưa hiệu chỉnh từng frame:
- 00:50–01:15 và các lượt chuyên môn: voice switch NamMinh→Guy trên PLC/SCADA/CNC (source chứng minh); một giọng duy nhất và English pronunciation là yêu cầu mới.
- 02:58–03:47: hỏi chốt lại ngành sau khi đã nêu sở thích/chốt Cơ điện tử nhưng Adam nói chưa biết sở thích (log16:33:21–16:34:10). Thêm lỗi mất ngữ cảnh.
- 04:05–04:22: nêu cơ khí+điện tử+điều khiển+lập trình bị từ chối. Log OutputGuard reject unsupported_institutional_claim; chưa có raw rejected answer nên không tự coi mọi reject là false positive.
- 07:44–08:23: yêu cầu2–3câu, có3câu nội dung nhưng nối2câu mời hỏi thêm. Nguồn boilerplate user_affect.py và robot_backend.py social followup, không chỉ prompt.
- 08:34–09:27: phản hồi phủ định tuyệt đối/thừa ('Không đúng. Adam chưa nói vậy') trong so sánh trọng tâm; tránh quy cả ngành chỉ làm robot mua sẵn. Cần prompt khách quan, không bịa chương trình trường.
- 09:35–11:01: PLC bị nghe poc rồi rõ PLC; câu trả lời lan man và hỏi trường nào. Không tự đổi mọi poc→PLC; khi không rõ phải hỏi lại. Nội dung chương trình IUH cần nguồn, không trả như đã xác minh từ kiến thức chung.
- 11:15–11:32: đính chính robot phục vụ IUH bị từ chối. Backend3178: OutputGuard reject unsupported_sentence:Đúng.; không nới scope hoặc xóa OutputGuard.
- Phụ đề:162started/completed ởlog mới khớpACK ởsai sốclock banđầu; không tái hiện trễ25.879s lịch sử. UI hiện chia đều word theo tổngduration (không word-boundary thật); không đủ cơ sở đồng bộ từng từ. Sửa hiển thị theo đoạn tạiACKplaying, không fakeplayed/completed và không đổi protocol/FIFO.

## Ownership, thứ tự

Codex chỉ plan/tooling phân tích/review/final tests; Gemini backend lead review từ excerpt và evidence (shell aborted, không claim tự chạy). DeepSeek coding backend qua guarded executor; xong backend mới Antigravity Flutter. Không Claude/Muse, không hai coding agents đồng thời.

A. DeepSeek: `AI ADAM/src/speech_terms.py`, `src/tts_stream.py`, `tests/test_mixed_speech_pronunciation.py`, `tests/test_single_voice_terms.py` mới. Azure một `<voice name=vi-VN-NamMinhNeural>`/prosody, phonemeIPA catalogEnglish, escape text/attrs, display nguyên. ProbeNamMinhIPAHTTP200 thật. Giữ timeout/retry/providerpin/khôngpartial. EdgeCommunicate khôngSSML: failclosed câu cóterm thay vì đổivoice hoặc đọc sai, không âm thầm chuyểnprovider trong pinnedturn; pureVI không đổi. Quyết định giới hạn rõ, không claim Edge mixed support. Không đổi model/giọng toàn câu/dependency/khóa.

B1. DeepSeek: `AI ADAM/src/assistant.py`, `tests/test_video_iuh_identity.py` mới. System/domain identity mặc định phục vụ Khoa Công nghệ Cơ khí IUH, không hỏi thừa trường. Narrow role-correction acknowledgement sau safety, không nuốt câu hỏi ghép/học phí/injection/otherinstitution; role biết từ cấu hình không đồng nghĩa dữ liệu chương trình đã verified. Prompt domain gọn2–3câu thông thường, đầy đủ các ý/safety, explicit length ưu tiên; không hardtruncate/max_tokens gây dởcâu. Không bịa môn/mã tín chỉ và không bỏ OutputGuard. Nếu cần sửa retrieval classifier, báo Codex trước mở ownership.

B2. DeepSeek: `AI ADAM/src/assistant.py`, `src/conversation/context_resolver.py` chỉ nếu regression chứng minh, `robot_backend.py`, `tests/test_video_dialogue_context.py` mới, `tests/test_video_concise_followup.py` mới. Giữ user preference/khuyến nghị verified cho câu chốt ngành ngắn, không hồi sinh context sau reset/topic switch/block. So sánh 'hai ngành đó' không ép thành một ngành. Skip social boilerplate khi user muốn ngắn/chốt/tóm tắt; không cắt ý của model hoặc cảnh báo an toàn. Không thaylogicemotion/Vision/timer. B1 xong mới B2 sửaassistant cùngfile.

C. Antigravity: `Adam_face_tablet/apptest/lib/services/robot_socket_service.dart`, `test/robot_socket_audio_events_test.dart`, `test/subtitle_segment_sync_test.dart` mới. Hiện trọncaption khiACKplaying cùngID, không timerwordheuristic; buffering trướcplaying, exactsinglecompletion sauplayed, cancel/fail/duplicate/out-of-order giữ. Không thayreminder5s/identity45s/màu/engine/protocol. Backendhandoff trướcFlutter; khôngbuild/càiAPK.

## Acceptance và verification

1. SSML có đúng một voice hiện tại; termsIPAEnglishL=/ɛl/ không/en/; fullname/model/textXML/an toàn/empty/error tests. Providerprobeaudio thậtdecode được, không loa; chất giọng/ngheEnglish cầnusernghe saurollout.
2. LượtIUHcorrection thực khôngfall vềSAFE_REFUSAL khi chỉ nhắcidentity. Câu ghép hỏi chương trình/học phí vẫn sourcechecked; injection/ngoài miền giữ reject. Không hỏi lại trường đã biết. Không khẳng định mônPLC IUH khi thiếu tài liệu.
3. Transcript sequencevideo qua stream_answer/resolver thật (providersmocked rõ) giữ sởthích/chốtngành/haingành; orphan/reset/negative/injectionkhôngmượnhistory. Conciseprompt và suppressionfollowup test được, không dùngfakeLLM đểclaim chất lượng nộidungthực.
4. Flutter khôngẩn đoạn đangđọc chờ timerước lượng; IDpending/played/fail/interrupt/singlecompletion/regressionreminder giữ. Video mới/E2E sau rollout mới kết luận sync, không gọi historical25sđãfix.

Lệnh chính từrepo root:
- Từ `AI ADAM`: `& venv/Scripts/python.exe -X utf8 -m pytest tests -q --tb=short -rs --junitxml=../artifacts/user_video_review_20261015/pytest_final.xml` (cwd đúng package `src`, tránh phụ thuộc thứ tự import khi chọn riêng test từ repo root).
- `& 'AI ADAM/venv/Scripts/python.exe' -X utf8 -m pytest Audio_service/tests -q --tb=short` (chỉ khi chạm Audio_service; không owner hiện tại).
- Từ `Adam_face_tablet/apptest`: `flutter test --no-pub`; `flutter analyze --no-pub`.
- Targeted commands chính xác mỗi manifest; Codex tự chạy final validation, review từng taskdiff không quy dirtyedits cũ cho task.

Không làm: deploy/restart/buildAPK/playback mới, Vision/timer/gain/VAD/MQTT/noise/OS/dependency, duyệt nguồn pending, mở rộngcatalogngoàitermhiệncó. Giữ evidence lỗi trước sửa và baseline file theo batch. Nếu nativephoneme khôngđọcđúng hoặc Antigravity/executor bịchặn: báo blocker, không đổi giọng/bypass/quyền ngầm.
