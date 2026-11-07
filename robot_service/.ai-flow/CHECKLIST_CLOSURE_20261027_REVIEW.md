# Review đang chạy — không phải final verdict

## Native/dependency

DeepSeek đề xuất tách dependency production, giữ camera native APT, kiểm import permutations/camera thật. GPT tìm stack triton/knobs.py, gỡ orphan GPU packages trong venv, nhưng còn triton user-site shadow. -s chứng minh reverse import PASS. Venv chuyển include-system-site-packages=false và bridge nguyên package/metadata APT thật theo Requires-Dist + dpkg ownership; thêm pkg_resources implicit FER import. pip check sạch; apt-get check PASS; dpkg --audit trống. Sáu import orders, camera 30 frames + FER inference PASS cả trước/sau reboot Pi. Agent không có shell; GPT chạy tất cả các lệnh.

## Conversation repair

cloud_6 raw TLC thay PLC: clarifier hợp lệ nhưng thiếu cue "bạn nói rõ" khiến không capture pending. DeepSeek đề xuất cue user-directed; GPT thêm đúng một cue và regression actualstateAPI. 15 focused tests +3subtests PASS; full2092PASS135subtests4oldskips. Gemini đề xuất structured tags nhưng chưa cần redesign cho bug cụ thể; không áp dụng.

Cloud_7 mất predicate, nhưng curriculum PLC có nguồn SQLite row3 nên rút nghi ngờ hallucination. Harness thoát trước social followup complete: giữ failed result, sửa đợi terminal và scope target query/IDs. Cloud_8 machine PASS nhưng confounded ambient next turn: adjudication NOT_ACCEPTED_FOR_GATE_CLOSURE giữ riêng. Cloud_9 scoped stage1 PASS, raw có ambient tail; chưa hoàn thành G01. Cloud_10 actual strict correction bị nghe TLC; Adam đề xuất PLC để xác nhận, chưa phải answer. Cloud_11 oral yes quá muộn, session đã inactive; không accepted và CHANGES_REQUIRED. Không đổi timeout/face ownership để ép PASS.

## Video/measurement

ADB screenrecord 82.36s,1280x800: mở/đóng miệng và progressive captions được kiểm frame. Không audio track Android8.1. User không thể đặt tablet trước webcam; chỉ quay màn hình. Gemini/GPT thống nhất screen PTS/ACK không chứng minh photon/sound physical offset <=50ms hay G09p95<=300ms. G09 physical vẫn OPEN; không mux giả sync.

## Matrix

Gemini đề xuất15case nhưng nhãn G04/G05 không có correction/recall thật và G08 có case không kiểm2khớp, nên không dùng nhãn đó để đóng gate. GPT chuẩn bị9case cụ thể gồm7terms, safety,2joint vàDBknown; regex là initial gate, còn semantic review. Native-English catalog IPA dùng render_ipa_text có sẵn cho standard source; plain/VN variants giữ riêng. Không đổi gain/VAD.

## Soak/reboot

Pi boot_id đổi và3services autostart PASS, audit sau boot PASS. Laptop chưa reboot. Soak đầu dừng để sửa app: NOT_ACCEPTED, giữ samples. Soak final45m đang chạy; không coi thời gian chưa đủ là PASS. G01–G12 vẫn OPEN theo từng criterion cho tới đủ evidence.

## Azure primary và regression so sánh — 12:24, 27/10/2026

Google nhận PLC thành PNJ ở cloud_20, trả lời sai thiết bị. Cùng WAV thực tế, Azure vi-VN nghe đúng toàn câu PLC. Cấu hình user systemd ADAM_STT_PROVIDER=azure, fallback Google khi Azure trống/lỗi; không thêm alias PNJ→PLC. Full regression 2098 PASS trước deploy. Cloud_30 PLC và cloud_31 CNC PASS toàn chuỗi microphone/ACK/native timeline/tablet; SID thực giữ nguyên. Gemini semantic review: PLC đúng; CNC có in 3D chấp nhận scope điều khiển số tổng quan, không dùng làm định nghĩa riêng máy gia công trừ.

