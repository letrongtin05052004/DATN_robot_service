# ASR diagnostic — same captured real WAV, no live injection

## Đối chiếu bổ sung sau quyền timer — 17/10 khoảng 16:44

### Probe continuous tới EOF, khoảng 16:56–16:58

Native PushAudioInputStream PCM16mono16k, không replay; cùng WAV và catalogue hints. Lần đối chiếu event-reason cuối:

- `resume63_capture/input_0001.wav`: recognized “Adam ơi, tôi điện tử có học bio cơ không?”, rồi `session_stopped`.
- `resume62_capture/input_0009.wav`: recognized “Encoder khác cảm biến tiệm cận thế nào?”, recognized tiếp “Nói một câu ngắn.”, rồi `session_stopped`.

Cả hai hoàn tất trong deadline6s ở probe, không canceled/error trong event trace cuối. Cần continuous+EOF để không bỏ câu thứ hai. Probe trước chỉ boolean canceled có kết quả nhiễu sau cleanup; không dùng boolean đó làm kết luận provider lỗi. Phiên bản code phải giữ events theo từng invocation, cleanup/late callbacks không được thay kết quả packet kế tiếp. Không phải physical PASS.

Native Azure vi-VN, cùng WAV đã thu; PhraseListGrammar dùng toàn bộ catalogue `ENGLISH_TERMS` cộng Encoder/Cơ điện tử/Khoa Công nghệ Cơ khí/IUH/Adam. Không phát âm thanh, không sửa transcript hay code runtime, không đổi gain/VAD. Kết quả:

- `resume63_capture/input_0001.wav`: “Adam ơi, tôi điện tử có học bio cơ không?” — nhận âm nhưng tên ngành vẫn sai.
- `resume62_capture/input_0002.wav`: “Adam ơi, mình hỏi ngôn ngữ lập trình cho trí tuệ nhân tạo robot chỉ nói tên.”
- `resume62_capture/input_0007.wav`: NoMatch.
- `resume62_capture/input_0009.wav`: “Encoder khác cảm biến tiệm cận thế nào?” — đúng với hint Encoder; probe cũ thiếu hint này nghe thành “Em cô đơn”.
- `resume61_capture/input_0005.wav`: “Muốn thiên về tài thịnh với lại ai thì sao?” — vẫn sai Python; không được đổi “ai” toàn cục.

Bằng chứng hỗ trợ thử fallback native có giới hạn khi Google không có transcript; không hỗ trợ thay Google cho mọi câu, không kết luận accuracy100. Cần giữ Google thành công nguyên vẹn, raw/provenance, stale-session guard, hard deadline/single-flight và graceful failure khi SDK/credentials/mạng thiếu. Fallback không được xuất câu partial khi một phrase dài chưa nhận đủ.

17/10 approx16:09–16:10, AzureSpeechSDKalreadyinstalled, configuredSpeechcredentials loaded in memory, neverprinted. vi-VN, recognize_once on actualmono16kWAV; probeinitialsilence3000ms only in diagnostic, productionVAD/mic unchanged. No source/normalizer/LLM/history/modelproviderchanges; no audio played byprobe. Not a physicalPASS.

Unhinted nativeAzure results:
- resume63_capture/input_0001.wav: RecognizedSpeech 'A Đam ơi, tôi điện tử có học bio cơ không?'. ProductionGoogle on SAME162860bytepacket UnknownValue andnoalternativeeligible.
- resume62_correction_capture/input_0001.wav: RecognizedSpeech 'Mình nói là PLC.'. ProductionGoogle samepacket 'mình nói là blc', existingboundednormalizerPLC.

SoftPhraseListGrammar diagnostic only: Cơ điện tử/Khoa Công nghệ Cơ khí/IUH/PLC/SCADA/Python/AI/AIoT/IoT/Adam. Resultsnot guaranteed:
- resume63_capture/input_0001.wav: 'Adam ơi, tôi điện tử có học bio cơ không?' (stillwrongmajor)
- resume62_capture/input_0002.wav: 'Adam ơi, mình hỏi ngôn ngữ lập trình cho trí tuệ nhân tạo robot chỉ nói tên.' (productionGoogleUnknownValue)
- resume62_capture/input_0007.wav: NoMatch (PLCquestion stillunrecognized)
- resume62_capture/input_0009.wav: 'Em cô đơn khác cảm biến tiệm cận thế nào?' (encoderwrong, nothintedinthissmallprobe)
- resume61_capture/input_0005.wav: 'Muốn thiên về tài thịnh với lại ai thì sao?' (Pythonpreference stillphoneticwrong; contextneeded)

Conclusion: physicalinputSTTproblem demonstrable, not purememorybug. Azurebetteronprimer but notallcases; no blindproviderswap, no exactbadtermglobalalias, no boostabove0.6 orVADrelax. Next evaluate existing-nativeAzure fallback/phrasecatalog under guardedownership/advisory/logic+acousticregression ifcontinuing. Need policy decision on45sfaceabsence vs trueinactivity beforelongsessionacceptance. CurrentADC/mic/ALSAoperationalchecksnotrootcauseproof; no speculativehardwareblame.
