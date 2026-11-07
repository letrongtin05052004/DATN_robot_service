# PLAN — voice/sync/memory round2

## Context/evidence

Request `artifacts/voice_sync_round2/REQUEST.md`. Video tải đủ1239402757byte,10:53.07,metadata creation15/10/2026 22:16:21+07 (user nêu16/10,giữ nguyên báo cáo user,không suy clock tuyệt đối). Log rollout1.0.14+21 có câu “hoặc gõ vào”,user“không phải Titan Ý mình nói là python”,scopeguard taxonomy reject. SessionManager cắt message_history còn12message; domain_history còn6message. Phải giữ transcript đầy đủ trongRAM tớiend session và pendingclarification.

Planning advisor live success7571tokens,truncation rõ; không verdict. Native AzureSDK probe thật `native_timing_probe.json`: WordBoundary+visemes cùngMP3,NamMinh,IPA. text_offset làSSMLoffset KHÔNG dùng như plaintextoffset; map tuần tự e.text về canonical text,convert end_index sangUTF16 choDart. Video survey/evidence còn hoàn tất trước verdict.

## Ownership/thứ tự

Antigravity E bắt buộc đọc `.ai-flow/FLUTTER_ROUND2_TASK.md` cùng backend handoff tổng hợp trước khi sửa; các hợp đồng fullcaption cũ đã hết hiệu lực.

Codex chỉ điều phối/tooling/evidence/test/rollout,không appcoding. DeepSeek guarded batches tuần tự A→B→C→D,Antigravity Flutter sau backendhandoff; không concurrentcoding,khôngClaude/Muse. Không đổi unrelateddirtyedits.

A DeepSeek: `AI ADAM/src/speech_terms.py`, `src/voice_listener.py`, mới `tests/test_round2_terms.py`. Catalog thêmAI,AIoT IPA; canonicaldisplay Python/AI/AIoT/IoT/PLC/SCADA cả user/answer pipeline dùng chunghelper. Spokenaliases theo cách đọcViệt/English bounded; không mapTitan/Poc/BOC thànhPython/PLC toàncục. “ai” đại từ/“Ai làmrobot?”/URL/email/người thật không bị thay. Lowercaseai chỉ canonical khi ngữcảnhAI rõ,AIoT longestfirst; XMLsafe/negation/raw audit giữ. Chỉ bổ sung lexicon ởvoice_listener,khôngSTTprovider/VAD.

B DeepSeek: `AI ADAM/src/assistant.py`, `src/conversation/session_state.py`, `src/conversation/session_manager.py`, mới `tests/test_round2_session_memory.py`, `tests/test_round2_voice_only.py`. Giữ full user/assistant transcript RAM không cắt ởactive session,bao gồm clarification/refusal; recentworkingview có thể bounded nhưng fullarchive phải thật sự được dùng cho recall/clarification,tuyệt đối không gửi lịch sử nội bộ/safetyblocked lêncloud. Pendingclarification stores originalquestion/heardterm/assistantquestion/sessionid; correction rõ nối lại câu gốc TRƯỚCscope domain refusal nhưng SAUraw safety/injection/offtopic checks; chỉ sameactive session và antecedent thật,không thayTitan toàncục. Nếu vẫnmơhồ hỏi bằnglời,không bypassguard. End/reset xóa archive/pending,kể cảreplaced/timeout/goodbye. Rawuser audit và correctedquery tách. Prompt tấtcảLLMroutes voice-only,KhoaIUH,gọn,không gõ/chat/fileupload. Output deterministic guard hẹp cho yêu cầu usergõđểlàmrõ,không vôhiệu cấm/negation hoặc hướngdẫn lậptrình hợp lệ. Canonicaldisplay trước record/yield nênTTS/subtitle giốngnhau. Tests giữ>=40turns cảspeaker,recall đầu/cuối,sequenceTitan→Python qua stream_answer thật,multi-turn làmrõ,stale/reset/offtopic/injection/sourceguard; khôngfakeanswer đểclaimqualityLLM.