Cloud_32 SCADA→Cader, model thay bằng Chế tạo máy. FAIL được giữ nguyên. PhraseListGrammar weight1.5/2.0 trên source WAV và microphone WAV vẫn Scader/Cader; không deploy weight, không thêm alias. Mở rộng bounded comparison grammar ở vai trò nào và đuôi trả lời1/2câu. Comparison verifier chạy cả khi có retrieval; functional guard và memory gates cũ giữ nguyên. Cloud clarifier capture pending kể cả DB-backed. Regression cả local/cloud giữ cader trong câu hỏi lại, explicit SCADA correction khôi phục nguyên predicate; negative mixed/adjunct clauses không bị nhận nhầm. 16 focused PASS5subtests; toàn backend2099PASS137subtests4existing skips,91.17s. Backend chỉ bật lại sau suite.

Soak đang chạy lúc phát hiện lỗi được dừng, giữ soak_before_comparison_guard/ABORTED.json, không tính PASS. Chuỗi oral correction40/41 đang chạy. Chưa có final soak/laptop reboot/G06/G09 physical PASS.

Gemini rút lại suy đoán latency20–30ms/46.6ms: chưa đo tablet, không có uncertainty bound. Screenrecord vẫn chỉ chứng minh hiển thị, không giả PASS độ lệch photon/âm thanh. DeepSeek xác nhận soak observer không chiếm loa/mic, có thể chạy cùng acoustic workload. Archive trong G06 là session_transcript RAM; không có external archive endpoint để gọi.

## Khôi phục thực thi — 27/10/2026, khoảng12:50–12:54

Tool thực thi hoạt động lại; nguyên nhân các lời gọi aborted trước chưa được xác định. Không coi suy đoán socket/permission/thread/proxy là kết luận kỹ thuật. Journal cho thấy host reboot12:47:24, backend/Ollama tựactive12:47:27; tabletWS192.168.42.129:8765 và cameraPi hoạt động. Evidence observed_host_recovery.json ghi sourcehash sau boot, không giả có manifest trước boot.

Soak trước dừng ở1293.76s, thiếu result.json; giữ soak_interrupted_host_restart/INTERRUPTED.json, không PASS. Soak mới unit adam-checklist-soak đang chạy, cần đủ2700s và kiểm samples/error/camera/RSS.

Cloud42 clarifier hợp lệ quote rader nhưng manifest hardcodeCader gây FAIL phép kiểm. DeepSeek đề xuất verifier đối chiếu quoted actual operand. GPT thêm --expect-clarification trong harness, runnerforwardflag; reuse capture_pending+verify_comparison_operands trên actualacceptedquery, không aliasrader→SCADA. Self-check cảrader/Cader và inventedquote/wrongoperand/quotedkeyword/noask negatives PASS; compile/diffcheck PASS. Không thay appsource trong lượt này.

Matrix60/61 thực tếPASS, cùng session_20261027_125221_fb6e617f: hỏi lại cader; oralcorrectionraw scara, evidence alternatives chuẩnSCADA; resolvedquery giữ nguyênSCADAkhácPLCởvaitrònào, reasonpending_correction. AnswerSCADAgiámsát,PLCđiềukhiển; tấtcảsegmentACK/nativeAzureSHA/subtitle/mouth/tabletcompleted PASS. Chưa đủ3freshsessions để đóng toànG01/G04/G07.

User chấp nhận video tablet + log từng đoạn thay đo độ lệch vật lý. Chỉ tiêu này cập nhật trong USER_ACCEPTANCE_UPDATE.md; ngắt/hủy và cácgatekhác vẫn phải kiểm, không tựchốtG09trọnvẹn.

Gemini không có filesystem đã đưa review sai nhãnG và dẫn cácfile không tồn tại; GPT bác bỏ toàn bộ bảng đó, yêu cầu sửa từ bằng chứng cung cấp. Không dùng review này làm nghiệm thu. Cảhaiagents hiện không cóshell; GPT chạy devices và áp dụngtoolpatch.

Unit adam-checklist-long-session thực sựactive: tools/check_adam_long_session.py chạy spoken goodbye1000,103turn1001–1103sameSID, exactfirstuser/latestnonrecallassistantchecks, goodbye1104vànewSIDrecall1105. Chưa cólong_session_result.json thì không PASS. Fullbackend2099PASS137subtests4oldskips vẫn là lần suite cuối; lượt này chỉ sửa tools, không sửa backend.

