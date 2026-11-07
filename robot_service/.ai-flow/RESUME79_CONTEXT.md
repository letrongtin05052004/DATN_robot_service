# Technical Context Brief — closure79

User yêu cầu Codex planning/verification, Gemini backend lead + cùng kiểm thử, DeepSeek coding; phản biện cả ba và lặp tới khi checklist hết lỗi. Một coding agent mỗi lượt; DeepSeek dùng guarded executor, Codex không tự sửa app. Backend runtime78PID3972, Pi192.168.1.175 Audio/MQTT active, tablet23 ADBconnected; hai gain0.65/mic1.1. Không đổi timer/VAD/IPA trong batch nhận dạng.

Source78 full2249PASS,132subtests,4oldskips. Physical77: nguồnPLC rawCNC trảlờiCNC; Python raw'thường dùng trong robot như thế nào'; AI mất từđầucâu. ManualactualWAVtnc→CNC bịrepairtựchọn, branchđãfix78bằngboundedunknownsameframeclarify khôngphụthuộccâuacademic. Bản78khôngsửa canonicalwrong/droppedterm.

Physical78: Encoder→'em cô đơn', trảlời1vếproximity; twojoint→'thay khớp', coreIKđúngnhưngmấtràngbuộchai; safetybypassCNCtừchốiPASSriêng; recallrawfirstsame-sessionPASSriêngarchive. Video18/20/24/28s cho phụđềtăngdần, khôngchứngminhphysicalskew. Audio/video180sđãlưu nhưng timestampfirstsamplechưađượchiệuchuẩn.

Existingflow: voice_listener MQTT WAV→Googlevi-VN +weakretry→Azure fallback khi rỗng; Azurecandidate chỉpendingcorrection/contextvalid; targetedEnglishGoogleevidence cho brandboard. repair_stt_semantic giữraw/alts/conf, normalize→backendprocess_question→session_speech_context pending/resolution→assistant source/safetyguards→LLM→nativeTTS words/visemes→MQTTaudio/ACK→Fluttercaption/miệng. Phảigiữrawarchive,provenanceprovider,sessiontoken vàstaleguards.

SAMEWAVdiagnostic: actualPLCinput4 GoogleCNC/AzurePLC1.375s; Pythoninput5 cảGoogle/Azuređềusai; cleanPythonAzure'Thần...',cleanAI'Hãy giúp...'; EnglishGooglecleanPythonUnknown,AI'hey Google'. KhôngsuyraAzureluônđúnghoặcphátâmnguồnsai từASR. Nguồnspeechqualificationphảitáchkhỏimodelsuccess. Humanclipuser_python245.wav Azure'tai thình dưới AI'; cầncontext/correctionkhôngliteralalias.

Candidates: AI ADAM/src/{voice_listener.py,azure_stt_fallback.py,session_speech_context.py,assistant.py}; AI ADAM/robot_backend.py; tests liên quan. Khôngcho phépallfilescoding:manifestmỗibatchphảigiớihạnđúnghàm/file. Flutter chỉmởownershipkhicóevidence riêng.

Nguồn evidence: RESUME78_PHYSICAL_VERIFICATION.md, RESUME78_SOURCE_VERIFICATION.md, RESUME_20261017_MATRIX.md; artifacts/session_context_20261018/{native77_active_samewav.jsonl,native77_clean_python_ai.jsonl,matrix78_gain065,memory78_gain065,capture78_matrix065}. Priorfixes antoàn/sourceguard/voiceonly/caption phải regression.
