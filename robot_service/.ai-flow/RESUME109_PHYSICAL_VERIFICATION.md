# physical109 — partial improvement, overall CHANGES_REQUIRED

Candidate109 sau full2463PASS. Native tablet touch, Pi175 MQTT/audio active, APK23, Adam/peer0.65/mic1.1 unchanged. Source standard native89_encoder + correction, spokenyes and recall (synthetic originalgain1, not human voice). Driver now guards actual delivered same-message tablet captions, expected proposal Encoder and expected quoted heard `em cô đơn`; never says yes to different proposed term.

`physical109_native065/result.json`:4deliveredturns SAMEsession `session_20261018_164358_62b9137d`:
1. Actual raw `em cô đơn khác cảm biến tiệm cận thế nào nói ngắn`, no correct alt. Answer purequotedclarify, not inventedcomparison. PASS this outputguard case.
2. Spoken standard `Ý tôi là Encoder.` heard `Ý tôi là em cô đơn`; native sameWAV secondary timing2.703s; actual oralproposal `Bạn muốn nói Encoder phải không?`. No silent overwrite. PASS this candidate case.
3. Spoken `Đúng rồi.` heard `đúng rồi`; answer221chars contrasts Encoder position/angle measurement with proximity presence detection and selection purpose. PASS bounded clarification-intent chain this one run. Not allencoderformats/factualedgecases.
4. Rawrecall actual response `Bạn đã hỏi: em cô đơn khác cảm biến tiệm cận thế nào nói ngắn`. PASS raw firstquestionrecall onecase. Not >100turn memory.

`physical109_absolute_native065`: native followup generated only after reading actual comparison answer: `Encoder tuyệt đối có phải lúc nào cũng xuất xung tăng dần không?` SAMEsession. Heard `em cô đơn tuyệt đối có phải lúc nào cũng xuất Xuân tăng dần không`; no correctalt. Answer117chars asks clarify two phrases, no hallucinated technical answer, but not successful understanding and confirmed term not reused. G02/G05/G08 remainOPEN. Do not hardcodephrasealias or widen edits merely for thissample.

MQTT observer `capture109_native065`; tablet screenrecord `live109_1642/tablet.mp4` once complete, NO audio. Raw log/ACK/session/tablet/journal in pertrialdirectories. Old106FAILs retained. Need repeatedfinalsourcecase coverage and allG01–G12 beforecomplete.