## Lỗi farewell thật bắt bởi G06 prelude — khoảng12:54–12:57

cloud1000 nhận raw chính xác "Adam ơi, tạm biệt." nhưng answer outside-scope; backend vẫn đóng phiên sau phát. Không chấp nhận farewell này PASS, long103chưachạy. ScopeGuard._normalize giữ dấu chấm choURL/version; _is_pure_social cũ split biet. khôngmatch và rawwakeaddress khôngtrongallowlist. Sửa local _is_pure_social: bỏ đúng prefixnormalized adam oi, rstrip terminalperiod; global normalization và hardblock trước social giữ nguyên. CodingownerGPTápdụngbatch2files scope_guard.py/test_scope_routing.py vìagentkhôngFS, theo quyềnđaagentlinhhoạtcủauser. DeepSeekđềxuất rawcomma regexkhôngápdụng: inputlayerđãbỏcomma/accent. Positivepunct/wakefarewell,negativeunsafe/injection/domainextra và stream_answerfromSTTintegration PASS87tests71subtests. Fullsuite backendoff đang chạy tại backend_full_tests_farewell.log. Soak đang chạy dừng trướcdeploy, giữ soak_before_farewell_guard/ABORTED.json, khôngPASS.

tools/check_adam_long_session.py có --start-attempt(default2000) tránh ghi đècloud1000. Sauvalidationchạymới: farewell2000,103turns2001–2103, goodbye2104,newSIDprobe2105. Chỉ resultJSON cuối đủasserts mớiPASS. Gemini review lần2 vẫnnhầmmatrix42là42scenariosvàinventrecall7510201violation; không dùng làm evidence. Actualmanifestfirstrecallpatternmãngành+cơkhí, latestassistant144; orchestrator kiểmfullnormalizedfirstquery vàlatestnonrecallanswer.

Fullfarewellpatchsuite2101PASS143subtests4oldskips98.48s. Backenddeployed afterPASS. Actualspokenfarewell2000PASS(answerhẹngặplại), inactiveassertPASS; freshanchor2001answered7510201, longunitactive. New45minsoakstartedafterfirstDBquerywarmup; noPIDrestartallowed. Finalresultpending, notfullDONE.

Cloud2001 answer7510201correct; fullnative/tablet/ACKPASS nhưng harnessđợilogQwen trongnhánhstructuredSQLite nênexpected_route/completed_before_timeoutFalse. GiữFAILraw. Thêm expected_provider=database: yêu cầuRetrievalsources>0 và không nonlocalLLM; không giảlogQwen. Self-checkpositivestructured vànegativeDeepSeek/zerosourcesPASS.103manifestnormalturns dùngdatabase,recallany. Unitlong_session3000khởiđộngmới,kếthúcpreviousrunđãterminal;khôngoverlaploa/mic. Soak vẫn cùngPIDbackend9532khôngrestart;haijobactivecầnđốichiếukếtquảsau.


## Audio cancellation repair — 13:39

Fullbackend2105PASS144subtests4existing skips2warnings95.93s; audio131PASS6.566s. Pi audio source SHA matches deployedsource manifest. Cancel1 actualfailed retained; cancel2/3/5PASS distinctfreshSID, tabletvideo+nativehash/timeline/captionclear/no late mouth/cancelledACK. cancel_three_sessions.json records subcriterion only. Cancel4no stimulus dueharnessface precondition contraryproductionvoiceonlypolicy; adjudicationretained. Farewell5001 ambientcollisionFAIL,5010PASSafterquietpreflight. Local5002Qwenlocal/source4.5yearsPASS, cloud5003DeepSeekcomparisonPASSwithambienttail acknowledged. Micresumesaftercancel, actualaplayprocessgone. Replayceiling500cache documented, no unboundedguarantee.

Newlongbase6000active afterrepairsandsmoke;45minsoakactive samefinalservicePIDs. NeitherisPASSuntilfinalresult. Laptopoutputtemporarilymuted(originalVolume0.65unmuted) tokeepPi-onlyacousticstimulus; restoreafteracousticcampaign. ProductionPi gain/VADunchanged. Harnessnoise selfchecks deterministicPCM16/no clipping/sourceSNR15dB; final51casematrixpreparednotexecuted.
