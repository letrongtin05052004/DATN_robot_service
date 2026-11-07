# Technical Context Brief110 — initial-question ASR still FAIL

## Current status

109full2463PASS132subtests4oldskips143.97s. Physical109 correction/yes/originalintent/rawrecall passed one synthetic-standard same-session chain; higherlevel Encoderabsolute followup still asks clarify, not understood. Physical109terms then ran PLC/SCADA/Python/AI at0.65both/mic1.1, same session `session_20261018_165025_26b252d0`. Backend stopped only after expired+idle and verified processidentity. MQTT/audio remain. AllG01–G12OPEN, nocomplete/finalrollout.

## Actual four-term evidence

`physical109_terms065` plus `capture109_terms065`, native89 standard English terms in Vietnamese prompts, not deliberately distorted.

| Source | Google raw | Actual answer | Azurevi sameWAV freshprocess6s |
|---|---|---|---|
| PLC dùng để làm gì? | hiệp sĩ dùng để làm gì | outside refusal | PLC dùng để làm gì? (2.594s) |
| SCADA giám sát hệ thống như thế nào? | cài đặt giám sát hệ thống như thế nào | outside refusal | Scott đã giám sát hệ thống như thế nào? (2.610s) |
| Python dùng trong robot như thế nào? | thay tạm dùng trong robot như thế nào | 205chars about biến tần, WRONG invented subject | Thái tan dùng trong robot như thế nào? (2.641s) |
| AI giúp robot nhận dạng vật ra sao? | nhận dạng vật ra sao | outside refusal | AI giúp robot nhận dạng vật ra sao? (2.734s) |

Diagnostic `native109_production_samewav110.jsonl`, not E2E. AI WAV therefore still contains recoverable full phrase; cannot attribute omission to VAD solely from Google. Python captured2clippedsamples/68608, fraction.000029; no globalgainchangejustified. Observer fifthinput at16:52:52 is UNATTRIBUTED, not one of four scripted questions.

`native109_english_samewav110.jsonl`: existing Googleen-US returnsnull for all4. `native109_hints_samewav110.jsonl`: Azurevi hintweight2 still wrongSCADA/Python; Azureen-US fullwav SCADA leadingcorrect but Vietnamese tail mangled; Python null. No provider alwaysright, no weight2rollout.

## Next diagnostic / design constraints

Existing initial callback handles corrections only. Generic initial unknown technical functional head is not corroborated, allowing outside refusals or LLM invented equipment. Reuse nativeSDK/recognizers before designing extra semantic routes. Exploring English PREFIX term evidence only on same recordedWAV, completeEOF for that explicitly cropped window; NEVER treat as full-question transcript, never loosen existing fullWAV EOF/deadline. No source/runtime changes yet. Cropped evidence must retain provenance and require oralconfirmation before any interpretation. No global emcôđơn/Python/SCADA aliases or providerflip. AI actual omission is3words, not one-tokeninsert; do not claim singleinsertfix covers it. Actual higherlevelEncoder followup has2independent mishears, do not wideneditrules merely toforceonecase.

Gemini read-only tool continues `{result:aborted}` even Get-Content, reported honestly. Gemini design/rebuttal from provided evidence; Codex actually executes tests. No claim Gemini personally executed shellchecks. DeepSeek code only guardedexecutor, idle currently.

## Sync feasibility only

probe_clocks.py persistent transport selfcheckPASS: Pi uncertainty2.53–3.95ms, tablet9.76–12.47ms; processstartupSSH formerly122–145ms removed frommeasure. Clock offsets Pi~-35ms,tablet~-283ms atsample, not fixed constants. Pi shared boosted_mic(dsnoop) PyAudioADC15callbacks valid, noerrors; ADCtimestamp~37ms before callback, portaudio_time maps Pythonmonotonic within~17microseconds atoneprobe. probe_adc_clock109.py selfcheckPASS. These do NOT measure physicalsync.

Actual bugreportscreenrecord10960fps has perframewallclockmillisecond overlay. Screenshot `sync109_bugreport_overlay.png` oneframe16:44:40.262, not audioalignmentPASS. Neutral mouth canbe pill evenwhenidle (MouthPainter basepose), do not diagnose stuckmouthfromoneframe. Need concurrent independent realmicADCcapture + compositorframes/timeline, calibrationbefore/after, errorbounds and p95<=300ms; external displaycamera distinction mustremain explicit.

Skill azure-ai read: preferredAzureMCP unavailable; use alreadyinstallednativeSpeechSDK, nosetup/newservice/credentials/deps. SDKsetWeight accepts0..2/default1; tested2diagnosticonly, nofix. Orchestrator skill remainsworkflowbasis, currentuser Codexplan/Geminibackendreview/DeepSeekcoding overridesdefaultagents.
