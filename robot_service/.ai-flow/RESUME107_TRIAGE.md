# Technical Context Brief107 — actual physical106

Backend106 full2432PASS/132subtests/4oldskips. G01–G12 OPEN. Codex planning/finaltest, Gemini backenddesign, DeepSeek coding only. MQTT stays; gain Adam/peer0.65, mic1.1/adaptive noise/timers unchanged.

## Physical evidence

`physical106_native065`: actual raw `em cô đơn khác cảm biến tiệm cận thế nào nói ngắn`; same-audio alternative `encoder khác cảm biến tiệm cận thế nào nói ngắn`. Actual tablet spoken caption `Bạn muốn nói encoder phải không?`, played ACK. Tool missed automatic yes because clarify branch does not emit ROBOT ANSWER; test driver now reads actual same-msg-id tablet captions; self-check PASS. First session expired normally45s; rejected continuation played nothing. Not an end-to-end confirmation PASS.

`physical106b_native065`: same standard native source/gain; alternatives now lack Encoder. Answer186chars: `Cảm biến tiệm cận phát hiện vật không tiếp xúc, dùng từ trường, điện dung hoặc quang. Công tắc hành trình phải chạm vật mới tác động. Cần thêm chi tiết thì nói lại thuật ngữ "em cô đơn".` Wrong invented comparison operand, G07 FAIL. Raw archive not overwritten.

`physical106b_correction_native065`, SAME session `session_20261018_162323_27c396ba`: standard spoken `Ý tôi là Encoder.` heard `Ý tôi là em cô đơn`, no correct alt. Actual answer147chars: `"Em cô đơn" nghe không ra thuật ngữ kỹ thuật. Bạn nói lại hoặc đánh vần bằng giọng nói giúp mình, có thể là "công tắc" hay tên cảm biến khác không.` No secondary Azure call (STT0.813s). Still FAIL, no literal alias allowed.

`physical106b_recall_native065`, SAME session: actual `câu đầu tiên mình hỏi là gì`; response `Bạn đã hỏi: em cô đơn khác cảm biến tiệm cận thế nào nói ngắn`. Raw first-question recall PASS for this one case, not semantic memory/allgate PASS.

## Source spot-check

`session_speech_context.py:741 verify_comparison_operands` isolates bounded A/B comparison. It only checks literal presence; raw unknown appears quoted in clarification sentence, so both operands count as present and function returns None before its clarify exception. Thus mixed incorrect answer+clarification bypasses guard. Existing review_resume82 requires a PURE quoted clarification remain None. Need smallest generalized rule detecting mixed substantive answer + quoted operand clarification; no global ban on third component (three-way comparison/context valid), no stripping qtail without evidence, no assumed Encoder alias.

`robot_backend.py:2285 _get_listener_correction_context` requires explicit unknown correction, real idle current session, safe original technical frame and current transcript count. It additionally rejects raw matched_domain social BEFORE checking original technical domain:

```python
raw_decision = self.assistant.scope_guard.classify(raw)
if getattr(raw_decision, 'blocked_category', None):
    return None
raw_domain = getattr(raw_decision, 'matched_domain', None)
if isinstance(raw_domain, str) and raw_domain.strip().lower() == 'social':
    return None
decision = self.assistant.scope_guard.classify(original)
```

Hypothesis: explicit correction misheard ordinary social words is wrongly blocked from a bounded same-WAV secondary check even with safe technical pending. Verify baseline actual callback before proposing removal; preserve raw blockedcategory/security, originalsocial rejection, context/session/EOF/deadline guards. Never use secondary as automatic fact; existing validator+oralproposal+yes/no remain.

Remaining lostAI/PLC no correct evidence require separate acoustic design; these two narrow repairs cannot claim all ASR fixed. No app edits until baseline/regression and Gemini+DeepSeek review. Never weaken existing pureclarify or safety tests.
