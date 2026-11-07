# repair98 — bỏ trần ba cặp tùy tiện trong prompt cloud

Codex scope97focused283PASS68subtests12.10s; executor97 báoblocked do Codex ghi sai test_scope_guard.py (khôngtồn tại), thay đúng test_task_e_guards.py, không phải sourcefail. Source97 có helper _has_media_encoding_cue mộtcaller; giaoDeepSeek inline, giữ constant và behavior.

Baseline review_many_constraints98 actual1FAIL1.99s, prompt thiếu24V/RS422/1024PPR trong6Encoderfacts nhỏ+110PLCpairs dù chưađầy6000chars. Fixcấutrúc không tăng3lên6: helper max_pairs Optional[int], DEFAULT2 giữ tươngthích; None nghĩa không trầncount riêng, VẪN6000contentchars chungcứng/wholepairs. Hai cloudcalls _deepseek_messages dùng max_pairs=None. Không đổi max_pairs1 callers khác, eligibility/rank/anchors/pin/privacy/domainfallback/rawarchive. Không thaylocalLLM/contextconfig. Không khẳng định6000chars=tokenbudget hoặc latency<2ms chưađo.

DeepSeek soleowner session_speech_context.py, assistant.py (chỉ2calls), scope_guard.py (inline singleusehelper97). Gemini reviewread-only, Codex independentfocused+full. Source scope_taxonomy97 giữ không sửa. Testsreadonly review_many_constraints98 + all95/94/90/scope95 + legacytopics/sourceguards. Ceiling boundedretrieval vẫnkhông phải mọiword vôhạn vàoLLM; normalizedcorrectionmetadata, acousticlongsession/reset/sync cònOPEN.
