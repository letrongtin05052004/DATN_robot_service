# planning151 — empty exact recall sau reset thực tế

Physical150_reset1: SID144820 kết thúc tự nhiên14:50:37; tabletwake mớiSID145050_55678978 lúc14:50:50; first raw `câu đầu tiên mình hỏi là gì` nhận outside-scope158chars. Không leakSCADA nhưng trả lời sai loại; không phải thiếu nguồn kiến thức. Source149 stream_answer5797–5859 chỉ trả sớm khi local_archive_recall có quote; None rơi xuống scopeguard.

Ownership: DeepSeek sole appwriter `AI ADAM/src/assistant.py`, chỉ blocklocalarchiverecall. Codex docs/testtool/independenttests; Gemini read-only counterreview. Không Fluttertrack. Helper `session_speech_context.py` read-only; reuse exact `_classify_recall` hiện có, không API mới/solver/config/dependency.

Smallest fix: trong cùng outerrawblocked/offtopic guards, sau helper trả bình thườngNone, exactknownfirst/last/assistantlast recall và không có prior USER non-recall_meta trong session_transcript: localreply `Adam chưa có nội dung phù hợp trong phiên hiện tại để nhắc lại.` Không prefixBạnđãhỏi/Adamvừanói. Reuse existing adduser/addassistant/tagbothrecall_meta/providerlocal_archive. Helper/classifierexception phải failclosed, không kích hoạtfallback. Unsafe prioruser không được coiempty. Thànhcôngquotedrecall nguyên. Chỉ exactgrammar; ordinal/semantic/missingNth giữ behavior tới khi cóevidence riêng (`ponytail:` comment ceiling/upgradepath).

Không sửa phaseplanning appcode. REDtest trước chốt implementation: `review_empty_recall151.py` với empty5questionsx2modes/repeatedmeta/realquotes/reset/unsafehistory/helpererror/compoundinjection/offtopic/safety/ordinalnegative. Test mocks không E2E. Tests do Codex sở hữu, executor read-only.

Validation cwdAI ADAM: venv/Scripts/python.exe -X utf8 -m pytest ../artifacts/session_context_20261018/review_empty_recall151.py ../artifacts/session_context_20261018/review_resolution149.py tests/test_unknown_correction_and_user_recall_20261017.py tests/test_adjacent_unknown_raw_archive_20261017.py -q --tb=short. SaufocusPASS Codex heldouts/sourcecounterreview/fullalltestsbackendOFF (--runxfail/XMLfresh) rồi newhashreload+physicalfreshresetrecall. Không lấyunitPASSthayphysical; H3vàG09blockersriêng vẫnOPEN.

Runtime150 stop14:53:26 launcher23940/child11492 sauHTTPthinking/speaking/queueidle vàcommandlineidentityverified; phiên test145050 lúcstop cònactive do packetsngoàitrial, KHÔNGgán stop thànhnaturalexpiryPASS. Giữrawlogs. MQTT/Audio khôngstop. Khôngcodingagentkhácđangchạy.
