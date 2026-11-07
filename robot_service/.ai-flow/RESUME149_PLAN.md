# repair149 draft — chỉ bằng chứng resolved query

Không sửa nhận dạng/normalizer/decoder, không cắt mixedspeech hoặc nới subjectguard. Gemini+DeepSeek phảnbiện148noise: giữraw/failclosed, điều kiệnnguồnhỏiđộclập phảiđo trước, G10OPEN. Trial1interactiveSCADAđúng/Trial2mixedspeechFAIL/Trial3đangchờflush. Source148 full3003PASS.

FindingthậtcảCodex/Gemini/DeepSeek: logANSWER_EVIDENCE normalized làlistener trướccontextrepair, khôngphảiactualresolvedquery. Đọc last_resolved_query ởbackend sauearlyreturn cóthểstale, cấm ghiđèbằngquerycũ.

Ownership DeepSeekonly `AI ADAM/src/assistant.py`, ngay sau `state.last_resolved_query = resolution.resolved_query` (hiện6360). Thêm `if from_stt: print(...)` bằng primitive sẵn có, prefix `[QUERY RESOLUTION]`, actualstate.session_id/raw_cleaned_question/resolution.resolved_query/auditreason, tấtcảrepr. Không có safe_print trong module; kết quả RED cũ do mock sai là INVALID, chạy lại với builtins.print. Đây làcomputedcurrentcallstage, earlyrecall/safety khôngđiquanênkhônglogquerycũ. Khôngnewstate/API/schema/provider/LLM/TTS/metadata haybehaviorchange; khôngloggingcredentials. Task đãlograw+history, fieldschỉactualqueryđượcnghiệmthu.

Codex artifacttests/docs/verification, Gemini read-onlyreview, DeepSeekappwriter. Physical3observer đã flush; backend inactive/idle và đã OFF trước executor. Gemini supplied-spec review đồng ý existing print/repr; tools của reviewer lỗi nên không coi là independent source/test run. Manifest149 dryrun9556chars, guarded executor success1round assistant-only; đang verification độc lập. KhôngcodingwhileLIVE.

Acceptance 5checks:2pendingcorrection loggingactualfullpredicate/numerics+exactrawsameSID,1localrecallno stale,1safetyearlyreturnno stale,1nonSTTnoemission. Old148329focused giữ. BackendOFF focused vàfull3008expected/132subtests4oldskip trướcloadnewhash. HardwarefreshSCADA sameprotocol + explicitQUERY_RESOLUTION inactualturn, thenmatrix; khôngcoiobservabilitylàfixASR/direct/wholeGgate.