C DeepSeek: `AI ADAM/src/tts_stream.py`,mới `src/speech_timeline.py`, `requirements.txt`,mới `tests/test_round2_native_timing.py`. Một dependency native `azure-cognitiveservices-speech==1.52.0` cần cho WordBoundary/viseme,venv đã cài probe; khôngnângOS/dependencykhác. GiữREST path APItestslegacy; production request timing explicit qua download_tts optional `with_timing=True`,return_meta audio+timing của CÙNGsynthesis (không secondcall/secondvoice/globalcache). Boundedtimeout,cancel,error khôngpartial; nativeIPA/prosody/providerpin nhưcũ. New timing schema `{"version":1,"source":"azure","words":[{"offset_ms":number,"end":UTF16index}],"visemes":[{"offset_ms":number,"id":0..21}],"duration_ms":number}`. Offsetsfinite/monotonic,boundedcount/endtextlength,wordmap failclosed,Unicode/punctuation/repeatedtermsSSMLescaped. NoSDK/noevents:timingabsent với lýdo rõ,không bịa timestamp. Legacy no-timing behavior giữexplicit; khôngclaimnativefallback synchronized. Khôngprovider reroute ngầm. Tests fakeSDK deterministic plusprobe thậtno speaker.

D DeepSeek: `AI ADAM/robot_backend.py`, `src/ws_server.py`,mới `tests/test_round2_timeline_delivery.py`. Giữ audio+meta trong mỗiitem,prepublish canonical `meta.text` và timing/hashaudio gắn chínhseg_message_id TRƯỚCpublish audio; khôngsharedmutablecrosssegment,khôngglobalcache,khôngdoubleTTS. Optional `timing` trên subtitlepayload (not MQTTprotocolchange); validate tạiWS trustboundary bằngsharedhelper. Gắn SHA256bytes trongtimingđểaudit. Greeting/socialfollowup phải requestmetadata và gửitiming nếu có,không bỏ rơi đường phụ. Tương thíchmockslegacy signature có test,không nuốtTypeErrornội bộ. ACKplaying/played unchanged,no fakecompletion. Pi khôngappchange bắtbuộc vìACKstart/duration hiện có; callback ngaytrướcaplay có startup+networkuncertainty cầnghi rõ,khôngclaim sampleaccurate acrossdevices.

E Antigravity sauD: `Adam_face_tablet/apptest/lib/services/robot_socket_service.dart`, `lib/adam/adam_face_engine.dart`, `test/robot_socket_audio_events_test.dart`, `test/subtitle_segment_sync_test.dart`, mới `test/speech_timeline_test.dart`. Parsevalidateoptional timeline wholepacket,buffer theoID. ACKplaying starts monotonicStopwatch; timer20ms dùngnativeoffsets—notduration/wordcount. Prefix chữ chỉ đếnboundaryđãqua; initial trướcfirstword rỗng,typingtrue,no fullflash. VisemeIDs cập nhật mouthopenness từ cùngclock; engineAPI timed mode tắt randommouthtimer,giữ facialemotion/blink/gaze. Tại silenceid0 đóng; played/clear/fail/stop/dispose/disconnect cancel timeline+close,exactcompletion afterplayed only. Latecaption khi đãACKplaying phải trừelapsed từACKkhôngrestartclock; duplicateplayingkhôngreset,staleAkhôngđèB. BuffernextBkhôngđèA. Legacy thiếu/malformedtiming khôngtrở fullflash: bảo thủ hiện theoaudio-wordheuristic đánh dấu fallback ước lượng tronglog/tests,không claim chuẩn; no completionuntilplayed. New runtime Azure phải cung cấp native timelineđể fallbackkhôngđượcgọiđạt ởprobe. Reminder5s/45s vàcolors giữ. Tests cover allabove+Unicode/multisegment/invalidhuge/legacy/timerteardown160ms.

## Verification/acceptance

