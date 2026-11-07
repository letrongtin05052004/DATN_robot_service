# Implementation plan — mixed speech, latency, subtitle15/10

planning → implementation → verification; Codex context/plan/finalverdict, Gemini backendchính, DeepSeek coding từngbatch. KhôngClaude/Muse/Antigravity. Khônghai codingagentđồngthời; khôngappedit bởiCodex. Advisory thật DeepSeek success/modeldeepseek-flash/4680tokens,truncatedwsserver đãghi; Gemini kết nối trả review nhưng shellaborted, dùngsourceexcerpt/codingexecutor và khôngclaimtựshell.

## Phạm vi và nguồn

User bốný và .ai-flow/MIXED_SPEECH_CONTEXT.md; physicalreport artifacts/e2e_provider_live_20261015/REPORT.md. Không đổiVision,5s45s,MQTTprotocolaudio/gain/VAD/noise/keys/modelupstream; không thêmASR/dependency nặng, không đổiBlackberry/Redmi thànhPi. KhônghứaSTT đúng mọiaccent. Khôngtựdeploy/sound; realAPI replay khôngloa được phép khi cần kiểmprovider.

## Batch/ownership tuần tự

Điều phối cập nhật: Gemini executor B timeout90s, chưa áp file. Gemini subagent kết nối được nhưng đề xuất đầu sai path/token đã bị Codex từ chối. Gemini giữ backend lead thiết kế/review; DeepSeek thực hiện coding B/C qua guarded executor rồi Gemini+Codex review source/test. Không chuyển ownership đồng thời; mọi application edit vẫn qua executor.

A DeepSeek coding, Gemini review backend: AI ADAM/src/retrieval.py, src/db_tools.py, tests/test_mixed_speech_routing.py (mới). Tái hiện rawM5; regexcontactintent không được bắt camera-cho-robot là xin sốđiệnthoại, matchkeywordphòng theo wordboundary (EDMkhôngtrongRedmi). Khônglàm yếu staff/room/majorroute. Codex tựtest sauhandoff.

B Gemini backendcoding: AI ADAM/src/voice_listener.py, src/camera_server.py, robot_backend.py; DeepSeek tests/test_stt_latency_feedback.py sauGemini. STTphrase giới hạn3worker/sắpđúngvịtrí/anyerror khôngpartial, đặt recognizer.operation_timeout6s để tránh chờrequest vôhạn; không thêmphrase_hints giả. Phản hồi 'Đã nhận âm thanh, đang nhận dạng…' ngaypacketđượcworker nhận và chỉkhiphiênactive, khôngwake hoặcgiảfinaltext; khiSTT xong gửi questiontyping trước tácvụLLMcorrection/retrieval chậm, giữ raw/canonicalmetadata. Dùng callback/UIeventhạ tầng hiệncó, khôngimportbackendtrongworker; clearfeedback trênmọiexit/error/goodbye/sessionchange, khôngghiđèaudio đangphát. Logmonotonic receive/start/STTfinal/queryenqueue đểđo đượcdelays, khônglogsecret. Kiểmtimeouts/failure/cancellation và đối chiếu dùngcùngaudiochiađoạnserial-vsparallel.

C Gemini backendcoding: AI ADAM/src/speech_terms.py (mới), src/tts_stream.py; DeepSeek tests/test_mixed_speech_pronunciation.py và artifacts/e2e_live_20261015/turn.py đểnguồnhỏi cũngdùngchuẩnTTSmới. Cataloggọn whitelisted product/technicalterms: Raspberry Pi, Arduino, ESP32, Jetson, STM32, Redmi, Blackberry, Linux, Python, GPIO, PLC, PID, SCADA, CAD/CAM/CNC, Modbus, Ethernet. Textdisplay/rawkhôngphiênâm, acronymPLCphảiEnglishLkhôngEn. Azure nativeSSMLswitchEnglishvoice từngspan, escapingtext/trustboundary; Edge customSSMLkhônghỗtrợ nên voiceSwitch bằngCommunicate từngspan, boundedtotalbudget/returnNone nếuanyspanfail (khôngpartial). Tránhrequestmỗiword; gộpspancùnglang. Giữproviders/fallback/style/IDpipeline. RealAzure/Edge tạoaudiofileprobe+ffprobe khôngphátloa, tách chấtnội dung/âmhọcchưaPASSngườinghe.

