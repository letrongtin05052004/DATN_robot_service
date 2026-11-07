# Leg-center fix round 1 — independent scoped review

Verdict: **SPEC PASS / QUALITY PASS for the three previous findings, offline scope only.** No blocking fix-introduced defect found in the reviewed diff. Corrected 937-scan replay remains root-owned and pending this review; this is not runtime acceptance.

## Findings closed

1. **Raw evidence and compensated velocity history — PASS.** `Tracker.update` saves `(t,x,y)` in `track['raw']`, captures `prev_last` before mutation, computes singleton compensation from the previous compensated state, then appends exactly one `(t,cx,cy)` sample. OLS now consumes compensated history. Existing OLS 1 s window and EMA .5 coefficients remain unchanged. New/ambiguous/invalid/expired/future cases preserve raw centers.
2. **Malformed metadata — PASS for the reported cases.** Both metadata-writing and lookup paths guard the outer object with `isinstance(meta,dict)`. Point structure, supported tuple lengths, numeric non-bool coordinates, finiteness, pair timestamp, pair offsets and the .16 m bound are checked before use. String/list/int outer metadata, strings/None/bools/non-finite coordinates and malformed stored pairs fall back without applying compensation. Pair age remains `0 <= age <= .4`; identity distance gap remains `>.05`.
3. **Behavioral checks — PASS.** Source assertions now require nonempty generated pair/single metadata; raw preservation and compensated history on actual singleton frames; slow velocity `.16 ± .02` with `abs(vy)<=.04`; transverse singleton compensation with speed `>.18`; distinct offsets under reversed observation order; explicit future and expired pair fallback; and expected compensation plus raw-leg containment. These address the previous vacuous/weak assertions. Sorting check demonstrates distinct-offset association and no birth reset; its same-born tracks do not establish a general unique-ID guarantee.

## Evidence and scope

Read `leg_center_fix.diff`, current candidate, strengthened checker, `gemini_leg_fix_report.md`, and `leg_center_fix_checks.json`. Recorded artifact shows RED exit 1 with 10 failed checks against the previous candidate, then GREEN exit 0 with all 17 checks passing. Reviewer did not execute tests, replay, build, simulator, ROS node, or production mutation.

The diff retains association .40, dedupe .42, retention .4/.8 and the existing OLS/EMA coefficients. Moving history to compensated centers intentionally changes downstream residuals; corrected replay must assess those effects. Public cluster/track return shapes remain unchanged, and production main remains unwired to the optional metadata path. No CV/MPPI/Smac/CM, speed, radius or margin changes are approved by this review. Raw-leg containment is not a whole-body coverage guarantee.

## Non-blocking documentation correction

`leg_center_candidate.py:24` adds a comment about the `.05` identity ambiguity threshold beside the unrelated rectangular-corner residual `.012`. No executable change occurs there, but the explanation is misleading. Remove that comment or place an accurate explanation beside `abs(d2-d1)>.05`. This does not reopen any of the three blocking findings.