Rà soát memory bổ sung D2 (DeepSeek, sau D1): `robot_backend.py` và `tests/test_round2_timeline_delivery.py` phải ghi các lời chào/__clarify__/social follow-up và lượt bị input-language guard chặn vào transcript phiên đang hoạt động; không tạo user giả, không ghi trùng hai nhánh đã add_message, không tạo phiên mới chỉ để log. Archive giữ cả lượt bị chặn nhưng không đưa chúng vào verified domain/cloud history. Đây thuộc yêu cầu giữ đủ hội thoại hiện tại, không đổi scopeguard hay timer.

Ownership C1 bổ sung `tests/test_round2_tts_native_integration.py` để tách test tích hợp download_tts khỏi helper tests, giữ batch dưới28000ký tự.

Mapping C sửa sau review: dùng chuẩn hóa phát âm hiện có để ánh xạ các prefix canonical, kiểm spoken đúng bằng normalize_tts_text(display). Không chấp nhận alignment đoán cho spoken không tương ứng. Lazy import normalizer trong hàm để tránh vòng import; không nhân bản pronunciation map. SDK event tìm tuần tự, Unicode end vẫn theo display gốc.

B2 ownership thêm `tests/test_round2_clarification_integration.py` cho sequence thật qua `stream_answer`; test helper không thay bằng chứng integration.

C/D mapping làm rõ: `meta.text` phải là canonical display gốc, không phải `normalize_tts_text()` chứa “A Đam/Ai U Hát”. Native helper ánh xạ boundary của spoken-normalized về canonical display; giữ nguyên pronunciation map hiện có. Timing gắn SHA256 audio, validator dùng chung tại WS.

Ownership B2: DeepSeek được tạo `src/session_speech_context.py` để tách logic thuần nhỏ và kiểm thử; `tests/test_scope_routing.py` chỉ đọc tham chiếu factory, không sửa. Archive chỉ dùng local recall và pending, không chuyển wholesale lên cloud.

Ownership bổ sung: DeepSeek B1 được tạo `src/robot_speech_policy.py`, B0 tạo `tests/test_round2_session_retention.py`; A sửa `tests/test_single_voice_terms.py` để kiểm catalog23term thay21. Không đổi track khác.

- Không hứa100% độchínhxácSTT/LLM với mọi tiếngngười; invariant giữ100%turns đãnhậntrongactive session,test fullarchive/clearonend. Đính chính cóantecedent phải trởvềcâugốc,không scopefalse refusal. Khôngnớisafety/nguồn/IUHguard hoặc cloudprivacy.
- Canonical thuậtngữ trên display nhưng ai đạitừgiữ; Python/AI/AIoT/IoT phátâmIPA,NamMinh/PLC/SCADAgiữ. VideoASR không chứngminhâm sắc.
- Nativeboundary+viseme cùngaudio gắn đúngID; ACKactualplaying starts cả2,playedcompletes. Nativeprobe và deterministicclienttests chứngminhlogic,physicalsync phảiusernghe/xem saurollout.
- Từ `AI ADAM`: `venv/Scripts/python.exe -X utf8 -m pytest tests -q --tb=short -rs --junitxml=../artifacts/voice_sync_round2/pytest_final.xml`.
- Từ `Adam_face_tablet/apptest`: `C:\src\flutter\flutter\bin\flutter.bat test --no-pub` 3lần; `flutter analyze --no-pub`.
- Probe native TTS/livemodel với retrievalfixture ghi rõ,no speaker. Diffreview và advisorverification khi diff lớn; Codex tựkếtluận.

## Rollout sau sourcePASS

User đãcho phép nạp: snapshot PID/hashes/APKold; stopbackend/Audio/Vision/tablet giữMQTTWindows/Pi khôngrestart. Buildrelease --no-pub --build-name=1.0.15 --build-number=22,cài-r giữdata; giữPi source nếu hashkhớp. Khởibackendnewlog/Audio/Vision/app,ADBreverse,verifyinstalledhash/version/status/WS/MQTT. KhôngchủđộngspeakerE2E. Khôngcommit/push,khôngOS/modeltraining/dependencykhác,gain/VAD/5s/45s/sourceguard nguyên.
