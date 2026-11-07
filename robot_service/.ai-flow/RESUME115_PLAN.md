# repair115 — native word timestamps cho evidence đã đo, không thêm dịch vụ

Codex planning/tests/verdict, Gemini backenddesignreview, DeepSeek soleappcodingowner. Advisor115liveerror malformed_response summary403>400chars; usage6531in487out,stop,notvalidadvisory. Fail-open Codexdirectsource/nativeEOFtests inspected; no claimadvisoryPASS. Baseline13FAIL1PASS0.38s (`pytest_native115_baseline.xml`) vì APIchưa hỗtrợoptionalparams. Existing114physicalPLCFAIL; nextbatch dùngnativewordboundary English term evidence, khôngalias/fakefulltranscript.

## Ownership và phạm vi

DeepSeek chỉ `AI ADAM/src/azure_stt_fallback.py`. NativeSDKcó sẵn, khôngdependency/service/APIkey/providerflip. Khôngsửaappcaller/Flutter/VAD/gain/timer/IPA/testoracles. CodingchỉsaukhibackendOFF, M/H114captuređangchạyphảikếtthúctrước. Khôngnạp115riêngđểclaimfix; nativeextensioncần116integration rồiE2E.

1. Extend `transcribe_fallback(wav_bytes, timeout=CALLER_DEADLINE_S, *, language='vi-VN', detailed=False)` optionalkeywords. Validate language exactlyvi-VN/en-US andtype(detailed)isbool beforeworker; invalidreturnNone. Default vi-VN,false MUSTcall `_run_native(pcm)` exactlyonearg toretainexistingfakes/callers. Nondefault calls privatefunctionoptionalparams. Shared_FLIGHT_LOCK/daemon/callerdeadline6s/cleanup giữ; khôngmộtlockmới haynewexecutor. Timeout vẫncallerbounded vàkhôngreturnlate; existingnativeworkerlimit khôngđổi.
2. `_run_native(pcm, *, language='vi-VN', detailed=False)` retainsdefaultstringbehavior. Configure sameSDKrecognizer language, onlydetailedtrue setOutputFormat.Detailed and request_word_level_timestamps. `_resolve_speech_config` signatureunchanged. ExistingdefaultSDKfake unchanged.
3. Nativeon_recognized: default pathunchanged. Detailedonly parse result.json topNBestWords, copyONLY Word/Offset/Duration; noJSONsourcekeys/credentials. Keepcollectedwordlist inactualeventorder (ticksrelativefullWAV). WhitelistfieldsstringWordnonempty<=100, Offsetstrictint>=0, Durationstrictint>0, end<=actualPCMdurationticks len(pcm)/2/16000*1e7, orderednonoverlap; malformed/missingemptywords invalidentirerichresult. No sorting/fillingtimestamps orpieceguessing. NoMatch/canceled/error anywherereturnNone, notpartial.
4. Richresultonlynormalactualsession_stopped plusallrecognizedpiecescomplete returns EXACT `{transcript: joinedactualtexts, words: actualworddicts, language: configuredlanguage, complete_eof: True}`. No `complete_eof` fromstart/anyrecognition/timeout. Defaultreturnstrunchanged. Nativeerrors/missingAPI/config returnNone, noSDKdetails/keyslogged.

## Acceptance và tiếp theo

Focusednew14checks + existingnativefallbackalltests. Codexheldoutmultiplepieces/sameflight/EOFwithoutstop/defaultAPI/no_matchandwordbounds. NativeSDKlivefreshsameWAVrichinterface mustmatchactualdiagnostic, notcountE2E. Then116boundterm-onlymetadata+raw/session/count/wholeEOF+spokenconfirmationintegration underSAME6ssecondarybudget usingremainingtimeout. No arbitrary1.2sheadcap/100mspadding (Geminisuggestionsnotapprovedwithoutnegativeevidence). AllG01–G12OPEN. SCADA/AIoTnotfixedby.44sheadcrop, AIdeletionseparatefullquestioncorroboration.
