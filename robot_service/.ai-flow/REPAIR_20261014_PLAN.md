# implementation — Claude plan, Gemini backend chính, DeepSeek coding

## Amendment verification — timing fixture socialfollowup

Fullbackend mới1404PASS1FAIL3skip109subtests; fail `test_social_followup_integration.py::SocialFollowupIntegrationTests::test_sustained_happy_affect_triggers_social_followup`, isolatedfile11PASS. Fixturestartmonotonic trướcprocess_question vàdeadline0.15s gây phụ thuộc chuẩn bị/scheduler; không chứng minh production hỏng. Claude đã tưvấn sửa fixtureonly, Gemini review. DeepSeek thêmownership duy nhất `AI ADAM/tests/test_social_followup_integration.py`: fakeclock côlập ở biếnmodule backend.time, không patch globaltime, playbackstartlúcfirstpoll/publish, giữ nguyên ngưỡng/assert/queued/playing/terminal/interrupt/cooldown. Tracker được truyền timestamp từbackend, policy dùngturncounter, không cần patch moduletracker. Fake sleep advanceclock vàreal_sleep(0) nhườngthread; queue waitsreal không quyếtđịnh deadlinefake. Không thêm clockclass/config runtime. Regressionfixturepreparationdelay/terminal, chạy lặptesthappy20lần, wholefile, fullbackend. Không tăngsleep duration/nớitest/productionfallback. Giữ logfullfail trướcfix.

Context `.ai-flow/REPAIR_20261014_CONTEXT.md`. Claude tư vấn từ context do shellaborted; GPT spot-check source/evidence. Usercho DeepSeek hỗtrợbackend/coding. Gemini reviewlogic chính dù toolaborted; GPT tự chạy validation. Không chờ vô hạn toolGemini nếu delegatedexecutor DeepSeek hoạt động.

## Batch tuần tự / file ownership

1. DeepSeek solewriter `AI ADAM/tests/test_clarify_delivery.py`, Gemini review. Fix fixture__new__: set_playing_segments, query_queue đúngproduction; is_owner_absent_expired=False; get_turn_segments=[] theo mockcontract nếu cần. Không thêm abstraction/spec lớn, không sửa production/skip/assertđểnéfail. Tất cảtestsfile đạt, không chỉ10 testfailed.
2. DeepSeek delegatedcoding dưới reviewGemini: `AI ADAM/src/voice_listener.py`, `AI ADAM/tests/test_voice_listener.py` hoặc testboundedmới khi fileexisting quáto. Chỉ detectconflict cân/cơ trước long_diffcontinue; repair khi cóaltmatching và explicit academicintent hỗtrợduynhất. Ambiguous khôngđủevidence thì clarify. Không sửa cânthiếtbị dù cóPLC/tựđộng/active_major. Giữraw/alt/conf/reason, bounded khônggọiLLM. Không hạ thresholdglobal. Tests cue ngành, historicalphrase, thiếtbị5kg/dâychuyền, noalt, thirdaltconflict, từđệm, normalizeold.
3. DeepSeek delegatedcoding dưới reviewGemini: `AI ADAM/src/conversation/context_resolver.py` + `AI ADAM/tests/test_conversation_session.py` hoặc testboundedmới. Xử lý 'ngành bạn/bản vừa khuyên/gợi ý/tư vấn' bằng assistantdomain_history hiệncó trướctechnicalguard. Recommendation rõmộtngành thìresolve; so sánhkhôngkhuyên/khônghistory/negated/đa recommendation thìclarify. active_major trái ngànhrecommendation khôngđượcghiđè. Khôngstate mới nếu historyđủ; khôngnớiofficial/source/technicalstandalone guards. Test resetphiên/negative/advisoryvstechnical.
4. Marker cũ chưa đủcause: khôngsửa semantics/codeFlutter. Ghi analysis và missingrawordering; khôngxóacheckerassert. Flutterhistoricalunknown: fullJSON+analyze mới, không gọi đãfixhistory.

DeepSeek executor chỉallowedfiles/hash/exactoldtext. Khôngcoding haiagentcùnglúc. GPT khôngappcode. Giữchangesngườidùng, khôngREADME/Vision/5s/45s/gain/VAD/MQTT/sourcepolicy. Khôngdeploy/restart trong lượtlocalfix; acoustic/humanvoice để rolloutđượcchốt sau.

## Validation / acceptance

Root PYTHONPATH=`D:\robot_service\AI ADAM;D:\robot_service\AI ADAM\src`; Python=`D:/robot_service/AI ADAM/venv/Scripts/python.exe`.

- Batch1: `python -m pytest "AI ADAM/tests/test_clarify_delivery.py" -q`.
- Batch2: `python -m pytest "AI ADAM/tests/test_voice_listener.py" -q` và filemới nếu có.
- Batch3: `python -m pytest "AI ADAM/tests/test_conversation_session.py" -q` và filemới nếu có.
- GPT cuối: `python -m pytest "AI ADAM/tests" -q`; `python -m pytest Audio_service/tests -q` nếu voicecapturecontract rủiro; `git diff --check` theo paths đãsửa.
- Flutterroot: `C:/src/flutter/flutter/bin/flutter.bat test --no-pub --reporter json`, `C:/src/flutter/flutter/bin/flutter.bat analyze --no-pub`.

Mỗi batch tests0fail, fullbackend0fail, không tăngskip/nớiguard; fixtures không runtimefallback; STTthiếtbị khôngbịépngành; resolver trả đúngrecommendation hoặcclarify, không bịa. Gemini review excerpts/diff vàGPTtựtests, ghi rõ agentnàotựchạy/không. Historicalmarker/Flutterunknown là limitation chưaclear, khôngfakePASS. State khôngcomplete toànproject khi gatescòn.