D Gemini triage phụđề từevidence, DeepSeek regression/coding sửa nhỏ nhất nếutáihiện. Ownercandidate AI ADAM/src/ws_server.py, src/camera_server.py, robot_backend.py; Flutterlib/services/robot_socket_service.dart vàtestmới chỉnếutáihiện chứngminhclientcause. Bắtbuộc logACKreceive/callbackduration, WSqueued/sendduration theoID, khônglogpayload. Regression delayedcallback/slowclient/lateACK/duplicate/failure/cancellation/currentturn giữsinglecompletedexacttext vàkhôngfakeplayed. Khôngtuyênbốfixtrễ26s chỉvìđủmarker hoặcgánpin3%làcause. Nếuchưaxácđịnhcausehistorical: instrumentation+replayPASS riêng, giữCHANGES_REQUIRED/E2Egate; khôngsửaUIđoánmò/khôngtimeoutmùđểgiảcompleted.

E DeepSeek chỉtest/docs: docs/test_E2E_tiep_theo.md, tests/test_mixed_speech_dialogue_matrix.py. Mỗiloại5cases: shortcontextfollowups vs multi-intent đủvế, cùngýnghĩa/tênsảnphẩm/phủđịnh. Kịchbảnsốngsource5short/5long, đọcEnglishtermđúng, khôngépuserhỏingắn hoặccoi50/50làsốliệuthốngkê. Giữ2ngành/PLC/MCUnonmandatory hiệnđãtest, khôngtraining/kiếntrúcassistantmới.

## Acceptance và validation

A2 cùng lỗi routing, không mở phạm vi mới: ba biến thể câu điện thoại Redmi+Android/camera/robot vẫn structured→phòngX03.04. DeepSeek tiếp D+A2 tuần tự sau bilingual: ownership thêm retrieval.py/tests/test_mixed_speech_routing.py, guard technical-phone trướccontactmatch, giữ sốđiệnthoại/email/staff/unitlookup thật. Regression ba biến thể phải semantic/routeNone. Manifest MIXED_D_A2_TASK.json thay D riêng để giảm overhead.

Bổ sung evidence đúng lỗi gốc: clean native English TTS replay vi-VN vẫn thành Blackberry Passport(conf0.945), en-US cùng lời phát nhận Raspberry Pi 4 nhưng hỏng phần Việt. Artifact ENGLISH_STT_ROOT_CAUSE.json. Gemini lead chốt targeted English same-audio confirmation, không dùng toàn câu English hay so confidence hai locale. DeepSeek owner voice_listener.py + new test_bilingual_product_confirmation.py: chỉ brand ambiguous + context kỹ thuật và không explicit phone; tối đa một request en-US bằng recognizer riêng timeout4s, chỉ canonical board name/model có evidence duy nhất; giữ raw/alternatives/negation/câu dài, stale session guard sau request; không đủ evidence hỏi lại. Existing QueryEnvelope mang normalized/reason, backend không cần file mới hay sửa transport. Không tạo semantic_repair.py như đường dẫn gợi ý không tồn tại.

Sau mỗibatch Codex đọcdiff, testsđích vàbaseline liênquan, Gemini review bằngsource/evidence. TestRED cầnthực sựtáihiện trướcfix, khôngweakenassertion. Diffngoàiscope giữnguyên.

Repo root PYTHONPATH='D:/robot_service/AI ADAM;D:/robot_service/AI ADAM/src'. Python='AI ADAM/venv/Scripts/python.exe' -Xutf8 -mpytest:
- A: tests/test_mixed_speech_routing.py, tests/test_scope_routing.py, tests/test_retrieval.py (nếutồntại; manifestchọnđúngfile).
- B: tests/test_stt_latency_feedback.py, tests/test_stt_phrase_segments.py, tests/test_voice_query_lifecycle.py, tests/test_voice_listener.py.
- C: tests/test_mixed_speech_pronunciation.py, tests/test_affect_tts.py, tests/test_deepseek_tts_delivery.py, tests/test_stt_technical_entities.py.
- D: testWS/ACK/subtitleregression cósẵn + testmới đãgiao; nếuđổiFlutter thìfluttertest/analyze bắtbuộc.
- Cuối: full AI ADAM/tests -q -rs, Audio_service/tests liênquan khôngnếukhôngđổi; Fluttertest/analyze nếuđổiFlutter.

RealAPI probe generatedmixedTTS→STT replaybounded, khôngloa; đothờigian/giữnguyênrawresultvàerrors, khôngcamkếtmạngmọilúc. PhysicalE2E/sttlatencyuserperception/subtitlesync saurolloutphảicùnguser, chưaPASStrongunit. Chỉcompletephạmviđãchứngminh; báođạtvàgatecònlạirõ.
