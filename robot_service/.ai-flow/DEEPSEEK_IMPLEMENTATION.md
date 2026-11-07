# DeepSeek backend implementation

- Trạng thái: `ready_for_antigravity`
- Task: repair151: backend OFF. Implement smallest assistant-only empty exact archive recall fallback per RESUME151_PLAN. Existing raw guards remain. Inside try after normal local_archive_recall returns, compute empty-recall only if recalled is None AND speech_ctx._classify_recall(recall_query) is truthy AND no prior USER non-recall_meta entries exist in state.session_transcript. Do not classify unsafe USER history as empty; case-insensitive role is prudent. Any helper/classifier/transcript exception must leave empty false and use old routing. Reuse current successful-recall provider/add_user/add_assistant/tag_both_recall_meta block for both outcomes. For empty only render exactly 'Adam chưa có nội dung phù hợp trong phiên hiện tại để nhắc lại.' without quote prefix. Real quotes unchanged; no helper/public API/config/sourceguard/pending/timer/gain/VAD changes. Add one ponytail comment naming exact first/last grammar ceiling and separate ordinal/semantic upgrade. Keep original raw recall_query assignment: raw already preserved. Baseline20cases12FAIL8PASS, including fresh/repeated/reset, successful real quotes, unsafehistory, helpererror, compound injection/safety/offtopic/ordinal negatives. Tests read-only, no weakening. Read source/tests/plan, raise blocker for unsafe plan, then structured minimal edits only. No native-thinking/model changes, no app scope expansion.
- Vòng thực hiện: 1

## File đã thay đổi
- `AI ADAM/src/assistant.py`

## Tóm tắt
- Thêm fallback local_archive khi exact recall rỗng, giữ guards và fail-closed.

## Kiểm thử
- `AI ADAM> D:/robot_service/AI ADAM/venv/Scripts/python.exe -X utf8 -m pytest ../artifacts/session_context_20261018/review_empty_recall151.py ../artifacts/session_context_20261018/review_resolution149.py tests/test_unknown_correction_and_user_recall_20261017.py tests/test_adjacent_unknown_raw_archive_20261017.py -q --tb=short`: PASS (exit 0)
